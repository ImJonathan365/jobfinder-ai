"""Revision-bound assessments with at most one active inference."""

from alembic import op

revision = "0004_evaluations"
down_revision = "0003_discovery"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE evaluations (
            id uuid PRIMARY KEY,
            job_id bigint NOT NULL REFERENCES jobs,
            profile_revision_id bigint NOT NULL REFERENCES profile_revisions,
            job_content_revision integer NOT NULL,
            provider text NOT NULL,
            model text NOT NULL,
            prompt_version text NOT NULL,
            rubric_version text NOT NULL,
            input_hash text NOT NULL,
            status text NOT NULL CHECK (status IN
                ('queued','running','cancelling','succeeded','cancelled','failed','interrupted')),
            score integer CHECK (score BETWEEN 0 AND 100),
            result jsonb,
            error_code text,
            started_at timestamptz NOT NULL DEFAULT now(),
            finished_at timestamptz,
            CHECK ((status = 'succeeded') = (score IS NOT NULL)),
            CHECK ((status = 'succeeded') = (result IS NOT NULL))
        );
        CREATE UNIQUE INDEX evaluations_active ON evaluations ((true))
            WHERE status IN ('queued','running','cancelling');
        CREATE INDEX evaluations_current ON evaluations
            (job_id,profile_revision_id,job_content_revision,finished_at DESC);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE evaluations")
