import os
from typing import Dict, Any, Optional

from openai import OpenAI  # openai==1.52.2
from dotenv import load_dotenv

from app.service.vector_service import VectorService
from app.service.time_service import TimeService, TimeInfo

load_dotenv()


BRANCH_TZ_MAP = {
    # Korean
    "런던": "Europe/London",
    # English
    "london": "Europe/London",
}


def _detect_timezone(question: str) -> str:
    q = question.lower()
    if "런던" in question or "london" in q:
        return "Europe/London"
    # default (safe fallback): use Seoul if not specified
    return os.getenv("DEFAULT_TIMEZONE", "Asia/Seoul")


def _detect_branch_name(timezone: str) -> str:
    if timezone == "Europe/London":
        return "London"
    if timezone == "Asia/Seoul":
        return "Seoul"
    return timezone


class AgentService:
    """RAG(VectorDB) + 실시간 시간 조회(TimeService)를 결합한 에이전트"""

    def __init__(self, vector_service: VectorService, time_service: TimeService):
        api_key = os.getenv("UPSTAGE_API_KEY")
        if not api_key:
            raise ValueError("UPSTAGE_API_KEY environment variable is required")

        self.client = OpenAI(api_key=api_key, base_url="https://api.upstage.ai/v1")
        self.vector_service = vector_service
        self.time_service = time_service

        self.model = os.getenv("LLM_MODEL", "solar-1-mini-chat")

    def query(self, question: str, context_limit: int = 3) -> Dict[str, Any]:
        timezone = _detect_timezone(question)
        branch_name = _detect_branch_name(timezone)

        # 1) RAG: 규정 검색 (지사 힌트 포함)
        search_query = f"{branch_name} {question}"
        search_results = self.vector_service.search(search_query, n_results=context_limit)
        rules_context = self._prepare_rules_context(search_results)

        # 2) TimeService: 현재 시간 조회
        time_info = self.time_service.get_time(timezone)

        # 3) Generation: 종합 판단
        ai_message = self._generate_response(
            question=question,
            branch_name=branch_name,
            time_info=time_info,
            rules_context=rules_context,
        )

        return {
            "question": question,
            "ai_message": ai_message,
            "timezone": timezone,
            "current_time": time_info.hhmm,
            "retrieved_documents": search_results.get("documents", []),
        }

    def ingest_rules(self, rules_payload: Any) -> Dict[str, Any]:
        return self.vector_service.ingest_rules(rules_payload)

    def get_knowledge_stats(self) -> Dict[str, Any]:
        return self.vector_service.get_collection_info()

    # -------------------------
    # Internal helpers
    # -------------------------
    def _prepare_rules_context(self, search_results: Dict[str, Any]) -> str:
        documents = search_results.get("documents") or []
        metadatas = search_results.get("metadatas") or []

        if not documents:
            return "(검색된 규정 문서가 없습니다.)"

        parts = []
        for i, doc in enumerate(documents):
            md = metadatas[i] if i < len(metadatas) and metadatas else {}
            line = f"- {doc}"
            if md:
                # keep metadata short
                if md.get("time_range"):
                    line += f" (시간: {md.get('time_range')})"
                if md.get("type"):
                    line += f" (유형: {md.get('type')})"
            parts.append(line)
        return "\n".join(parts)

    def _generate_response(self, question: str, branch_name: str, time_info: TimeInfo, rules_context: str) -> str:
        system_prompt = (
            "너는 글로벌 협업 가이드 봇이다.\n"
            "주어진 '현재 현지 시간'과 '근무 규정(검색 결과)'만을 근거로 판단한다.\n"
            "규정에 점심시간/근무시간 제한이 있고 현재 시간이 그 범위에 해당하면 '지금은 어렵다'고 답하고, 대안을 제시한다.\n"
            "근거로 (1) 현재 시간 (2) 규정 시간대를 반드시 포함해라.\n"
            "규정 정보가 부족하면 부족하다고 말해라. 환각 금지."
        )

        user_prompt = (
            f"[지사]\n- {branch_name}\n"
            f"[현재 현지 시간]\n- {time_info.timezone} / {time_info.hhmm}\n"
            f"[검색된 근무 규정]\n{rules_context}\n\n"
            f"[사용자 질문]\n{question}\n\n"
            "위 정보만으로, 지금 연락/회의 요청이 가능한지 판단해서 한국어로 답해줘."
        )

        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.2,
                max_tokens=500,
            )
            return resp.choices[0].message.content
        except Exception as e:
            return f"Error generating response: {str(e)}"
