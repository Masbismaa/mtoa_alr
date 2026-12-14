"""Test halaman Daftar Link (search, filter, copy, truncate, pagination) + Dashboard yg sekarang cuma ringkasan."""
from app.services import entry_table_service
from app.services.access_entry_service import create_access_entry, update_access_entry
from app.services.dashboard_service import list_team_activity
from app.utils.constants import VISIBILITY_PRIVATE
from tests.conftest import entry_place

def build_entry_dict(category, title, url, **override_dict):
    """Helper: data link contoh."""
    entry_dict = {
        **entry_place(category), "title": title, "url": url,
        "address": "", "port": "", "username": "", "access_note": "", "description": "",
        "visibility": VISIBILITY_PRIVATE,
    }
    entry_dict.update(override_dict)
    return entry_dict

def test_dashboard_search_filters_table(logged_in_client, registered_user, category_dict):
    """Positive: cuma data yg cocok yg tampil."""
    web = "Web"
    create_access_entry(registered_user, build_entry_dict(web, "Portal HR", "https://hr.spindo.com"))
    create_access_entry(registered_user, build_entry_dict(web, "Router Lantai 2", "https://router.spindo.com"))
    html_text = logged_in_client.get("/entries/?q=router").get_data(as_text=True)
    assert "Router Lantai 2" in html_text
    assert "Portal HR" not in html_text

def test_dashboard_category_filter(logged_in_client, registered_user, category_dict):
    """Positive: filter type dari URL."""
    create_access_entry(registered_user, build_entry_dict("Web", "Portal HR", "https://hr.spindo.com"))
    create_access_entry(registered_user, build_entry_dict(
        "Network", "Switch Core", "", address="10.0.0.2", port="22",
    ))
    html_text = logged_in_client.get("/entries/?entry_type=Network").get_data(as_text=True)
    # cek tabel Daftar Link aja
    table_html = html_text.split('id="daftar_link"')[1]
    assert "Switch Core" in table_html
    assert "Portal HR" not in table_html

def test_dashboard_ignores_invalid_params(logged_in_client, category_dict):
    """Negative: parameter ngaco ga bikin error."""
    response = logged_in_client.get("/entries/?page=abc&category_id=xyz&visibility=hack")
    assert response.status_code == 200

def test_dashboard_has_copy_button(logged_in_client, registered_user, category_dict, read_entry_table):
    """Positive: kolom URL / Address (yg ada tombol copy-nya) bawa URL lengkap."""
    create_access_entry(registered_user, build_entry_dict("Web", "Portal HR", "https://hr.spindo.com"))
    payload = read_entry_table(logged_in_client, "/entries/?run=1")
    assert payload["rows"][0]["access_text"] == "https://hr.spindo.com"

def test_dashboard_truncates_long_description(logged_in_client, registered_user, category_dict, read_entry_table):
    """Positive: deskripsi panjang dikirim utuh, dipotong di React."""
    long_text = "A" * 200
    create_access_entry(registered_user, build_entry_dict(
        "Web", "Portal HR", "https://hr.spindo.com", description=long_text,
    ))
    payload = read_entry_table(logged_in_client, "/entries/?run=1")
    assert payload["rows"][0]["description"] == long_text

def test_dashboard_empty_search_result(logged_in_client, category_dict):
    """Positive: pencarian kosong nampilin pesan + tombol reset."""
    html_text = logged_in_client.get("/entries/?q=zzzz").get_data(as_text=True)
    assert "No results" in html_text
    assert "Reset filter" in html_text

def test_pagination_link_keeps_filter(logged_in_client, registered_user, category_dict, monkeypatch, read_entry_table):
    """Positive: ada halaman berikutnya & kriteria yg dibawa ke halaman itu tetep ada filternya."""
    monkeypatch.setattr(entry_table_service, "PER_PAGE", 1)
    web = "Web"
    create_access_entry(registered_user, build_entry_dict(web, "Link A", "https://a.spindo.com"))
    create_access_entry(registered_user, build_entry_dict(web, "Link B", "https://b.spindo.com"))
    payload = read_entry_table(logged_in_client, "/entries/?entry_type=Web")
    assert payload["pages"] == 2 and payload["page_list"] == [1, 2]
    assert payload["query"] == {"run": ["1"], "entry_type": ["Web"]}

def test_dashboard_is_summary_only(logged_in_client, registered_user, category_dict):
    """Positive: Dashboard cuma ringkasan seluruh data (ga ada tabel & kriteria), ada jalan ke Daftar Link."""
    create_access_entry(registered_user, build_entry_dict("Web", "Portal HR", "https://hr.spindo.com"))
    html_text = logged_in_client.get("/").get_data(as_text=True)
    assert 'id="daftar_link"' not in html_text and "data-selection-form" not in html_text
    assert 'href="/entries/"' in html_text


def test_user_entry_dashboard_has_no_private_card(logged_in_client, category_dict):
    """Positive: kartu Private dibuang buat User Entry, udah diwakili Your links."""
    html_text = logged_in_client.get("/dashboard/").get_data(as_text=True)
    assert 'small">Your data</div>' in html_text and 'small">Private</div>' not in html_text

def test_dashboard_old_filter_url_redirects(logged_in_client):
    """Positive: link lama /?q=... dilempar ke Daftar Link + kriterianya tetep, langsung ke tabel."""
    response = logged_in_client.get("/?q=router&visibility=public")
    assert response.status_code == 302
    assert response.location.endswith("/entries/?q=router&visibility=public#daftar_link")

def test_entry_list_heading_shows_scope(logged_in_client, registered_user, category_dict):
    """Positive: judul tabel bedain seluruh data vs hasil pencarian."""
    create_access_entry(registered_user, build_entry_dict("Web", "Portal HR", "https://hr.spindo.com"))
    assert "All data: 1" in logged_in_client.get("/entries/?run=1").get_data(as_text=True)
    assert "Search results: 0" in logged_in_client.get("/entries/?q=zzzz").get_data(as_text=True)


def test_team_activity_groups_public_links(app, registered_user, admin_user, category_dict):
    for number in range(3):
        create_access_entry(admin_user, build_entry_dict(
            category_dict["Public"], f"Shared portal {number}", f"https://shared-{number}.example",
        ))
    activity = list_team_activity(registered_user)
    assert len(activity) == 1
    assert activity[0]["text"] == "added 3 public data"
    assert activity[0]["actor_name"] == admin_user.full_name
    assert activity[0]["entry_id"] is None
    assert activity[0]["is_admin_only"] is False


def test_team_activity_does_not_publish_private_history(app, registered_user, other_user, category_dict):
    entry = create_access_entry(other_user, build_entry_dict(
        "Web", "Secret private title", "https://private-history.example",
    ))
    update_access_entry(other_user, entry, build_entry_dict(
        "Web", "Now public", entry.url, visibility="public",
    ))
    assert list_team_activity(registered_user) == []


def test_team_activity_hides_links_made_private(app, registered_user, admin_user, category_dict):
    entry = create_access_entry(admin_user, build_entry_dict(
        "Web", "Former public portal", "https://formerly-public.example", visibility="public",
    ))
    update_access_entry(admin_user, entry, build_entry_dict("Web", entry.title, entry.url))
    assert list_team_activity(registered_user) == []


def test_admin_activity_only_summarizes_private_links(app, admin_user, other_user, category_dict):
    create_access_entry(other_user, build_entry_dict(
        "Web", "Secret private title", "https://admin-summary.example",
        username="private.user", access_note="Login via SSO",
    ))
    activity = [item for item in list_team_activity(admin_user) if item["text"] == "added data"]
    assert len(activity) == 1
    assert activity[0]["is_admin_only"] is True
    assert activity[0]["title_text"] == ""
    assert activity[0]["entry_id"] is None


def test_login_noise_cannot_displace_public_activity(app, registered_user, other_user, admin_user, category_dict, monkeypatch):
    from app.services import dashboard_service
    from app.services.audit_service import log_audit
    from app.utils.constants import AUDIT_ACTION_LOGIN_FAILED

    monkeypatch.setattr(dashboard_service, "ACTIVITY_SCAN_LIMIT", 3)
    create_access_entry(admin_user, build_entry_dict(
        category_dict["Public"], "Shared update", "https://noise-test.example",
    ))
    for _ in range(6):
        log_audit(AUDIT_ACTION_LOGIN_FAILED, "users", user=other_user, is_commit=True)
    activity = list_team_activity(registered_user)
    assert len(activity) == 1
    assert activity[0]["title_text"] == "Shared update"


def test_user_entry_does_not_see_admin_activity(app, registered_user, other_user):
    from app.services.audit_service import log_audit
    from app.utils.constants import AUDIT_ACTION_PASSWORD_CHANGE

    log_audit(AUDIT_ACTION_PASSWORD_CHANGE, "users", user=other_user, is_commit=True)
    assert list_team_activity(registered_user) == []


def test_recent_activity_shows_names(logged_in_client, registered_user, category_dict):
    """Positive: aktivitas terakhir nunjukin judul data yg diubah, bukan nomor id; login = 'Your account'."""
    create_access_entry(registered_user, {
        **entry_place("Web"), "title": "Portal Payroll", "url": "https://payroll.spindo.com", "address": "", "port": "",
        "username": "", "access_note": "", "description": "", "visibility": VISIBILITY_PRIVATE,
    })
    html_text = logged_in_client.get("/dashboard/").get_data(as_text=True)
    assert '<span title="Portal Payroll">Portal Payroll</span>' in html_text
    assert "Your account" in html_text
