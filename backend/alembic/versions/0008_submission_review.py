"""Record local consent changes and reserve a single submission per canonical job."""

from alembic import op

revision = "0008_submission_review"
down_revision = "0007_public_boards"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE submission_policies (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            employer_id bigint REFERENCES employers,
            enabled boolean NOT NULL,
            threshold integer NOT NULL CHECK (threshold BETWEEN 1 AND 100),
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX submission_latest ON submission_policies (employer_id, id DESC);
        CREATE TABLE submission_reviews (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            job_id bigint NOT NULL REFERENCES jobs,
            scope text NOT NULL,
            confirmations jsonb NOT NULL,
            reasons jsonb NOT NULL,
            status text NOT NULL CHECK (status IN ('pending_review','sending','submitted','unknown')),
            receipt text,
            created_at timestamptz NOT NULL DEFAULT now(),
            CHECK ((status = 'submitted') = (receipt IS NOT NULL))
        );
        CREATE INDEX submission_history ON submission_reviews (job_id, id DESC);
        CREATE UNIQUE INDEX submission_once ON submission_reviews (job_id)
            WHERE status <> 'pending_review';
    """)


def downgrade() -> None:
    op.execute("DROP TABLE submission_reviews, submission_policies")
