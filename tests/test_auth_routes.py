"""Test login (email + password), logout, dan rate limit."""
from app import create_app
from app.config import TestingConfig

def test_home_requires_login(client):
    """beranda ga bisa dibuka tanpa login."""
    response = client.get("/")
    assert response.status_code == 302
    assert "/auth/login" in response.location

def test_register_page_removed(client):
    """Negative: halaman daftar mandiri udah ga ada, login cuma nyuruh hubungi admin."""
    assert client.get("/auth/register").status_code == 404
    login_text = client.get("/auth/login").get_data(as_text=True)
    assert "auth/register" not in login_text and "Contact the ICT admin" in login_text

def test_full_login_flow(client, registered_user, user_password):
    """login email + password -> langsung masuk beranda, ga ada langkah OTP."""
    login_response = client.post("/auth/login", data={"email": registered_user.email, "password": user_password})
    assert login_response.status_code == 302
    assert login_response.location.endswith("/")

    home_response = client.get("/")
    assert home_response.status_code == 200
    assert "User Login" in home_response.get_data(as_text=True)

def test_otp_login_page_removed(client):
    """Negative: halaman OTP login udah ga ada."""
    assert client.get("/auth/otp").status_code == 404
    assert client.post("/auth/otp/resend").status_code in (400, 404)

def test_login_wrong_password_shows_generic_error(client, registered_user):
    """password salah -> tetep di halaman login + pesan umum."""
    response = client.post("/auth/login", data={"email": registered_user.email, "password": "PasswordSalah1"})
    assert response.status_code == 200
    assert "Incorrect email or password" in response.get_data(as_text=True)

def test_logout(client, registered_user, user_password):
    """abis logout, beranda ga bisa dibuka lagi."""
    client.post("/auth/login", data={"email": registered_user.email, "password": user_password})
    logout_response = client.post("/auth/logout")
    assert logout_response.status_code == 302
    assert "/auth/login" in client.get("/").location

def test_login_rate_limit_returns_429(monkeypatch):
    """lebih dari 10x POST login per menit -> diblok (429)."""
    monkeypatch.setattr(TestingConfig, "RATELIMIT_ENABLED", True)
    limited_client = create_app("testing").test_client()
    status_code_list = [limited_client.post("/auth/login", data={}).status_code for _ in range(11)]
    assert status_code_list[:10] == [200] * 10
    assert status_code_list[10] == 429
