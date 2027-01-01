from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    database_url: SecretStr | None = None
    direct_database_url: SecretStr | None = None  # for migrations only
    llm_provider: Literal["groq", "gemini"] = "groq"
    llm_fallback: Literal["groq", "gemini", "none"] = "gemini"  # used only when its key is set
    groq_api_key: SecretStr | None = None
    groq_model: Literal["openai/gpt-oss-120b", "openai/gpt-oss-20b"] = "openai/gpt-oss-120b"
    gemini_api_key: SecretStr | None = None
    gemini_model: Literal["gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash"] = "gemini-3.5-flash-lite"

    cookie_secure: bool = True
    allowed_origins: list[str] = ["http://localhost:5173"]  # besides the API's own address
    # Set when the API sits behind the web app's proxy, which sends it as X-Proxy-Secret. Without it, anyone could
    # call the API directly and make up the address that the per-visitor limits count.
    proxy_secret: SecretStr | None = None
    workspace_days: int = 30  # a guest workspace is deleted after this long without use
    # Public, not a secret. Without it there is no sign-in and everyone is a guest.
    google_client_id: str | None = None
    sign_in_days: int = 14

    # Groq's free tier covers about 20 runs a day, at five calls or more each. The rest go to the fallback provider.
    # This caps what all visitors together can use. The two limits below stop one visitor from using it up.
    daily_runs: int = 60
    daily_runs_per_ip: int = 15
    daily_runs_per_workspace: int = 10
    daily_sessions_per_ip: int = 50
    daily_sign_ins_per_ip: int = 50
    # Files are kept in the database, and Neon's free plan holds 500 MB in all.
    daily_upload_mb_per_ip: int = 30
    max_stored_mb: int = 300
    max_applications: int = 25
    max_documents: int = 8


settings = Settings()
