"""Seed the fictitious development study the API runs as (`Settings.dev_study_id`).

Development and staging only: `scripts/dev.sh` runs it after the migrations. It is deliberately
not a migration, so production never receives it. A local database needs no marker; any other
target needs either `--force` (a hand-made development database) or the explicit staging path
(`--staging` plus `RGB_ENV=staging` and a connection that does not identify production).
Idempotent.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable

import psycopg
from psycopg.conninfo import conninfo_to_dict

from backend.app.shared.config import PRODUCTION_ENVIRONMENTS, STAGING_ENV

DEV_STUDY_NAME = "Estudio de desarrollo"
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "db"})
# A hosted production database always carries one of these identifiers in the user, host or
# database name. The list is configurable with PRODUCTION_DB_MARKERS (comma-separated); the
# default protects the known production Supabase project even when nobody configures anything.
DEFAULT_PRODUCTION_DB_MARKERS = ("teiegxepgraxxsuisgtb",)


class SeedingForbidden(Exception):
    """The seed or reset was pointed at a target it must never touch."""


class NonLocalDatabase(SeedingForbidden):
    """The development seed was pointed at a database that does not look local."""


def assert_local_database(database_url: str, *, force: bool = False) -> None:
    if force:
        return
    host = conninfo_to_dict(database_url).get("host") or ""
    if host not in LOCAL_HOSTS:
        # The URL carries credentials, so the message never includes it.
        raise NonLocalDatabase(
            f"Refusing to seed development data into host {host!r}; use --force to override."
        )


def database_identity(database_url: str) -> tuple[list[str], list[str], list[str]]:
    """Lower-cased hosts, users and database names of a connection string.

    The Supabase project identifier travels in the user (`postgres.<ref>`), not only in the
    host, so production is checked against all three.
    """
    try:
        parts = conninfo_to_dict(database_url)
    except Exception:
        # The parser may echo part of the URL, which carries credentials: say nothing of it.
        raise ValueError("invalid database url") from None

    def values(key: str) -> list[str]:
        return [
            value.strip().lower() for value in str(parts.get(key) or "").split(",") if value.strip()
        ]

    return values("host") + values("hostaddr"), values("user"), values("dbname")


def production_db_markers(configured: Iterable[str] | str | None = None) -> tuple[str, ...]:
    """Production identifiers to refuse. An empty configuration keeps the safe default."""
    if isinstance(configured, str):
        configured = configured.split(",")
    markers = tuple(
        marker.strip().lower() for marker in (configured or ()) if marker and marker.strip()
    )
    return markers or DEFAULT_PRODUCTION_DB_MARKERS


def assert_not_production_database(
    database_url: str, production_markers: Iterable[str] | None = None
) -> None:
    """Refuse a connection whose identity names the production database.

    Used by the non-staging paths (`--force` included): a hand-made development database is fine,
    the production project is not. No message ever includes the URL or any credential.
    """
    try:
        hosts, users, databases = database_identity(database_url)
    except ValueError:
        raise SeedingForbidden("La URL de la base de datos no es válida.") from None
    markers = production_db_markers(production_markers)
    identity = hosts + users + databases
    if any(marker in value for marker in markers for value in identity):
        raise SeedingForbidden("La base de datos apunta al proyecto de producción; se rechaza.")


def assert_staging_database(
    database_url: str,
    *,
    rgb_env: str,
    environment: str = "",
    production_markers: Iterable[str] | None = None,
) -> None:
    """Allow a non-production remote database only for the explicit staging path.

    `RGB_ENV=staging` is required and production is refused always, whatever `--force` says. The
    message never includes the URL or any credential.
    """
    if (environment or "").strip().lower() in PRODUCTION_ENVIRONMENTS:
        raise SeedingForbidden("La siembra de staging no se ejecuta con ENVIRONMENT de producción.")
    if (rgb_env or "").strip().lower() != STAGING_ENV:
        raise SeedingForbidden("La siembra de staging exige RGB_ENV=staging.")
    try:
        hosts, users, databases = database_identity(database_url)
    except ValueError:
        raise SeedingForbidden("La URL de la base de datos no es válida.") from None
    markers = production_db_markers(production_markers)
    identity = hosts + users + databases
    if any(marker in value for marker in markers for value in identity):
        raise SeedingForbidden(
            "La base de datos de staging apunta al proyecto de producción; se rechaza."
        )


def seed_dev_study(database_url: str, study_id: str, name: str = DEV_STUDY_NAME) -> bool:
    """Insert the study if it is missing. Returns whether it was created."""
    with psycopg.connect(database_url) as conn:
        # `studies` forces RLS, so even the owner needs the study context to insert its own row.
        conn.execute("SELECT set_config('app.study_id', %s, true)", (study_id,))
        created = conn.execute(
            "INSERT INTO studies (id, name) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING",
            (study_id, name),
        ).rowcount
    return created == 1


def main(argv: list[str] | None = None) -> int:
    from backend.app.shared.config import Settings

    parser = argparse.ArgumentParser(description="Siembra el estudio ficticio de desarrollo.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="permite un host no local de desarrollo (nunca producción)",
    )
    parser.add_argument(
        "--staging",
        action="store_true",
        help="permite la base de staging (exige además RGB_ENV=staging)",
    )
    args = parser.parse_args(argv)
    settings = Settings()
    try:
        if args.staging:
            assert_staging_database(
                settings.database_url,
                rgb_env=settings.rgb_env,
                environment=settings.environment,
                production_markers=settings.production_db_markers,
            )
        else:
            if settings.environment.strip().lower() in PRODUCTION_ENVIRONMENTS:
                raise SeedingForbidden(
                    "La siembra de desarrollo no se ejecuta con ENVIRONMENT de producción."
                )
            assert_local_database(settings.database_url, force=args.force)
            assert_not_production_database(settings.database_url, settings.production_db_markers)
        created = seed_dev_study(settings.database_url, settings.dev_study_id)
    except SeedingForbidden as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except psycopg.Error as error:
        # Never print the driver message as is: it can echo the connection string.
        print(f"Error de base de datos ({type(error).__name__}).", file=sys.stderr)
        return 1
    print("Estudio de desarrollo:", "creado" if created else "ya existía")
    return 0


if __name__ == "__main__":
    sys.exit(main())
