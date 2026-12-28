"""Add the singleton profile, template history and manual job listings."""

from alembic import op

revision = "0002_profile_jobs"
down_revision = "0001_foundation"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE profile (
            id bigint PRIMARY KEY CHECK (id = 1),
            current_revision_id bigint,
            current_template_id bigint
        );
        CREATE TABLE profile_revisions (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            profile_id bigint NOT NULL REFERENCES profile,
            version integer NOT NULL CHECK (version > 0),
            data jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (profile_id, version)
        );
        CREATE TABLE cv_templates (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            profile_id bigint NOT NULL REFERENCES profile,
            version integer NOT NULL CHECK (version > 0),
            name text NOT NULL,
            latex_template text NOT NULL,
            reviewed_at timestamptz NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (profile_id, version)
        );
        ALTER TABLE profile
            ADD FOREIGN KEY (current_revision_id) REFERENCES profile_revisions,
            ADD FOREIGN KEY (current_template_id) REFERENCES cv_templates;

        INSERT INTO profile (id) VALUES (1);
        INSERT INTO profile_revisions (profile_id, version, data)
        VALUES (1, 1, jsonb_build_object(
            'contact', jsonb_build_object('id', gen_random_uuid()),
            'summary', jsonb_build_object('id', gen_random_uuid()),
            'preferences', jsonb_build_object('id', gen_random_uuid(), 'country', 'Costa Rica'),
            'education', '[]'::jsonb, 'experience', '[]'::jsonb,
            'certifications', '[]'::jsonb, 'skills', '[]'::jsonb,
            'languages', '[]'::jsonb, 'projects', '[]'::jsonb
        ));
        UPDATE profile SET current_revision_id = (SELECT id FROM profile_revisions);

        CREATE TABLE employers (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            display_name text NOT NULL,
            normalized_name text NOT NULL
        );
        CREATE TABLE sources (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            connector_type text NOT NULL,
            config_key text NOT NULL,
            UNIQUE (connector_type, config_key)
        );
        INSERT INTO sources (connector_type, config_key) VALUES ('manual', 'manual');

        CREATE TABLE jobs (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            employer_id bigint NOT NULL REFERENCES employers,
            title text NOT NULL,
            location text NOT NULL,
            work_mode text NOT NULL CHECK (work_mode IN ('unknown','remote','hybrid','on_site')),
            description_text text NOT NULL,
            availability text NOT NULL DEFAULT 'unknown'
                CHECK (availability IN ('unknown','open','closed')),
            tracking_status text NOT NULL DEFAULT 'new' CHECK (tracking_status IN
                ('new','saved','in_review','applied','interview','offer','rejected','not_interested','archived')),
            first_seen_at timestamptz NOT NULL DEFAULT now(),
            last_seen_at timestamptz NOT NULL DEFAULT now(),
            content_revision integer NOT NULL DEFAULT 1 CHECK (content_revision > 0),
            content_hash text NOT NULL
        );
        CREATE INDEX jobs_employer_availability ON jobs (employer_id, availability);
        CREATE INDEX jobs_tracking_date ON jobs (tracking_status, last_seen_at);
        CREATE TABLE job_listings (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            source_id bigint NOT NULL REFERENCES sources,
            job_id bigint NOT NULL REFERENCES jobs,
            external_key text NOT NULL,
            source_url text NOT NULL,
            canonical_url text NOT NULL,
            first_seen_at timestamptz NOT NULL DEFAULT now(),
            last_seen_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (source_id, external_key)
        );
        CREATE INDEX job_listings_job ON job_listings (job_id);
        CREATE INDEX job_listings_canonical ON job_listings (canonical_url);
    """)


def downgrade() -> None:
    op.execute("""
        DROP TABLE job_listings, jobs, employers, sources;
        DROP TABLE profile, profile_revisions, cv_templates;
    """)
