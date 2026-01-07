import logging
import os
from typing import Optional

import chromadb
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("chroma")


class ChromaDBConfig:
    def __init__(self):
        self.host = os.getenv("CHROMA_HOST", "localhost")
        # Chroma default HTTP port is 8000 in docker examples
        self.port = int(os.getenv("CHROMA_PORT", "8000"))
        # Support both names for compatibility
        self.collection_name = (
            os.getenv("CHROMA_COLLECTION_NAME")
            or os.getenv("CHROMA_COLLECTION")
            or "rules"
        )
        logger.info("ChromaDBConfig host=%s port=%s collection=%s", self.host, self.port, self.collection_name)


class ChromaDBConnection:
    _instance: Optional["ChromaDBConnection"] = None
    _client: Optional[chromadb.HttpClient] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._client is None:
            config = ChromaDBConfig()
            self._client = chromadb.HttpClient(host=config.host, port=config.port)

    @property
    def client(self) -> chromadb.HttpClient:
        return self._client

    def get_collection(self, collection_name: str | None = None):
        config = ChromaDBConfig()
        name = collection_name or config.collection_name
        return self._client.get_or_create_collection(
            name=name,
            metadata={"description": "Branch rules (RAG) collection"}
        )


def get_chroma_client() -> chromadb.HttpClient:
    """ChromaDB 클라이언트를 반환하는 의존성 함수"""
    connection = ChromaDBConnection()
    return connection.client


def get_chroma_collection(collection_name: str | None = None):
    """ChromaDB 컬렉션을 반환하는 의존성 함수"""
    connection = ChromaDBConnection()
    return connection.get_collection(collection_name)
