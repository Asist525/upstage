from typing import Any, Optional, Dict

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel, Field

from app.deps import get_agent_service
from app.service.agent_service import AgentService

router = APIRouter(tags=["agent"])


class QueryRequest(BaseModel):
    question: str = Field(..., description="사용자 질문")
    context_limit: int = Field(3, ge=1, le=10, description="RAG 검색 문서 수")


class QueryResponse(BaseModel):
    question: str
    ai_message: str


class KnowledgeResponse(BaseModel):
    status: str
    message: str
    inserted: int = 0


@router.post("/knowledge", response_model=KnowledgeResponse)
async def ingest_knowledge(
    rules_payload: Any = Body(..., description="rules.json 전체 JSON"),
    agent_service: AgentService = Depends(get_agent_service),
):
    try:
        result = agent_service.ingest_rules(rules_payload)
        inserted = int(result.get("inserted", 0))
        return KnowledgeResponse(
            status="success",
            message=f"Inserted {inserted} rules into VectorDB",
            inserted=inserted,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ingest failed: {str(e)}")


@router.post("/query", response_model=QueryResponse)
async def query_agent(
    req: QueryRequest,
    agent_service: AgentService = Depends(get_agent_service),
):
    try:
        result: Dict[str, Any] = agent_service.query(req.question, context_limit=req.context_limit)
        return QueryResponse(question=req.question, ai_message=result["ai_message"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query failed: {str(e)}")


@router.get("/stats")
async def stats(agent_service: AgentService = Depends(get_agent_service)):
    try:
        return agent_service.get_knowledge_stats()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Stats failed: {str(e)}")


@router.get("/health")
async def health_check():
    return {"status": "healthy", "message": "Agent service is running"}
