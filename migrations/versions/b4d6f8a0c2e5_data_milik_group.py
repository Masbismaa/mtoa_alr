"""Data yg dibuat lewat group disimpen di group itu (judul cukup unik per group)

Revision ID: b4d6f8a0c2e5
Revises: a3c5e7f9b1d4
Create Date: 2026-12-10 14:30:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "b4d6f8a0c2e5"
down_revision = "a3c5e7f9b1d4"
branch_labels = None
depends_on = None


def upgrade():
    # group dihapus -> datanya ga ikut kehapus, balik jadi data pribadi pembuatnya
    with op.batch_alter_table("access_entries") as batch_op:
        batch_op.add_column(sa.Column("group_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key("fk_access_entries_group_id", "groups", ["group_id"], ["id"], ondelete="SET NULL")
        batch_op.create_index("ix_access_entries_group_id", ["group_id"])


def downgrade():
    with op.batch_alter_table("access_entries") as batch_op:
        batch_op.drop_index("ix_access_entries_group_id")
        batch_op.drop_constraint("fk_access_entries_group_id", type_="foreignkey")
        batch_op.drop_column("group_id")
