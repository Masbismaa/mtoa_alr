"""OTP login dihapus: kode OTP cuma buat reset password, purpose wajib diisi app

Revision ID: e1f4a8c2b6d9
Revises: b3d7e2a9c4f1
Create Date: 2026-12-07 09:30:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "e1f4a8c2b6d9"
down_revision = "b3d7e2a9c4f1"
branch_labels = None
depends_on = None

def upgrade():
    # sisa OTP login udah ga bisa dipake di mana pun
    op.execute("DELETE FROM otp_codes WHERE purpose = 'login'")
    with op.batch_alter_table("otp_codes", schema=None) as batch_op:
        batch_op.alter_column("purpose", existing_type=sa.String(length=20), existing_nullable=False, server_default=None)

def downgrade():
    with op.batch_alter_table("otp_codes", schema=None) as batch_op:
        batch_op.alter_column("purpose", existing_type=sa.String(length=20), existing_nullable=False, server_default="login")
