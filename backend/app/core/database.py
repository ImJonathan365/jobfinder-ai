from collections.abc import Iterator
from typing import Annotated
import os
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import Depends
from sqlalchemy import URL, create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session

ROOT = Path(__file__).resolve().parents[2]


def database_url() -> URL:
    password = Path(os.environ["POSTGRES_PASSWORD_FILE"]).read_text().rstrip("\n")
    if not password:
        raise RuntimeError("Empty database password file.")
    return URL.create(
        "postgresql+psycopg",
        host="db",
        username=os.environ["POSTGRES_USER"],
        password=password,
        database=os.environ["POSTGRES_DB"],
    )


engine = create_engine(
    database_url(),
    pool_pre_ping=True,
    pool_timeout=2,
    connect_args={"connect_timeout": 3, "options": "-c statement_timeout=3000"},
    hide_parameters=True,
)


def schema_heads() -> set[str]:
    config = Config(str(ROOT / "alembic.ini"))
    return set(ScriptDirectory.from_config(config).get_heads())


def database_ready(expected: set[str]) -> bool:
    try:
        with engine.connect() as connection:
            current = MigrationContext.configure(connection).get_current_heads()
            return bool(expected) and set(current) == expected
    except SQLAlchemyError:
        return False


class Base(DeclarativeBase):
    pass


def session() -> Iterator[Session]:
    with Session(engine) as db:
        yield db


Database = Annotated[Session, Depends(session)]
