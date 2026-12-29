"""Allow reviewed Lever and Ashby sources and record board availability checks."""

from alembic import op

revision = "0007_public_boards"
down_revision = "0006_applications"


def upgrade() -> None:
    op.execute("""
        ALTER TABLE sources DROP CONSTRAINT source_access,
            ADD COLUMN lever_location text CHECK (lever_location IS NULL OR connector_type = 'lever'),
            ADD CONSTRAINT source_access CHECK (NOT enabled OR
                (access_status = 'verified' AND access_reviewed_at IS NOT NULL
                 AND employer_id IS NOT NULL AND connector_type IN ('greenhouse','lever','ashby')));
        CREATE UNIQUE INDEX source_board_case ON sources (connector_type, lower(config_key))
            WHERE connector_type IN ('lever','ashby');
        ALTER TABLE jobs ADD COLUMN availability_checked_at timestamptz;
    """)


def downgrade() -> None:
    op.execute("""
        UPDATE sources SET enabled = false WHERE connector_type IN ('lever','ashby');
        DROP INDEX source_board_case;
        ALTER TABLE sources DROP CONSTRAINT source_access, DROP COLUMN lever_location,
            ADD CONSTRAINT source_access CHECK (NOT enabled OR
                (access_status = 'verified' AND access_reviewed_at IS NOT NULL
                 AND employer_id IS NOT NULL AND connector_type = 'greenhouse'));
        ALTER TABLE jobs DROP COLUMN availability_checked_at;
    """)
