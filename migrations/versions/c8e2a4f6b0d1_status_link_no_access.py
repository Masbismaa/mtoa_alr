"""Status link No Access: udah dicek tapi sistem ga bisa ngecek (dulu ikut 'Not checked')

Revision ID: c8e2a4f6b0d1
Revises: b4d6f8a0c2e5
Create Date: 2026-12-18 10:00:00.000000

"""
from alembic import op

revision = "c8e2a4f6b0d1"
down_revision = "b4d6f8a0c2e5"
branch_labels = None
depends_on = None

# catatan hasil cek yg sekarang masuk No Access (lihat check_target di link_check_service)
NO_ACCESS_NOTE_CONDITION = (
    "status_note LIKE 'Blocked:%' OR status_note IN ('Port is empty, can''t be checked', 'No URL or Address')"
)


def upgrade():
    with op.batch_alter_table("access_entries", schema=None) as batch_op:
        batch_op.drop_constraint(op.f("ck_access_entries_status_valid"), type_="check")
        batch_op.create_check_constraint(
            op.f("ck_access_entries_status_valid"), "status IN ('unknown', 'up', 'down', 'no_access')",
        )
    op.execute(f"UPDATE access_entries SET status = 'no_access' WHERE status = 'unknown' AND ({NO_ACCESS_NOTE_CONDITION})")


def downgrade():
    op.execute("UPDATE access_entries SET status = 'unknown' WHERE status = 'no_access'")
    with op.batch_alter_table("access_entries", schema=None) as batch_op:
        batch_op.drop_constraint(op.f("ck_access_entries_status_valid"), type_="check")
        batch_op.create_check_constraint(
            op.f("ck_access_entries_status_valid"), "status IN ('unknown', 'up', 'down')",
        )
