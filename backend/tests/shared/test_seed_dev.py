import psycopg
import pytest

from backend.app.shared.config import Settings
from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.shared.seed_dev import (
    DEV_STUDY_NAME,
    NonLocalDatabase,
    SeedingForbidden,
    assert_local_database,
    assert_staging_database,
    production_db_markers,
    seed_dev_study,
)
from backend.app.study.domain.context import RequestContext, Role

STUDY_ID = Settings(_env_file=None).dev_study_id
STAGING_URL = (
    "postgresql://postgres.stagingref:s3cr3tpass@aws-0-eu-west-1.pooler.supabase.com:5432/postgres"
)
PRODUCTION_URL = (
    "postgresql://postgres.teiegxepgraxxsuisgtb:s3cr3tpass"
    "@aws-0-eu-west-1.pooler.supabase.com:5432/postgres"
)


class TestAssertLocalDatabase:
    @pytest.mark.parametrize(
        "url",
        [
            "postgresql://rgb:rgb@localhost:54329/rgb",
            "postgresql://rgb:rgb@127.0.0.1:5432/rgb",
            "postgresql://rgb:rgb@db:5432/rgb",
        ],
    )
    def test_accepts_local_hosts(self, url):
        assert_local_database(url)

    @pytest.mark.parametrize(
        "url",
        [
            "postgresql://postgres.abc:secret@aws-0-eu-west-1.pooler.supabase.com:5432/postgres",
            "postgresql://rgb:rgb@10.0.0.5:5432/rgb",
            "postgresql:///rgb?host=/cloudsql/project:region:instance",
        ],
    )
    def test_refuses_remote_hosts_without_leaking_credentials(self, url):
        with pytest.raises(NonLocalDatabase) as error:
            assert_local_database(url)

        assert "secret" not in str(error.value)

    def test_force_allows_any_host(self):
        assert_local_database("postgresql://u:p@db.example.com/x", force=True)


class TestStagingDatabase:
    def test_accepts_a_non_production_supabase_host_with_the_explicit_marker(self):
        assert_staging_database(STAGING_URL, rgb_env="staging", environment="staging")

    def test_accepts_a_local_database_when_the_marker_is_explicit(self):
        assert_staging_database(
            "postgresql://rgb:rgb@localhost:54329/rgb",
            rgb_env="staging",
            environment="staging",
        )

    @pytest.mark.parametrize("rgb_env", ["", "development", "local", "production", "prod"])
    def test_requires_rgb_env_staging(self, rgb_env):
        with pytest.raises(SeedingForbidden):
            assert_staging_database(STAGING_URL, rgb_env=rgb_env, environment="staging")

    @pytest.mark.parametrize("environment", ["production", "PRODUCTION", "prod"])
    def test_refuses_a_production_environment_even_with_the_marker(self, environment):
        with pytest.raises(SeedingForbidden):
            assert_staging_database(STAGING_URL, rgb_env="staging", environment=environment)

    def test_refuses_a_production_environment_even_when_rgb_env_says_staging(self):
        with pytest.raises(SeedingForbidden):
            assert_staging_database(STAGING_URL, rgb_env="staging", environment="production")

    @pytest.mark.parametrize(
        "url",
        [
            PRODUCTION_URL,
            "postgresql://postgres:s3cr3tpass@db.teiegxepgraxxsuisgtb.supabase.co:5432/postgres",
            "postgresql://u:s3cr3tpass@staging.example.com:5432/teiegxepgraxxsuisgtb",
            "postgresql://u:s3cr3tpass@staging.example.com:5432/rgb?host=db.teiegxepgraxxsuisgtb.supabase.co",
        ],
    )
    def test_refuses_a_connection_that_mentions_production(self, url):
        with pytest.raises(SeedingForbidden):
            assert_staging_database(url, rgb_env="staging", environment="staging")

    def test_the_production_markers_are_configurable(self):
        assert_staging_database(
            "postgresql://u:p@staging.example.com:5432/staging",
            rgb_env="staging",
            environment="staging",
            production_markers=["another-production-ref"],
        )
        with pytest.raises(SeedingForbidden):
            assert_staging_database(
                "postgresql://u:p@another-production-ref.example.com:5432/staging",
                rgb_env="staging",
                environment="staging",
                production_markers=["another-production-ref"],
            )

    def test_the_default_markers_include_the_known_production_project(self):
        assert "teiegxepgraxxsuisgtb" in production_db_markers([])

    def test_no_message_leaks_credentials(self):
        with pytest.raises(SeedingForbidden) as error:
            assert_staging_database(PRODUCTION_URL, rgb_env="staging", environment="staging")

        message = str(error.value)
        for secret in ("s3cr3tpass", "postgres.teiegxepgraxxsuisgtb", "postgresql://"):
            assert secret not in message

    def test_an_invalid_url_is_refused_without_echoing_it(self):
        with pytest.raises(SeedingForbidden) as error:
            assert_staging_database(
                "not a url :: s3cr3tpass", rgb_env="staging", environment="staging"
            )

        assert "s3cr3tpass" not in str(error.value)


class TestStagingCommandLine:
    @pytest.fixture(autouse=True)
    def never_connects(self, monkeypatch):
        calls = []

        def fake(*args, **kwargs):
            calls.append(args)
            return True

        monkeypatch.setattr("backend.app.shared.seed_dev.seed_dev_study", fake)
        self.calls = calls

    def run(self, monkeypatch, capsys, argv=(), **env):
        from backend.app.shared.seed_dev import main

        for name in (
            "DATABASE_URL",
            "ENVIRONMENT",
            "RGB_ENV",
            "PRODUCTION_DB_MARKERS",
            "DEV_STUDY_ID",
        ):
            monkeypatch.delenv(name, raising=False)
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        code = main(list(argv))
        return code, capsys.readouterr()

    def test_staging_seeds_when_the_marker_and_the_target_are_safe(self, monkeypatch, capsys):
        code, out = self.run(
            monkeypatch,
            capsys,
            ["--staging"],
            DATABASE_URL=STAGING_URL,
            ENVIRONMENT="staging",
            RGB_ENV="staging",
        )

        assert code == 0
        assert self.calls
        assert "s3cr3tpass" not in out.out + out.err

    def test_staging_refuses_without_the_rgb_env_marker(self, monkeypatch, capsys):
        code, _ = self.run(
            monkeypatch,
            capsys,
            ["--staging"],
            DATABASE_URL=STAGING_URL,
            ENVIRONMENT="staging",
        )

        assert code == 1
        assert self.calls == []

    def test_staging_refuses_the_production_database(self, monkeypatch, capsys):
        code, out = self.run(
            monkeypatch,
            capsys,
            ["--staging"],
            DATABASE_URL=PRODUCTION_URL,
            ENVIRONMENT="staging",
            RGB_ENV="staging",
        )

        assert code == 1
        assert self.calls == []
        assert "s3cr3tpass" not in out.out + out.err

    def test_staging_refuses_a_production_environment(self, monkeypatch, capsys):
        code, _ = self.run(
            monkeypatch,
            capsys,
            ["--staging"],
            DATABASE_URL=STAGING_URL,
            ENVIRONMENT="production",
            RGB_ENV="staging",
        )

        assert code == 1
        assert self.calls == []

    def test_without_staging_the_local_guard_still_applies(self, monkeypatch, capsys):
        code, _ = self.run(
            monkeypatch,
            capsys,
            DATABASE_URL="postgresql://u:s3cr3tpass@10.0.0.5/rgb",
            ENVIRONMENT="development",
        )

        assert code == 1
        assert self.calls == []

    def test_force_refuses_the_production_database(self, monkeypatch, capsys):
        code, out = self.run(
            monkeypatch,
            capsys,
            ["--force"],
            DATABASE_URL=PRODUCTION_URL,
            ENVIRONMENT="development",
        )

        assert code == 1
        assert self.calls == []
        assert "s3cr3tpass" not in out.out + out.err

    def test_force_still_allows_a_non_production_remote_database(self, monkeypatch, capsys):
        code, _ = self.run(
            monkeypatch,
            capsys,
            ["--force"],
            DATABASE_URL="postgresql://u:s3cr3tpass@dev.example.com:5432/rgb",
            ENVIRONMENT="development",
        )

        assert code == 0
        assert self.calls

    def test_force_refuses_a_production_environment(self, monkeypatch, capsys):
        code, _ = self.run(
            monkeypatch,
            capsys,
            ["--force"],
            DATABASE_URL="postgresql://rgb:rgb@localhost:54329/rgb",
            ENVIRONMENT="production",
        )

        assert code == 1
        assert self.calls == []


@pytest.mark.integration
class TestSeedDevStudy:
    @pytest.fixture
    def url(self, fresh_schema_url):
        url, _ = fresh_schema_url
        apply_migrations(url, MIGRATIONS_DIR)
        return url

    def _context(self):
        return RequestContext(study_id=STUDY_ID, user_id="sample-user", role=Role.PARTNER)

    def test_creates_the_fictitious_study_the_api_runs_as(self, url):
        assert seed_dev_study(url, STUDY_ID) is True

        with study_transaction(url, self._context()) as conn:
            rows = conn.execute("SELECT id::text, name FROM studies").fetchall()
        assert rows == [(STUDY_ID, DEV_STUDY_NAME)]

    def test_is_idempotent(self, url):
        seed_dev_study(url, STUDY_ID)

        assert seed_dev_study(url, STUDY_ID) is False

        with psycopg.connect(url) as conn:
            conn.execute("SELECT set_config('app.study_id', %s, true)", (STUDY_ID,))
            count = conn.execute("SELECT count(*) FROM studies").fetchone()[0]
        assert count == 1

    def test_makes_plan_setting_writes_possible(self, url):
        seed_dev_study(url, STUDY_ID)

        with study_transaction(url, self._context()) as conn:
            conn.execute(
                "INSERT INTO plan_templates (study_id, project_type, weeks) "
                "VALUES (%s, 'industrial', ARRAY[1,1,1,1,1,1,1])",
                (STUDY_ID,),
            )
