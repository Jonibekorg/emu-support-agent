"""remember which page a document is a version of"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("page_key", sa.Text(), nullable=True))
    op.create_index(op.f("ix_documents_page_key"), "documents", ["page_key"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_documents_page_key"), table_name="documents")
    op.drop_column("documents", "page_key")
