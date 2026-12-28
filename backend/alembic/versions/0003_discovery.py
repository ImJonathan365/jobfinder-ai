"""Register reviewed boards and persist search progress and schedule settings."""

from alembic import op

revision = "0003_discovery"
down_revision = "0002_profile_jobs"


def upgrade() -> None:
    op.execute("""
        ALTER TABLE sources
            ADD COLUMN employer_id bigint REFERENCES employers,
            ADD COLUMN enabled boolean NOT NULL DEFAULT false,
            ADD COLUMN access_status text NOT NULL DEFAULT 'unknown'
                CHECK (access_status IN ('unknown','verified','blocked')),
            ADD COLUMN access_reviewed_at timestamptz,
            ADD COLUMN last_success_at timestamptz,
            ADD COLUMN retry_after timestamptz,
            ADD COLUMN last_error text,
            ADD CONSTRAINT source_access CHECK (NOT enabled OR
                (access_status = 'verified' AND access_reviewed_at IS NOT NULL
                 AND employer_id IS NOT NULL AND connector_type = 'greenhouse'));

        CREATE TABLE settings (
            id integer PRIMARY KEY CHECK (id = 1),
            schedule_enabled boolean NOT NULL DEFAULT false,
            daily_time time NOT NULL DEFAULT '08:00',
            timezone text NOT NULL DEFAULT 'America/Costa_Rica',
            run_timeout_seconds integer NOT NULL DEFAULT 3600
                CHECK (run_timeout_seconds BETWEEN 30 AND 3600)
        );
        INSERT INTO settings (id) VALUES (1);

        CREATE TABLE search_runs (
            id uuid PRIMARY KEY,
            trigger text NOT NULL CHECK (trigger IN ('manual','scheduled')),
            profile_revision_id bigint NOT NULL REFERENCES profile_revisions,
            config_snapshot jsonb NOT NULL,
            status text NOT NULL CHECK (status IN ('queued','running','cancelling',
                'succeeded','partial','failed','cancelled','interrupted')),
            phase text NOT NULL,
            started_at timestamptz NOT NULL DEFAULT now(),
            finished_at timestamptz,
            cancel_requested_at timestamptz,
            error_code text
        );
        CREATE UNIQUE INDEX one_active_search ON search_runs ((1))
            WHERE status IN ('queued','running','cancelling');
        CREATE INDEX search_history ON search_runs (started_at DESC, id DESC);

        CREATE TABLE search_source_results (
            run_id uuid REFERENCES search_runs,
            source_id bigint REFERENCES sources,
            status text NOT NULL CHECK (status IN ('pending','running','succeeded',
                'partial','failed','cancelled','interrupted','skipped')),
            counts jsonb NOT NULL,
            started_at timestamptz,
            finished_at timestamptz,
            error_code text,
            PRIMARY KEY (run_id, source_id)
        );
    """)


def downgrade() -> None:
    op.execute("""
        DROP TABLE search_source_results, search_runs, settings;
        ALTER TABLE sources DROP CONSTRAINT source_access, DROP COLUMN employer_id,
            DROP COLUMN enabled, DROP COLUMN access_status, DROP COLUMN access_reviewed_at,
            DROP COLUMN last_success_at, DROP COLUMN retry_after, DROP COLUMN last_error;
    """)
