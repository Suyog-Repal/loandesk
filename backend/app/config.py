from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    database_url: SecretStr | None = None
    llm_provider: Literal["groq", "gemini"] = "groq"
    groq_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None


settings = Settings()
