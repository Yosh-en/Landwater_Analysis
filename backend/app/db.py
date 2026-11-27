import os
import psycopg


def get_conn():
    """Open a new connection to the PostGIS database.

    DATABASE_URL comes from the environment (see .env / docker-compose),
    never hard-coded — this is the habit that replaces the old app's
    hard-coded API key.
    """
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not set. Did you forget to export it, "
            "or create a .env file?"
        )
    return psycopg.connect(url)
