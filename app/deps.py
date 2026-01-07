from functools import lru_cache

from fastapi.params import Depends

from app.repository.user_repo import UserRepository
from app.repository.vector_repo import VectorRepository, ChromaDBRepository
from app.service.user_service import UserService
from app.service.vector_service import VectorService
from app.service.embedding_service import EmbeddingService
from app.service.time_service import TimeService
from app.service.agent_service import AgentService


def get_user_repository() -> UserRepository:
    return UserRepository()


def get_vector_repository() -> VectorRepository:
    return ChromaDBRepository()


@lru_cache(maxsize=1)
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()


def get_vector_service(
    vector_repo: VectorRepository = Depends(get_vector_repository),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
) -> VectorService:
    return VectorService(vector_repository=vector_repo, embedding_service=embedding_service)


@lru_cache(maxsize=1)
def get_time_service() -> TimeService:
    return TimeService()


def get_user_service(user_repo: UserRepository = Depends(get_user_repository)) -> UserService:
    return UserService(user_repo=user_repo)


def get_agent_service(
    vector_service: VectorService = Depends(get_vector_service),
    time_service: TimeService = Depends(get_time_service),
) -> AgentService:
    return AgentService(vector_service=vector_service, time_service=time_service)
