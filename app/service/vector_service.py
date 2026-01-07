from __future__ import annotations

import hashlib
from typing import Any, List, Dict

from .embedding_service import EmbeddingService
from ..repository.vector_repo import VectorRepository


class VectorService:
    def __init__(self, vector_repository: VectorRepository, embedding_service: EmbeddingService):
        self.vector_repository = vector_repository
        self.embedding_service = embedding_service

    def add_documents(self, documents: List[str], metadatas: List[Dict[str, Any]] | None = None, ids: List[str] | None = None):
        embeddings = self.embedding_service.create_embeddings(documents)
        self.vector_repository.add_documents(
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
            ids=ids
        )

    def search(self, query: str, n_results: int = 5) -> Dict[str, Any]:
        query_embedding = self.embedding_service.create_embedding(query)

        results = self.vector_repository.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            include=["documents", "metadatas", "distances"]
        )

        return {
            "documents": results["documents"][0],
            "metadatas": results["metadatas"][0],
            "distances": results["distances"][0]
        }

    def ingest_rules(self, rules_payload: Any) -> Dict[str, Any]:
        """rules.json (shape-flexible) 을 문서로 변환해 ChromaDB에 적재"""
        documents: List[str] = []
        metadatas: List[Dict[str, Any]] = []
        ids: List[str] = []

        def sha_id(text: str) -> str:
            return hashlib.sha1(text.encode("utf-8")).hexdigest()

        # Normalize to list of branch entries
        branch_entries: List[Dict[str, Any]] = []
        if isinstance(rules_payload, dict):
            if isinstance(rules_payload.get("branches"), list):
                branch_entries = rules_payload["branches"]
            elif isinstance(rules_payload.get("rules"), list):
                # flat rules list; treat as single branch-less group
                branch_entries = [{"name": rules_payload.get("branch") or rules_payload.get("name") or "UNKNOWN",
                                  "timezone": rules_payload.get("timezone"),
                                  "rules": rules_payload["rules"]}]
            else:
                # dict mapping style: {"London": {...}} or {"London": [rules]}
                # best-effort conversion
                for k, v in rules_payload.items():
                    if isinstance(v, dict) and isinstance(v.get("rules"), list):
                        branch_entries.append({"name": k, "timezone": v.get("timezone"), "rules": v.get("rules")})
                    elif isinstance(v, list):
                        branch_entries.append({"name": k, "timezone": None, "rules": v})
        elif isinstance(rules_payload, list):
            # list could be branch entries or flat rules
            if all(isinstance(x, dict) and ("rules" in x) for x in rules_payload):
                branch_entries = rules_payload  # branch entries
            else:
                branch_entries = [{"name": "UNKNOWN", "timezone": None, "rules": rules_payload}]
        else:
            raise ValueError("rules_payload must be a JSON object or array")

        for branch in branch_entries:
            branch_name = branch.get("name") or branch.get("branch") or "UNKNOWN"
            timezone = branch.get("timezone")
            rules = branch.get("rules") or []
            if not isinstance(rules, list):
                continue

            for r in rules:
                if not isinstance(r, dict):
                    continue
                r_type = r.get("type") or r.get("category") or r.get("title") or "rule"
                title = r.get("title") or r.get("name") or r_type
                start = r.get("start") or r.get("from") or r.get("begin")
                end = r.get("end") or r.get("to") or r.get("until")
                time_range = r.get("time_range") or r.get("time") or (f"{start}~{end}" if start and end else None)
                desc = r.get("description") or r.get("desc") or r.get("content") or ""

                doc = f"[{branch_name}{f' ({timezone})' if timezone else ''}] {title}"
                if time_range:
                    doc += f" | 시간: {time_range}"
                if desc:
                    doc += f" | 내용: {desc}"

                meta: Dict[str, Any] = {
                    "branch": branch_name,
                    "timezone": timezone,
                    "type": r_type,
                    "title": title,
                }
                if start:
                    meta["start"] = start
                if end:
                    meta["end"] = end
                if time_range:
                    meta["time_range"] = time_range

                documents.append(doc)
                metadatas.append(meta)
                ids.append(r.get("id") or sha_id(doc))

        if not documents:
            return {"inserted": 0, "message": "No rules found to ingest"}

        self.add_documents(documents=documents, metadatas=metadatas, ids=ids)
        return {"inserted": len(documents), "branch_count": len(branch_entries)}

    def delete_document(self, doc_id: str):
        self.vector_repository.delete_documents([doc_id])

    def get_collection_info(self) -> Dict[str, Any]:
        return self.vector_repository.get_collection_info()
