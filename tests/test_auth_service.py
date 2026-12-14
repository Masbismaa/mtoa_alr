"""Test logika register, login password, dan CLI create-admin."""
import pytest

from app.extensions import db
from app.models import AuditLog, OtpCode, User
from app.services.auth_service import authenticate_user, register_user
from app.utils.constants import (
    AUDIT_ACTION_CREATE,
    AUDIT_ACTION_LOGIN,
    AUDIT_ACTION_LOGIN_FAILED,
    LOGIN_MAX_FAILED_COUNT,
    ROLE_ADMIN,
    ROLE_USER_ENTRY,
)
from app.utils.exceptions import AuthError

def build_register_dict(email="baru@spindo.com", password="PasswordKuat123"):
    """Helper: data register contoh."""
    return {
        "email": email,
        "password": password,
        "full_name": "User Baru",
        "department": "ICT",
        "job_title": "Staff",
    }

def count_audit(action):
    """Helper: hitung audit log dengan aksi tertentu."""
    return db.session.execute(db.select(db.func.count(AuditLog.id)).filter_by(action=action)).scalar()

# register
def test_register_user_success(app):
    """Positive: akun baru jadi user_entry, password di-hash, punya preferensi, kecatat di audit."""
    user = register_user(**build_register_dict())
    assert user.role == ROLE_USER_ENTRY
    assert user.password_hash.startswith("$argon2id$")
    assert user.preference is not None
    assert count_audit(AUDIT_ACTION_CREATE) == 1

def test_register_rejects_other_domain(app):
    """email di luar @spindo.com ditolak."""
    with pytest.raises(AuthError, match="@spindo.com"):
        register_user(**build_register_dict(email="orang@gmail.com"))

def test_register_rejects_duplicate_email(app, registered_user):
    """email yg udah ada (beda huruf besar/kecil) ditolak."""
    with pytest.raises(AuthError, match="already registered"):
        register_user(**build_register_dict(email="USER.LOGIN@spindo.com"))

def test_register_rejects_short_password(app):
    """password kependekan ditolak di service juga (bukan cuma di form)."""
    with pytest.raises(AuthError, match="at least"):
        register_user(**build_register_dict(password="abc1"))

# login password
def test_authenticate_user_success(app, registered_user, user_password):
    """email (dengan spasi & huruf besar) + password bener -> dapet user."""
    user = authenticate_user("  User.Login@Spindo.com ", user_password)
    assert user.id == registered_user.id

def test_authenticate_wrong_password(app, registered_user):
    """password salah -> pesan umum, kecatat audit, hitungan gagal akun nambah 1 (belum dikunci)."""
    with pytest.raises(AuthError, match="Incorrect email or password"):
        authenticate_user(registered_user.email, "PasswordSalah1")
    assert registered_user.failed_login_count == 1
    assert registered_user.locked_until is None
    assert count_audit(AUDIT_ACTION_LOGIN_FAILED) == 1

def test_authenticate_unknown_email_same_message(app):
    """email ga terdaftar pesannya sama persis, biar ga bisa ditebak."""
    with pytest.raises(AuthError, match="Incorrect email or password"):
        authenticate_user("ga.ada@spindo.com", "PasswordKuat123")

def test_login_blocked_after_max_failed(app, registered_user, user_password):
    """3x salah password -> akun dikunci (status Locked), password bener pun ditolak."""
    for _ in range(LOGIN_MAX_FAILED_COUNT):
        with pytest.raises(AuthError):
            authenticate_user(registered_user.email, "PasswordSalah1")
    with pytest.raises(AuthError, match="Too many login attempts"):
        authenticate_user(registered_user.email, user_password)
    assert registered_user.locked_until is not None

def test_login_without_otp(app, registered_user, user_password, capsys):
    """Login cukup password: login kecatat, ga ada OTP yg dibikin / dikirim."""
    authenticate_user(registered_user.email, user_password)
    assert registered_user.last_login_at is not None
    assert count_audit(AUDIT_ACTION_LOGIN) == 1
    assert db.session.execute(db.select(db.func.count(OtpCode.id))).scalar() == 0
    assert "Kode" not in capsys.readouterr().out

def test_login_success_resets_failed_count(app, registered_user, user_password):
    """Salah password sekali lalu bener -> hitungan gagal balik 0."""
    with pytest.raises(AuthError):
        authenticate_user(registered_user.email, "PasswordSalah1")
    authenticate_user(registered_user.email, user_password)
    assert registered_user.failed_login_count == 0

# CLI
def test_cli_create_admin(app):
    """perintah create-admin bikin akun ber-role admin."""
    result = app.test_cli_runner().invoke(args=[
        "create-admin",
        "--email", "admin.alr@spindo.com",
        "--full-name", "Admin ALR",
        "--department", "ICT",
        "--job-title", "Manager",
        "--password", "AdminKuat123",
    ])
    assert result.exit_code == 0, result.output
    admin = db.session.execute(db.select(User).filter_by(email="admin.alr@spindo.com")).scalar_one()
    assert admin.role == ROLE_ADMIN
