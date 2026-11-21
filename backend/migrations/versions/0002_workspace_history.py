"""Add owner-scoped saved research snapshots."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002_workspace_history"
down_revision = "0001_text_foundation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "workspace_saved_runs",
        sa.Column("owner_hash", sa.Text(), nullable=False),
        sa.Column("run_id", sa.Text(), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snapshot", JSONB(), nullable=False),
        sa.PrimaryKeyConstraint("owner_hash", "run_id", name="pk_workspace_saved_runs"),
        sa.CheckConstraint("expires_at > saved_at", name=op.f("ck_workspace_saved_runs_retention")),
    )
    op.create_index("ix_workspace_saved_runs_expires_at", "workspace_saved_runs", ["expires_at"])


def downgrade():
    raise RuntimeError("Destructive downgrade is unavailable for saved research history.")
