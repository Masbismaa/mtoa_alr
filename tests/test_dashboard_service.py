"""Test angka dashboard: ngikut hak akses user."""
from tests.conftest import create_entry_as_is, entry_place
from app.services.dashboard_service import build_dashboard_dict
from app.services.group_service import create_group, invite_member
from app.utils.constants import VISIBILITY_PRIVATE, VISIBILITY_PUBLIC


def create_entry(user, category, title, visibility):
    """Helper: bikin data link."""
    return create_entry_as_is(user, {
        **entry_place(category, visibility), "title": title, "url": f"https://{title.lower().replace(' ', '-')}.spindo.com",
        "address": "", "port": "", "username": "", "access_note": "", "description": "",
        "visibility": visibility,
    })


def test_dashboard_counts_follow_access(app, registered_user, other_user, category_dict):
    """Negative (security): link Private orang lain ga ikut kehitung."""
    create_entry(registered_user, "Web", "Punyaku Public", VISIBILITY_PUBLIC)
    create_entry(registered_user, "Web", "Punyaku Private", VISIBILITY_PRIVATE)
    create_entry(other_user, "Web", "Punya Orang Public", VISIBILITY_PUBLIC)
    create_entry(other_user, "Web", "Punya Orang Private", VISIBILITY_PRIVATE)
    dashboard_dict = build_dashboard_dict(registered_user)
    assert dashboard_dict["summary"] | {"total": 3, "public": 2, "private": 1} == dashboard_dict["summary"]
    assert dashboard_dict["own_count"] == 2
    assert dashboard_dict["unknown_count"] == 3
    assert dashboard_dict["down_count"] == 0
    assert dashboard_dict["favorite_count"] == 0
    # folder Public: public sendiri + public orang; private tanpa folder ga ada di daftar folder
    count_by_name = {row["category"].name: row["entry_count"] for row in dashboard_dict["forum_row_list"]}
    assert count_by_name == {"Public": 2}


def test_dashboard_category_and_activity(app, registered_user, category_dict):
    """Positive: jumlah per folder & aktivitas sendiri kehitung."""
    entry = create_entry(registered_user, "Web", "Portal HR", VISIBILITY_PUBLIC)
    dashboard_dict = build_dashboard_dict(registered_user)
    count_by_name_dict = {row["category"].name: row["entry_count"] for row in dashboard_dict["forum_row_list"]}
    assert count_by_name_dict == {"Public": 1}
    assert dashboard_dict["recent_activity_list"]
    assert dashboard_dict["recent_activity_list"][0].user_id == registered_user.id
    assert dashboard_dict["recent_activity_list"][0].entity_type == "access_entries"
    assert dashboard_dict["recent_activity_list"][0].entity_id == str(entry.id)


def test_dashboard_group_and_invitation(app, registered_user, other_user):
    """Positive: group sendiri & undangan yg nunggu kehitung."""
    create_group(registered_user, {"name": "Tim Network"})
    invite_member(other_user, create_group(other_user, {"name": "Tim Server"}), registered_user.email)
    dashboard_dict = build_dashboard_dict(registered_user)
    assert [group.name for group in dashboard_dict["group_list"]] == ["Tim Network"]
    assert dashboard_dict["invitation_count"] == 1


def test_dashboard_empty_data(app, registered_user):
    """Negative: belum ada data sama sekali ga bikin error."""
    dashboard_dict = build_dashboard_dict(registered_user)
    assert dashboard_dict["summary"] | {"total": 0, "public": 0, "private": 0} == dashboard_dict["summary"]
    assert dashboard_dict["own_count"] == 0
    assert dashboard_dict["favorite_count"] == 0
    assert dashboard_dict["down_count"] == 0
    assert dashboard_dict["unknown_count"] == 0
    assert dashboard_dict["own_down_entry_list"] == []
    assert dashboard_dict["team_activity_list"] == []
