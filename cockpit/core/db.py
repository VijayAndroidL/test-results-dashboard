"""Database engine, table creation, backup and restore."""

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine, create_engine, inspect

from core.models import MODELS, Base


def make_engine(path: Path) -> Engine:
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path.as_posix()}", future=True)
    Base.metadata.create_all(engine)
    return engine


def backup_bytes(path: Path) -> bytes:
    """A consistent copy of the database, safe to take while the app is running."""
    source = sqlite3.connect(path)
    target = sqlite3.connect(":memory:")
    try:
        source.backup(target)
        return target.serialize()
    finally:
        source.close()
        target.close()


class RestoreError(ValueError):
    pass


def check_backup(content: bytes) -> list[str]:
    """Return the cockpit tables the file holds, or raise RestoreError."""
    if not content.startswith(b"SQLite format 3\x00"):
        raise RestoreError("This is not an SQLite database file.")
    connection = sqlite3.connect(":memory:")
    try:
        connection.deserialize(content)
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
    finally:
        connection.close()
    missing = sorted(set(MODELS) - tables)
    if missing:
        raise RestoreError(f"The file is missing cockpit tables: {', '.join(missing)}")
    return sorted(set(MODELS) & tables)


def restore(path: Path, content: bytes, engine: Engine) -> Path:
    """Replace the database with `content`, keeping a copy of the old file. Returns the copy."""
    check_backup(content)
    engine.dispose()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    kept = path.with_name(f"{path.stem}-before-restore-{stamp}{path.suffix}")
    if path.exists():
        shutil.copy2(path, kept)
    path.write_bytes(content)
    Base.metadata.create_all(engine)  # adds tables that older backups may lack
    return kept


def table_names(engine: Engine) -> list[str]:
    return inspect(engine).get_table_names()
