"""Deskripsi folder Public bawaan: sebutan link diganti data

Revision ID: a3c5e7f9b1d4
Revises: d8e3f1a7c9b2
Create Date: 2026-12-10 09:30:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "a3c5e7f9b1d4"
down_revision = "d8e3f1a7c9b2"
branch_labels = None
depends_on = None

OLD_DESCRIPTION = "Links here can be viewed by every account. Only admins can add links"
NEW_DESCRIPTION = "Data here can be viewed by every account. Only admins can add data"


def replace_description(old_text, new_text):
    """Cuma folder Public bawaan yg deskripsinya belum diubah admin."""
    op.get_bind().execute(sa.text(
        "UPDATE categories SET description = :new_text "
        "WHERE name = 'Public' AND parent_id IS NULL AND user_id IS NULL AND description = :old_text"
    ), {"old_text": old_text, "new_text": new_text})


def upgrade():
    replace_description(OLD_DESCRIPTION, NEW_DESCRIPTION)


def downgrade():
    replace_description(NEW_DESCRIPTION, OLD_DESCRIPTION)
