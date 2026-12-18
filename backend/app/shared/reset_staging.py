"""Empty the staging database and seed it again with the fictitious development and demo data.

Staging only: it requires `--staging`, `RGB_ENV=staging` and a connection that does not mention
production. The same guard as the seeds is applied, so production can never be emptied or
reseeded through this path. `schema_migrations` is kept: the schema is not rebuilt here.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime

import psycopg
from psycopg import sql

from backend.app.shared.demo_data import DEMO_STUDY_ID
from backend.app.shared.seed_demo import seed_demo
from backend.app.shared.seed_dev import (
    SeedingForbidden,
    assert_staging_database,
    seed_dev_study,
)

# Migration bookkeeping and the phase reference rows created by migration 004. Everything else
# is fictitious data (studies, projects, members, audit, caches...).
_KEPT_TABLES = ("schema_migrations", "phase_config")


@dataclass(frozen=True)
class ResetResult:
    dev_created: bool
    demo_created: bool


def _empty_data(database_url: str) -> None:
    """Truncate every data table of the current schema, keeping migrations and phase reference rows.

    The immutability triggers would reject TRUNCATE, so the user triggers are disabled for the
    duration of the transaction (only the owner can do this) and enabled again before committing.
    Foreign keys are handled by TRUNCATE ... CASCADE.
    """
    with psycopg.connect(database_url) as conn:
        with conn.transaction():
            (schema,) = conn.execute("SELECT current_schema()").fetchone()
            tables = [
                row[0]
                for row in conn.execute(
                    "SELECT tablename FROM pg_tables "
                    "WHERE schemaname = current_schema() AND tablename <> ALL(%s) "
                    "ORDER BY tablename",
                    (list(_KEPT_TABLES),),
                )
            ]
            if not tables:
                return
            targets = [sql.Identifier(schema, table) for table in tables]
            for target in targets:
                conn.execute(sql.SQL("ALTER TABLE {} DISABLE TRIGGER USER").format(target))
            conn.execute(sql.SQL("TRUNCATE {} CASCADE").format(sql.SQL(", ").join(targets)))
            for target in targets:
                conn.execute(sql.SQL("ALTER TABLE {} ENABLE TRIGGER USER").format(target))


def reset_staging_data(
    database_url: str,
    dev_study_id: str,
    *,
    rgb_env: str,
    environment: str = "",
    production_markers: Iterable[str] | None = None,
    clock: Callable[[], datetime] | None = None,
) -> ResetResult:
    """Empty and reseed a staging database. Raises `SeedingForbidden` for any other target."""
    assert_staging_database(
        database_url,
        rgb_env=rgb_env,
        environment=environment,
        production_markers=production_markers,
    )
    if dev_study_id == DEMO_STUDY_ID:
        raise SeedingForbidden(
            "El estudio de desarrollo no puede ser el de demostración: usa dos ids distintos."
        )
    _empty_data(database_url)
    dev_created = seed_dev_study(database_url, dev_study_id)
    demo = seed_demo(database_url, **({"clock": clock} if clock is not None else {}))
    return ResetResult(dev_created=dev_created, demo_created=demo.created)


def main(argv: list[str] | None = None) -> int:
    from backend.app.shared.config import Settings

    parser = argparse.ArgumentParser(
        description="Vacía y vuelve a sembrar la base de datos de staging."
    )
    parser.add_argument(
        "--staging",
        action="store_true",
        help="obligatorio: confirma que el destino es staging",
    )
    args = parser.parse_args(argv)
    if not args.staging:
        print("Error: el reset de datos exige --staging.", file=sys.stderr)
        return 1
    settings = Settings()
    try:
        result = reset_staging_data(
            settings.database_url,
            settings.dev_study_id,
            rgb_env=settings.rgb_env,
            environment=settings.environment,
            production_markers=settings.production_db_markers,
        )
    except SeedingForbidden as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except psycopg.Error as error:
        # Never print the driver message as is: it can echo the connection string.
        print(f"Error de base de datos ({type(error).__name__}).", file=sys.stderr)
        return 1
    dev_status = "creado" if result.dev_created else "ya existía"
    demo_status = "sembrada" if result.demo_created else "ya existía"
    print(f"Staging reseteado: estudio de desarrollo {dev_status} · demo {demo_status}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
