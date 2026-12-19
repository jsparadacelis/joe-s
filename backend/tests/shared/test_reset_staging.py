"""The staging reset empties the data and seeds it again, and never works against production."""

import psycopg
import pytest

from backend.app.shared.config import Settings
from backend.app.shared.demo_data import DEMO_STUDY_ID, DEMO_STUDY_NAME
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.shared.reset_staging import reset_staging_data
from backend.app.shared.seed_demo import seed_demo
from backend.app.shared.seed_dev import DEV_STUDY_NAME, SeedingForbidden, seed_dev_study

STUDY_ID = Settings(_env_file=None).dev_study_id
SENTINEL_STUDY_ID = "00000000-0000-0000-0000-00000000f001"

pytestmark = pytest.mark.integration


@pytest.fixture
def seeded(fresh_schema_url):
    url, _ = fresh_schema_url
    apply_migrations(url, MIGRATIONS_DIR)
    seed_dev_study(url, STUDY_ID)
    seed_demo(url)
    return url


def reset(url):
    reset_staging_data(url, STUDY_ID, rgb_env="staging", environment="staging")


def study_name(url, study_id):
    with psycopg.connect(url) as conn:
        conn.execute("SELECT set_config('app.study_id', %s, true)", (study_id,))
        row = conn.execute("SELECT name FROM studies WHERE id = %s::uuid", (study_id,)).fetchone()
    return row[0] if row else None


class TestResetStagingData:
    def test_empties_the_data_and_seeds_the_fictitious_studies_again(self, seeded):
        with psycopg.connect(seeded) as conn:
            conn.execute("SELECT set_config('app.study_id', %s, true)", (SENTINEL_STUDY_ID,))
            conn.execute(
                "INSERT INTO studies (id, name) VALUES (%s::uuid, %s)",
                (SENTINEL_STUDY_ID, "Estudio centinela"),
            )
            conn.commit()

        reset(seeded)

        assert study_name(seeded, SENTINEL_STUDY_ID) is None
        assert study_name(seeded, STUDY_ID) == DEV_STUDY_NAME
        assert study_name(seeded, DEMO_STUDY_ID) == DEMO_STUDY_NAME

    def test_keeps_the_schema_migrations_table(self, seeded):
        with psycopg.connect(seeded) as conn:
            before = conn.execute("SELECT count(*) FROM schema_migrations").fetchone()[0]

        reset(seeded)

        with psycopg.connect(seeded) as conn:
            after = conn.execute("SELECT count(*) FROM schema_migrations").fetchone()[0]
        assert after == before

    def test_the_audit_triggers_are_enabled_again(self, seeded):
        reset(seeded)

        with psycopg.connect(seeded) as conn:
            with pytest.raises(psycopg.Error):
                conn.execute("DELETE FROM audit_events")

    def test_is_idempotent(self, seeded):
        reset(seeded)

        reset(seeded)

        assert study_name(seeded, DEMO_STUDY_ID) == DEMO_STUDY_NAME

    def test_refuses_the_demo_study_as_development_study(self, seeded):
        with pytest.raises(SeedingForbidden):
            reset_staging_data(seeded, DEMO_STUDY_ID, rgb_env="staging", environment="staging")

    def test_refuses_a_production_target(self):
        with pytest.raises(SeedingForbidden):
            reset_staging_data(
                "postgresql://postgres.teiegxepgraxxsuisgtb:s3cr3tpass"
                "@aws-0-eu-west-1.pooler.supabase.com:5432/postgres",
                STUDY_ID,
                rgb_env="staging",
                environment="staging",
            )

    def test_refuses_without_the_staging_marker(self):
        with pytest.raises(SeedingForbidden):
            reset_staging_data(
                "postgresql://postgres.stagingref:s3cr3tpass"
                "@aws-0-eu-west-1.pooler.supabase.com:5432/postgres",
                STUDY_ID,
                rgb_env="development",
                environment="staging",
            )
