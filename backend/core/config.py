from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    APP_NAME: str = "NEXUS"
    DEBUG: bool = False

    DATABASE_URL: str = "sqlite+aiosqlite:///./nexus.db"

    HUGGINGFACE_API_TOKEN: str = ""
    HF_MODEL_ID: str = "Qwen/Qwen2.5-72B-Instruct"
    HF_MAX_NEW_TOKENS: int = 2048
    HF_TEMPERATURE: float = 0.1

    CHROMA_PERSIST_DIR: str = "./chroma_db"
    CHROMA_COLLECTION_NAME: str = "nexus_knowledge"

    UPLOAD_DIR: str = "./uploads"
    MAX_FILE_SIZE_MB: int = 50
    ALLOWED_EXTENSIONS: list[str] = [".pdf", ".docx", ".txt", ".pptx", ".md"]

    SUPERVISOR_MAX_ITER: int = 10
    PLANNER_MAX_ITER: int = 3
    RESEARCHER_MAX_ITER: int = 5
    RAG_MAX_ITER: int = 3
    ANALYST_MAX_ITER: int = 4
    WRITER_MAX_ITER: int = 3
    EVALUATOR_MAX_ITER: int = 2
    GRAPH_RECURSION_LIMIT: int = 30

    REPORTS_DIR: str = "./reports"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
