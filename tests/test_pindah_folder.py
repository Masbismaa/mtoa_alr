"""Test pindah folder (Change folder) dari tabel Search Data / isi folder."""
from app.extensions import db
from app.models import AuditLog
from app.services.access_entry_service import create_access_entry
from app.services.group_service import create_group
from app.utils.constants import AUDIT_ACTION_UPDATE, BULK_MOVE_MAX_COUNT, VISIBILITY_PRIVATE, VISIBILITY_PUBLIC
from tests.conftest import get_public_folder
from tests.test_entry_table_api import make_sub_category
from tests.test_hapus_banyak import make_entry

API_URL = "/entries/move-folder"


def folder_of(entry):
    db.session.refresh(entry)
    return entry.category_id


def move(client, id_list, category_id):
    return client.post(API_URL, json={"entry_id_list": id_list, "category_id": category_id})


def test_user_moves_own_data_to_own_folder_and_each_is_audited(logged_in_client, registered_user, category_dict):
    """Positive: data sendiri pindah ke folder sendiri, tiap data kecatat di audit."""
    folder = make_sub_category(registered_user, None, "Server")
    first = make_entry(registered_user, "Web", "Satu")
    second = make_entry(registered_user, "Web", "Dua")

    response = move(logged_in_client, [first.id, second.id], folder.id)
    assert response.status_code == 200
    body = response.get_json()
    assert body["data"] == {"moved_count": 2, "skipped_list": []}
    assert body["message"] == "2 data moved to Server"
    assert folder_of(first) == folder_of(second) == folder.id
    audit_list = db.session.execute(
        db.select(AuditLog).filter_by(action=AUDIT_ACTION_UPDATE, entity_type="access_entries")
    ).scalars().all()
    assert sorted(log.entity_id for log in audit_list) == sorted([str(first.id), str(second.id)])


def test_move_out_of_folder(logged_in_client, registered_user, category_dict):
    """Positive: pilihan "No folder" ngeluarin data dari foldernya."""
    folder = make_sub_category(registered_user, None, "Server")
    entry = make_entry(registered_user, folder, "Satu")
    assert move(logged_in_client, [entry.id], "").get_json()["data"]["moved_count"] == 1
    assert folder_of(entry) is None


def test_skipped_data_comes_with_reason(logged_in_client, registered_user, other_user, category_dict):
    """Negative: udah di folder itu / judul dobel / data group -> dilewati + alasannya, sisanya tetep pindah."""
    folder = make_sub_category(registered_user, None, "Server")
    make_entry(registered_user, folder, "Kembar")
    already = make_entry(registered_user, folder, "Sudah Di Sini")
    twin = make_entry(registered_user, "Web", "kembar")
    ok = make_entry(registered_user, "Web", "Aman")
    group = create_group(registered_user, {"name": "Tim"})
    group_entry = create_access_entry(registered_user, {**make_entry_dict("Data Group")}, home_group=group)

    body = move(logged_in_client, [already.id, twin.id, ok.id, group_entry.id], folder.id).get_json()["data"]
    assert body["moved_count"] == 1
    assert {item["title"]: item["reason"] for item in body["skipped_list"]} == {
        "Sudah Di Sini": "Already in this folder",
        "kembar": "Title already used by other data in this folder",
        "Data Group": "Group data stays in its group",
    }
    assert folder_of(ok) == folder.id
    assert folder_of(twin) is None


def test_two_selected_data_with_same_title_cannot_both_enter(logged_in_client, registered_user, category_dict):
    """Negative: 2 data judul sama dipindah barengan ke 1 folder -> yg kedua ditolak."""
    folder = make_sub_category(registered_user, None, "Server")
    other_folder = make_sub_category(registered_user, None, "Lain")
    first = make_entry(registered_user, "Web", "Sama")
    second = make_entry(registered_user, other_folder, "Sama")
    body = move(logged_in_client, [first.id, second.id], folder.id).get_json()["data"]
    assert body["moved_count"] == 1
    assert len(body["skipped_list"]) == 1


def test_cannot_move_other_users_data_or_into_their_folder(logged_in_client, registered_user, other_user, category_dict):
    """Negative (security): data private orang lain ga kesentuh, folder orang lain ditolak."""
    my_folder = make_sub_category(registered_user, None, "Punyaku")
    their_folder = make_sub_category(other_user, None, "Punya Orang")
    their_entry = make_entry(other_user, "Web", "Rahasia")
    mine = make_entry(registered_user, "Web", "Milikku")

    assert move(logged_in_client, [their_entry.id], my_folder.id).get_json()["data"]["moved_count"] == 0
    assert folder_of(their_entry) is None
    response = move(logged_in_client, [mine.id], their_folder.id)
    assert response.status_code == 400
    assert response.get_json()["message"] == "Invalid folder"
    assert folder_of(mine) is None


def test_regular_user_cannot_move_into_public(logged_in_client, registered_user, category_dict):
    """Negative (security): user biasa ga boleh naruh data di folder Public."""
    entry = make_entry(registered_user, "Web", "Milikku")
    response = move(logged_in_client, [entry.id], get_public_folder().id)
    assert response.status_code == 400
    db.session.refresh(entry)
    assert entry.visibility == VISIBILITY_PRIVATE


def test_admin_moves_own_data_into_public_and_visibility_follows(admin_client, admin_user, category_dict):
    """Positive: admin mindahin data sendiri ke Public -> jadi Public."""
    entry = make_entry(admin_user, "Web", "Buat Semua")
    assert move(admin_client, [entry.id], get_public_folder().id).get_json()["data"]["moved_count"] == 1
    db.session.refresh(entry)
    assert entry.visibility == VISIBILITY_PUBLIC


def test_admin_cannot_take_others_public_data_out_of_public(admin_client, registered_user, category_dict):
    """Negative: data Public punya orang lain ga bisa dikeluarin dari Public sama admin (cuma pemiliknya)."""
    entry = make_entry(registered_user, "Web", "Public Orang", visibility=VISIBILITY_PUBLIC)
    body = move(admin_client, [entry.id], "").get_json()["data"]
    assert body["moved_count"] == 0
    assert body["skipped_list"][0]["reason"] == "Only the owner can move this data in or out of the Public folder"


def test_move_rejects_bad_input(logged_in_client, registered_user, category_dict):
    """Negative: id kosong / kebanyakan / bukan angka, folder ngaco -> 400."""
    for body in ({"entry_id_list": []}, {"entry_id_list": list(range(1, BULK_MOVE_MAX_COUNT + 2))},
                 {"entry_id_list": ["abc"]}, ["1"]):
        assert logged_in_client.post(API_URL, json=body).status_code == 400
    entry = make_entry(registered_user, "Web", "Satu")
    assert move(logged_in_client, [entry.id], "abc").status_code == 400
    assert move(logged_in_client, [entry.id], 999999).status_code == 400


def test_move_requires_login(client):
    """Negative: belum login -> 401 JSON."""
    assert move(client, [1], "").status_code == 401


def test_table_payload_has_move_data(logged_in_client, registered_user, category_dict, read_entry_table):
    """Positive: tabel dapet URL pindah, pilihan folder user (tanpa Public), & tanda baris yg bisa dipindah."""
    folder = make_sub_category(registered_user, None, "Server")
    make_entry(registered_user, "Web", "Milikku")
    payload = read_entry_table(logged_in_client, "/entries/?run=1")
    assert payload["move_folder_url"] == API_URL
    assert payload["folder_option_list"] == [{"id": "", "label": "No folder"}, {"id": folder.id, "label": "Server"}]
    assert [row["can_move"] for row in payload["rows"]] == [True]


def make_entry_dict(title):
    from tests.test_entry_routes import build_service_dict

    return build_service_dict("Web", title=title, url=f"https://{title.lower().replace(' ', '-')}.spindo.com")
