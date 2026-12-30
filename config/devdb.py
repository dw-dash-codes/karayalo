"""A private PostgreSQL server for development, so contributors need no setup.

Used only when DEBUG is on and DATABASE_URL is not set.
"""

from pathlib import Path


def database_url(base_dir: Path) -> str:
    try:
        import pixeltable_pgserver
    except ImportError as error:
        raise RuntimeError(
            "Set DATABASE_URL, or run `uv sync` to install the development database."
        ) from error
    return pixeltable_pgserver.get_server(str(base_dir / ".devdb")).get_uri()
