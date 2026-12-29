"""Manual application records and append-only activity."""

from alembic import op

revision = "0006_applications"
down_revision = "0005_resumes"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE applications (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            job_id bigint UNIQUE NOT NULL REFERENCES jobs,
            mode text NOT NULL DEFAULT 'manual' CHECK (mode = 'manual'),
            version integer NOT NULL CHECK (version > 0),
            status text NOT NULL CHECK (status IN ('pending_review','ready','submitted','interview',
                'offer','rejected','withdrawn','unknown','failed')),
            status_on date NOT NULL,
            submitted_on date CHECK (submitted_on <= status_on),
            notes text NOT NULL CHECK (length(notes) <= 4000),
            resume_id uuid REFERENCES resumes,
            updated_at timestamptz NOT NULL,
            CHECK (status <> 'submitted' OR submitted_on IS NOT NULL)
        );
        CREATE INDEX applications_recent ON applications (updated_at DESC, id DESC);
        CREATE TABLE application_events (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            application_id bigint NOT NULL REFERENCES applications,
            version integer NOT NULL,
            actor text NOT NULL DEFAULT 'user' CHECK (actor = 'user'),
            action text NOT NULL CHECK (action IN ('created','status_changed','edited')),
            status text NOT NULL,
            status_on date NOT NULL,
            submitted_on date,
            notes text NOT NULL,
            resume_id uuid REFERENCES resumes,
            created_at timestamptz NOT NULL,
            UNIQUE (application_id, version)
        );
    """)


def downgrade() -> None:
    op.execute("DROP TABLE application_events, applications")
