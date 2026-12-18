"""Test menu sidebar per bagian."""
from tests.conftest import create_entry_as_is, entry_place
from app.utils.constants import VISIBILITY_PRIVATE
from app.utils.navigation import build_sidebar_section_list


def get_title_list(section_list):
    """Helper: judul bagian menu."""
    return [section["title"] for section in section_list]


def test_admin_section_locked_for_user(app, registered_user, admin_user):
    """Positive & negative (RBAC): Manage Users & semua menu Administration dikunci buat user biasa."""
    with app.test_request_context("/"):
        user_section_list = build_sidebar_section_list(registered_user, "main.home")
        admin_section_list = build_sidebar_section_list(admin_user, "main.home")
    assert "Manage" in get_title_list(user_section_list)
    user_manage_item_list = next(section["item_list"] for section in user_section_list if section["title"] == "Manage")
    admin_manage_item_list = next(section["item_list"] for section in admin_section_list if section["title"] == "Manage")
    assert [item["label"] for item in user_manage_item_list] == ["Manage Users", "Manage Groups", "Manage Folders"]
    assert [item["label"] for item in user_manage_item_list if item.get("is_locked")] == ["Manage Users"]
    assert not any(item.get("is_locked") for item in admin_manage_item_list)
    assert get_title_list(user_section_list) == ["Overview", "Folders", "Data", "Manage", "Administration"]
    user_admin_item_list = user_section_list[-1]["item_list"]
    assert [item["label"] for item in user_admin_item_list] == ["Data Monitoring", "URL Monitoring", "Audit Logs", "Backup & Restore", "Change Path Backup"]
    assert all(item.get("is_locked") for item in user_admin_item_list)


def test_dropdown_open_when_child_active(app, registered_user):
    """Positive: filter Favorit aktif -> bagian Data kebuka & cuma Favorites yg aktif (Search Data ga ikut), Dashboard ga aktif."""
    with app.test_request_context("/entries/?favorite=1"):
        section_list = build_sidebar_section_list(registered_user, "entries.index")
    dashboard_item = section_list[0]["item_list"][0]
    assert dashboard_item["is_active"] is False
    assert [item["label"] for item in section_list[1]["item_list"]] == ["Public", "My Folders"]
    assert [item["label"] for item in section_list[2]["item_list"] if item.get("is_active")] == ["Favorites"]
    assert [item["label"] for item in section_list[2]["item_list"]] == ["Search Data", "Favorites", "Import Data"]
    assert section_list[2]["is_open"] is True and section_list[1]["is_open"] is False
    assert section_list[0]["is_open"] is False


def test_active_management_section_opens_only_for_authorized_user(app, registered_user, admin_user):
    with app.test_request_context("/users/"):
        admin_sections = build_sidebar_section_list(admin_user, "users.index")
        user_sections = build_sidebar_section_list(registered_user, "users.index")
    assert next(section for section in admin_sections if section["title"] == "Manage")["is_open"] is True
    assert next(section for section in user_sections if section["title"] == "Manage")["is_open"] is False


def test_data_monitoring_opens_all_data(app, admin_user):
    """Positive: Data Monitoring buka Search Data (semua data), cuma menu ini yg nyala, Search Data ga ikut."""
    with app.test_request_context("/entries/?monitor=1"):
        section_list = build_sidebar_section_list(admin_user, "entries.index")
    admin_item_list = section_list[-1]["item_list"]
    monitor_item = next(item for item in admin_item_list if item["label"] == "Data Monitoring")
    assert monitor_item["url"] == "/entries/?monitor=1" and monitor_item["is_active"] is True
    assert [item["label"] for item in section_list[2]["item_list"] if item.get("is_active")] == []


def test_data_monitoring_page_shows_private_data_of_others(admin_client, other_user, category_dict, read_entry_table):
    """Positive: admin buka Data Monitoring -> data Private punya user lain ikut tampil."""
    create_entry_as_is(other_user, {
        **entry_place("Web", VISIBILITY_PRIVATE), "title": "Rahasia Orang", "url": "https://rahasia.spindo.com",
        "address": "", "port": "", "username": "", "access_note": "", "description": "", "visibility": VISIBILITY_PRIVATE,
    })
    assert "Rahasia Orang" in [row["title"] for row in read_entry_table(admin_client, "/entries/?monitor=1")["rows"]]
