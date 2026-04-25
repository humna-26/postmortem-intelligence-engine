from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "postmortem"
    postgres_user: str = "postgres"
    postgres_password: str = ""

    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db: str = "postmortem_docs"


settings = Settings()
