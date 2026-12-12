from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_name: str = "Ghana Lifestyle Intelligence"
    environment: str = "development"
    database_url: str = "sqlite:///./lifestyle.db"
    milvus_uri: str = "http://localhost:19530"
    milvus_token: str | None = None
    milvus_collection: str = "lifestyle_knowledge"\n    embedding_model: str = "BAAI/bge-small-en-v1.5"\n    embedding_dimension: int = 384

settings = Settings()
