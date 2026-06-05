from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    openai_api_key: str = ""
    openai_model: str = "gpt-4o"
    chroma_db_path: str = "./chroma_db"
    mock_llm: bool = False
    log_level: str = "INFO"


settings = Settings()
