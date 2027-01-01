from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    database_url: SecretStr | None = None
    direct_database_url: SecretStr | None = None  # for migrations only
    llm_provider: Literal["groq", "gemini"] = "groq"
    groq_api_key: SecretStr | None = None
    groq_model: Literal["openai/gpt-oss-120b", "openai/gpt-oss-20b"] = "openai/gpt-oss-120b"
    gemini_api_key: SecretStr | None = None

    cookie_secure: bool = True
    allowed_origins: list[str] = ["http://localhost:5173"]  # besides the API's own address
    # Set when the API sits behind the web app's proxy, which sends it as X-Proxy-Secret. Without it, anyone could
    # call the API directly and make up the address that the per-visitor limits count.
    proxy_secret: SecretStr | None = None
    workspace_days: int = 30

    # The free model tier allows about 100 calls a day, and one run uses five or more.
    daily_runs: int = 20
    daily_runs_per_ip: int = 15
    daily_runs_per_workspace: int = 10
    daily_sessions_per_ip: int = 50
    max_applications: int = 25
    max_documents: int = 8


settings = Settings()
