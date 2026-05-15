import os
from dataclasses import dataclass
from pathlib import Path


CASE_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    app_name: str = "ClientBoard Dashboard"
    debug: bool = False
    database_path: Path = CASE_ROOT / "data" / "clientboard.db"


def get_settings() -> Settings:
    database_path = Path(os.getenv("CLIENTBOARD_DATABASE_PATH", CASE_ROOT / "data" / "clientboard.db"))
    if not database_path.is_absolute():
        database_path = CASE_ROOT / database_path

    return Settings(
        debug=os.getenv("CLIENTBOARD_DEBUG", "false").lower() == "true",
        database_path=database_path,
    )
