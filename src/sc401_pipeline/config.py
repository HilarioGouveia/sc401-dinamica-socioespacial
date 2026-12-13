from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    postgres_host: str = "localhost"
    postgres_port: int = 5433
    postgres_db: str = "sc401_geo"
    postgres_user: str = "sc401_user"
    postgres_password: str = "change_me_local_dev"
    data_raw_dir: Path = Path("data/raw")
    data_audit_dir: Path = Path("data/audit")
    target_srid: int = 31982
    municipality_code: str = "4205407"
    database_url_override: str | None = Field(default=None, validation_alias="DATABASE_URL")
    demo_mode: bool = Field(default=False, validation_alias="SC401_DEMO_MODE")

    @property
    def database_url(self) -> str:
        if self.database_url_override:
            return self.database_url_override
        return URL.create(
            "postgresql+psycopg2",
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        ).render_as_string(hide_password=False)


settings = Settings()
