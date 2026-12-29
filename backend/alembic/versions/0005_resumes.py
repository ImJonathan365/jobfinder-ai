"""Store immutable CV versions. Artifact filenames derive only from the revision UUID."""

from alembic import op

revision = "0005_resumes"
down_revision = "0004_evaluations"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE resumes (
            id uuid PRIMARY KEY,
            parent_id uuid REFERENCES resumes,
            job_id bigint NOT NULL REFERENCES jobs,
            job_content_revision integer NOT NULL,
            profile_revision_id bigint NOT NULL REFERENCES profile_revisions,
            evaluation_id uuid REFERENCES evaluations,
            template_id bigint REFERENCES cv_templates,
            language text NOT NULL CHECK (language IN ('en', 'es')),
            model text NOT NULL,
            prompt_version text NOT NULL,
            input_hash text NOT NULL,
            status text NOT NULL CHECK (status IN
                ('queued','running','cancelling','draft','succeeded','failed','cancelled','interrupted')),
            content jsonb,
            pdf_sha256 text,
            tex_sha256 text,
            error_code text,
            started_at timestamptz NOT NULL DEFAULT now(),
            finished_at timestamptz,
            approved_at timestamptz,
            CHECK ((status = 'succeeded') = (pdf_sha256 IS NOT NULL)),
            CHECK ((status = 'succeeded') = (tex_sha256 IS NOT NULL)),
            CHECK (approved_at IS NULL OR status = 'succeeded'),
            CHECK (status NOT IN ('draft','succeeded') OR content IS NOT NULL)
        );
        CREATE INDEX resumes_history ON resumes (job_id,started_at DESC);
        CREATE UNIQUE INDEX resumes_active ON resumes ((true))
            WHERE status IN ('queued','running','cancelling');
    """)


def downgrade() -> None:
    op.execute("DROP TABLE resumes")
