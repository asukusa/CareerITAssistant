import app.utils.compat  # noqa
import os
import urllib.request
from functools import lru_cache

for scheme, url in list(urllib.request.getproxies().items()):
    if url.startswith("socks4://"):
        corrected = url.replace("socks4://", "socks5://", 1)
        os.environ[f"{scheme.upper()}_PROXY"] = corrected
        os.environ[f"{scheme.lower()}_PROXY"] = corrected

from pydantic import SecretStr, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    HTTPS_PROXY: str = ""

    GROQ_LLM_MODEL: str
    GROQ_API_KEY: SecretStr

    GOOGLE_API_KEY: SecretStr
    GOOGLE_LLM_MODEL: str = "gemini-2.5-flash"

    LLM_PROVIDER: str = "groq"

    POSTGRES_USER: str
    POSTGRESQL_PASSWORD: SecretStr
    POSTGRES_DB: str
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: str = "5433"

    LANGFUSE_SECRET_KEY: SecretStr
    LANGFUSE_PUBLIC_KEY: SecretStr
    LANGFUSE_HOST: str

    OLLAMA_EMBEDDER_MODEL: str
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_LLM_MODEL: str = "llama3.1:8b-instruct-q4_0"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        return (
            f"postgresql://{self.POSTGRES_USER}"
            f":{self.POSTGRESQL_PASSWORD.get_secret_value()}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}"
            f"/{self.POSTGRES_DB}"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_dsn(self) -> str:
        return (
            f"dbname={self.POSTGRES_DB} "
            f"user={self.POSTGRES_USER} "
            f"password={self.POSTGRESQL_PASSWORD.get_secret_value()} "
            f"host={self.POSTGRES_HOST} "
            f"port={self.POSTGRES_PORT}"
        )

    def model_post_init(self, __context) -> None:
        os.environ["LANGFUSE_SECRET_KEY"] = self.LANGFUSE_SECRET_KEY.get_secret_value()
        os.environ["LANGFUSE_PUBLIC_KEY"] = self.LANGFUSE_PUBLIC_KEY.get_secret_value()
        os.environ["LANGFUSE_HOST"] = self.LANGFUSE_HOST

        proxy_url = self.HTTPS_PROXY
        if proxy_url:
            if proxy_url.startswith("socks4://"):
                proxy_url = proxy_url.replace("socks4://", "socks5://", 1)
            os.environ["HTTPS_PROXY"] = proxy_url
            os.environ["HTTP_PROXY"] = proxy_url
        else:
            os.environ.pop("HTTPS_PROXY", None)
            os.environ.pop("HTTP_PROXY", None)

        os.environ["NO_PROXY"] = ",".join([
            self.LANGFUSE_HOST.replace("https://", "").replace("http://", ""),
            "api.groq.com",
            "localhost",
            "127.0.0.1",
            self.OLLAMA_BASE_URL.replace("http://", "").split(":")[0],
        ])


@lru_cache()
def get_settings() -> Settings:
    return Settings()


get_settings()
