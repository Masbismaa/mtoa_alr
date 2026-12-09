"""Test revisi: General tanpa username/access note, tombol tema animasi, default APP_ENV."""
import re
from datetime import datetime, timezone
from app import resolve_config_name
from app.services.access_entry_service import create_access_entry
from app.utils.constants import VISIBILITY_PRIVATE
from app.utils.datetime_helper import format_local_datetime
from tests.conftest import entry_place

def build_entry_dict(category, title, **override_dict):
    """Helper: data link contoh."""
    entry_dict = {
        **entry_place(category), "title": title, "url": "https://hr.spindo.com",
        "address": "", "port": "", "username": "", "access_note": "", "description": "",
        "visibility": VISIBILITY_PRIVATE,
    }
    entry_dict.update(override_dict)
    return entry_dict

def test_general_entry_drops_access_field(app, registered_user, category_dict):
    """Negative: username & access note yg dikirim paksa ke kategori General ga disimpen."""
    entry = create_access_entry(
        registered_user,
        build_entry_dict("General", "Panduan VPN", username="admin", access_note="Login via SSO"),
        [("Langkah", "<p>Buka aplikasi VPN</p>")],
    )
    assert entry.username is None
    assert entry.access_note is None

def test_web_entry_keeps_access_field(app, registered_user, category_dict):
    """Positive: kategori selain General tetep nyimpen username & access note."""
    entry = create_access_entry(registered_user, build_entry_dict("Web", "Portal HR", username="admin", access_note="Login via SSO"))
    assert entry.username == "admin"
    assert entry.access_note == "Login via SSO"

def test_general_form_hides_access_field(logged_in_client, category_dict):
    """Positive: form type General (dikirim ulang karena Title kosong) nyembunyiin kolom Username & Access Note dari awal."""
    html_text = logged_in_client.post("/entries/new", data={"entry_type": "General", "title": ""}).get_data(as_text=True)
    assert 'data-has-access-field="false"' in html_text
    assert "<div data-access-field hidden>" in html_text
    # access note bukan tempat password
    assert "Do not enter passwords here." in html_text

def test_theme_toggle_shows_day_night_switch(logged_in_client):
    """Tombol tema menampilkan adegan siang/malam dan status switch yang aksesibel."""
    response = logged_in_client.get("/")
    assert response.status_code == 200
    toggle_match = re.search(
        r'<button\b[^>]*\bdata-theme-toggle\b[^>]*>.*?</button>',
        response.get_data(as_text=True),
        re.DOTALL,
    )
    assert toggle_match is not None, "Tombol pengganti tema tidak ditemukan"
    toggle_html = toggle_match.group(0)
    assert 'role="switch"' in toggle_html
    assert 'aria-label="Dark mode"' in toggle_html
    assert 'aria-checked="false"' in toggle_html
    assert 'class="theme-toggle-day"' in toggle_html
    assert 'class="theme-toggle-night"' in toggle_html

def test_page_title_has_single_suffix(logged_in_client):
    """Positive: judul tab browser cuma sekali '- ALR', tanpa MTOA."""
    html_text = logged_in_client.get("/dashboard/").get_data(as_text=True)
    assert "<title>Dashboard - ALR</title>" in html_text
    assert "MTOA" not in html_text

def test_local_datetime_uses_indonesian_month():
    """Positive: bulan tampil versi Indonesia, sama kayak di Excel."""
    assert format_local_datetime(datetime(2026, 10, 5, 3, 7, tzinfo=timezone.utc)) == "05 Oct 2026, 10:07 WIB"

def test_app_env_defaults_to_production(monkeypatch):
    """Negative (security): APP_ENV lupa diisi -> dianggap production, bukan development."""
    monkeypatch.delenv("APP_ENV", raising=False)
    assert resolve_config_name() == "production"
    monkeypatch.setenv("APP_ENV", "development")
    assert resolve_config_name() == "development"
    assert resolve_config_name("testing") == "testing"
