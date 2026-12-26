"""Configuración centralizada de la aplicación."""

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    app_name: str = "Taller Bicicletas"
    database_url: str | None = None
    log_level: str = "INFO"

    @classmethod
    def from_environment(cls) -> "Settings":
        return cls(
            database_url=os.getenv("TALLER_DATABASE_URL"),
            log_level=os.getenv("TALLER_LOG_LEVEL", "INFO").upper(),
        )
