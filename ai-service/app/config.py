from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ai_service_port: int = 8000
    llm_provider: str = "mock"
    llm_model: str = ""
    llm_base_url: str = ""
    openai_api_key: str = ""
    database_url: str = ""
    iopawn_api_url: str = "http://localhost:3000"
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = ""
    retrieval_mode: str = "keyword"
    embedding_model: str = "intfloat/multilingual-e5-small"
    embedding_dimensions: int = 384
    min_similarity: float = 0.2
    ai_internal_token: str = ""
