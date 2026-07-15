from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    gcp_project: str = ""
    gcp_location: str = "us-central1"
    gemini_model: str = "gemini-1.5-pro"
    google_application_credentials: str = ""
    chroma_db_path: str = "./chroma_db"
    mock_llm: bool = False
    log_level: str = "INFO"

    # LangSmith tracing
    langchain_tracing_v2: bool = False
    langchain_api_key: str = ""
    langchain_project: str = "IncidentIQ"
    langchain_endpoint: str = "https://api.smith.langchain.com"


settings = Settings()
