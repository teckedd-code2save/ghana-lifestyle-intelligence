from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_name: str = "Ghana Lifestyle Intelligence"
    environment: str = "development"
    database_url: str = "sqlite:///./lifestyle.db"
    milvus_uri: str = "http://localhost:19530"
    milvus_token: str | None = None
    milvus_collection: str = "lifestyle_knowledge_multi_minilm_l12_v2"
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    embedding_dimension: int = 384
    semantic_min_cosine: float = Field(default=0.35, ge=-1, le=1)
    media_dir: str = "./media"


settings = Settings()
