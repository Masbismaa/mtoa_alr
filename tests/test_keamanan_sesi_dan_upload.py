"""Regresi replay cookie, pengiriman OTP, SSRF, dan kuota lampiran."""
import hashlib
import re
import ssl
from unittest.mock import MagicMock

import pytest

from app import create_app
from app.extensions import db
from app.models import Attachment, OtpCode
from app.security.link_target_guard import LinkTargetBlockedError, resolve_safe_ip
from app.security.login_loader import load_user
from app.services import auth_service, notification_service
from app.services.attachment_service import enforce_upload_quota
from app.services.user_service import toggle_user_active
from app.utils.exceptions import ValidationError


def test_replayed_cookie_rejected_after_logout(tmp_path):
    # Tidak memakai fixture app yang menahan context: tiap request harus memuat ulang user.
    app = create_app("testing")
    app.config["UPLOAD_FOLDER"] = str(tmp_path / "uploads")
    with app.app_context():
        db.create_all()
        auth_service.register_user("replay@spindo.com", "PasswordKuat123", "Replay", "ICT", "Staff")
    try:
        original = app.test_client()
        original.post("/auth/login", data={"email": "replay@spindo.com", "password": "PasswordKuat123"})
        stolen = app.test_client()
        stolen.set_cookie("session", original.get_cookie("session").value)
        assert stolen.get("/").status_code == 200
        assert original.post("/auth/logout").status_code == 302
        assert stolen.get("/").status_code == 302
    finally:
        with app.app_context():
            db.session.remove()
            db.drop_all()


def test_old_session_not_revived_by_reactivation(app, admin_user, registered_user):
    old_id = registered_user.get_id()
    toggle_user_active(admin_user, registered_user)
    toggle_user_active(admin_user, registered_user)
    assert load_user(old_id) is None
    assert load_user(registered_user.get_id()) == registered_user
    assert load_user(str(registered_user.id)) is None


def test_failed_reset_code_delivery_stays_silent(app, registered_user, monkeypatch):
    """Negative (security): kode reset gagal kekirim cuma dicatat, layarnya tetep sama biar ga bocor."""
    def fail_delivery(*args):
        raise OSError("smtp secret should not appear")
    monkeypatch.setattr(auth_service, "send_otp_code", fail_delivery)
    assert auth_service.start_password_reset(registered_user.email)["email"] == registered_user.email
    assert db.session.scalar(db.select(OtpCode).order_by(OtpCode.id.desc()).limit(1)).purpose == "reset"


def test_smtp_encrypts_before_authentication(app, registered_user, monkeypatch):
    app.config.update(OTP_DELIVERY_MODE="smtp", SMTP_HOST="mail.test", SMTP_FROM="otp@test.local",
                      SMTP_USERNAME="relay-user", SMTP_PASSWORD="dummy")
    connection = MagicMock()
    connection.__enter__.return_value = connection
    monkeypatch.setattr(notification_service.smtplib, "SMTP", MagicMock(return_value=connection))
    notification_service.send_otp_code(registered_user, "123456")
    methods = [call[0] for call in connection.method_calls]
    assert methods == ["ehlo", "starttls", "ehlo", "login", "send_message"]
    context = connection.starttls.call_args.kwargs["context"]
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    assert connection.send_message.call_args.args[0]["To"] == registered_user.email


def test_otp_email_has_autofill_link(app, registered_user, monkeypatch):
    """Positive: email kode reset punya tombol yg buka halaman reset dgn kode di #fragment (ga kekirim ke server)."""
    app.config.update(OTP_DELIVERY_MODE="smtp", SMTP_HOST="mail.test", SMTP_FROM="otp@test.local")
    connection = MagicMock()
    connection.__enter__.return_value = connection
    monkeypatch.setattr(notification_service.smtplib, "SMTP", MagicMock(return_value=connection))
    with app.test_request_context():
        notification_service.send_otp_code(registered_user, "123456")
    html = connection.send_message.call_args.args[0].get_body(("html",)).get_content()
    assert "/auth/reset#code=123456" in html and "Isi Kode Otomatis" in html


@pytest.mark.parametrize("pin, sent",[(hashlib.sha256(b"cert-der").hexdigest(), True), ("0" * 64, False)])
def test_smtp_pinned_cert_checked_before_login(app, registered_user, monkeypatch, pin, sent):
    app.config.update(OTP_DELIVERY_MODE="smtp", SMTP_HOST="mail.test", SMTP_FROM="otp@test.local", SMTP_SECURITY="ssl",
                      SMTP_PORT=465, SMTP_USERNAME="relay-user", SMTP_PASSWORD="dummy", SMTP_CERT_SHA256=pin)
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.sock.getpeercert.return_value = b"cert-der"
    monkeypatch.setattr(notification_service.smtplib, "SMTP_SSL", MagicMock(return_value=connection))
    if sent:
        notification_service.send_otp_code(registered_user, "123456")
    else:
        with pytest.raises(ssl.SSLError):
            notification_service.send_otp_code(registered_user, "123456")
    assert connection.login.called is sent and connection.send_message.called is sent


@pytest.mark.parametrize("ip", ["10.0.0.1", "192.168.1.1", "fc00::1", "100.100.100.200", "2002:7f00:1::"])
def test_non_public_targets_blocked_by_default(ip):
    with pytest.raises(LinkTargetBlockedError):
        resolve_safe_ip(ip, 80, allow_private=False)


def test_cgnat_blocked_even_in_intranet_mode():
    with pytest.raises(LinkTargetBlockedError):
        resolve_safe_ip("100.100.100.200", 80, allow_private=True)


def test_quota_counts_previously_stored_files(app, registered_user, category_dict):
    from app.models import AccessEntry
    entry = AccessEntry(user_id=registered_user.id, category_id=category_dict["Web"].id, title="Quota")
    entry.attachment_list.append(Attachment(user_id=registered_user.id, original_filename="old.txt",
                                           stored_filename="old.txt", content_type="text/plain", file_size=8))
    db.session.add(entry)
    db.session.commit()
    app.config["UPLOAD_USER_QUOTA_BYTES"] = 10
    with pytest.raises(ValidationError):
        enforce_upload_quota(registered_user, [{"content_bytes": b"123"}])


def test_security_headers_and_no_cache(client):
    response = client.get("/auth/login")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert response.headers["Cache-Control"] == "private, no-store"


def test_email_has_html_signature_and_escapes_name(app, registered_user, monkeypatch):
    app.config.update(OTP_DELIVERY_MODE="smtp", SMTP_HOST="mail.test", SMTP_FROM="otp@test.local")
    connection = MagicMock()
    connection.__enter__.return_value = connection
    monkeypatch.setattr(notification_service.smtplib, "SMTP", MagicMock(return_value=connection))
    registered_user.full_name = "<b>Budi</b>"
    notification_service.send_activation_link(registered_user, "http://localhost/auth/activate/abc")
    message = connection.send_message.call_args.args[0]
    text = message.get_body(("plain",)).get_content()
    html = message.get_body(("html",)).get_content()
    assert "ICT SPINDO" in text and "ICT SPINDO" in re.sub(r"<[^>]+>", "", html)
    assert "http://localhost/auth/activate/abc" in text and 'href="http://localhost/auth/activate/abc"' in html
    assert "<b>Budi</b>" not in html and "&lt;b&gt;Budi&lt;/b&gt;" in html
    assert 'src="cid:spindo-logo"' in html and any(part["Content-ID"] == "<spindo-logo>" for part in message.walk())
