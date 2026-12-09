"""Test logika CRUD Access Entry"""
import pytest

from app.extensions import db
from app.models import AccessEntry, AccessEntryField, AuditLog
from app.services.access_entry_service import (
    count_visible_entry_summary,
    create_access_entry,
    delete_access_entry,
    get_visible_entry,
    update_access_entry,
)
from app.utils.constants import (
    AUDIT_ACTION_CREATE,
    AUDIT_ACTION_DELETE,
    AUDIT_ACTION_UPDATE,
    CUSTOM_FIELD_MAX_COUNT,
    VISIBILITY_PRIVATE,
    VISIBILITY_PUBLIC,
)
from app.utils.exceptions import PermissionDeniedError, ValidationError
from tests.conftest import create_entry_as_is, entry_place


def build_entry_dict(category, **override_dict):
    """Helper: data form contoh, bisa ditimpa per test."""
    entry_dict = {
        **entry_place(category),
        "title": "Portal HR",
        "url": "https://hr.spindo.com",
        "address": "",
        "port": "",
        "username": "",
        "access_note": "",
        "description": "",
        "visibility": VISIBILITY_PRIVATE,
    }
    entry_dict.update(override_dict)
    return entry_dict


def count_entry_audit(action):
    """Helper: hitung audit log data link dengan aksi tertentu."""
    return db.session.execute(
        db.select(db.func.count(AuditLog.id)).filter_by(action=action, entity_type="access_entries")
    ).scalar()


def get_error_field_list(error_info):
    """Helper: daftar nama field yg error."""
    return [error_dict["field"] for error_dict in error_info.value.error_list]


# create & validasi

def test_create_web_entry_success(app, registered_user, category_dict):
    """Positive: URL dirapihin, access note kesimpen apa adanya, kecatat di audit."""
    entry = create_access_entry(registered_user, build_entry_dict(
        "Web", url="HTTPS://HR.Spindo.com/", access_note="Login via SSO #2",
    ))
    assert entry.url == "https://hr.spindo.com"
    assert entry.access_note == "Login via SSO #2"
    assert entry.user_id == registered_user.id
    assert count_entry_audit(AUDIT_ACTION_CREATE) == 1


def test_create_web_without_url_rejected(app, registered_user, category_dict):
    """Negative: kategori Web wajib URL."""
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict("Web", url=""))
    assert "url" in get_error_field_list(error_info)


def test_create_with_javascript_url_rejected(app, registered_user, category_dict):
    """Negative (security): URL javascript: ditolak."""
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict("Web", url="javascript:alert(1)"))
    assert "url" in get_error_field_list(error_info)


def test_create_network_requires_address(app, registered_user, category_dict):
    """Negative: kategori Network wajib Address."""
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict("Network", address=""))
    assert "address" in get_error_field_list(error_info)


def test_create_network_invalid_port_rejected(app, registered_user, category_dict):
    """Negative: port di luar 1-65535 ditolak."""
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict("Network", address="10.0.0.5", port="70000"))
    assert "port" in get_error_field_list(error_info)


def test_fields_outside_category_are_cleared(app, registered_user, category_dict):
    """Positive: field yg ga dipake kategori (address di Web) otomatis dikosongin."""
    entry = create_access_entry(registered_user, build_entry_dict("Web", address="10.0.0.1", port="22"))
    assert entry.address is None
    assert entry.port is None


# duplikat

def test_same_url_and_address_with_other_title_allowed(app, registered_user, category_dict):
    """Positive: URL / Address+Port sama di folder yg sama boleh, asal Title-nya beda."""
    create_access_entry(registered_user, build_entry_dict("Web"))
    entry = create_access_entry(registered_user, build_entry_dict("Web", title="HR 2", url="https://HR.spindo.com/"))
    assert entry.url == "https://hr.spindo.com"
    network_dict = build_entry_dict("Network", title="Router", url="", address="10.0.0.1", port="22")
    create_access_entry(registered_user, network_dict)
    assert create_access_entry(registered_user, {**network_dict, "title": "Router lain"}).id is not None


def test_duplicate_title_of_public_entry_from_other_user_rejected(app, admin_user, other_user, category_dict):
    """Negative: Title yg udah dipake link orang lain di folder Public juga duplikat."""
    create_entry_as_is(other_user, build_entry_dict("Web", visibility=VISIBILITY_PUBLIC))
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(admin_user, build_entry_dict(category_dict["Public"], url="https://lain.spindo.com"))
    assert "title" in get_error_field_list(error_info)


def test_private_entry_of_other_user_not_counted_as_duplicate(app, registered_user, other_user, category_dict):
    """Positive (security): private orang lain ga ikut dicek, biar keberadaannya ga bocor."""
    create_access_entry(other_user, build_entry_dict("Web", visibility=VISIBILITY_PRIVATE))
    entry = create_access_entry(registered_user, build_entry_dict("Web"))
    assert entry.id is not None


def test_admin_private_title_same_as_other_user_private_allowed(app, admin_user, other_user, category_dict):
    """Positive: admin keliatan semua data, tapi judul private user lain ga bikin admin ditolak."""
    create_access_entry(other_user, build_entry_dict("Web", visibility=VISIBILITY_PRIVATE))
    entry = create_access_entry(admin_user, build_entry_dict("Web", visibility=VISIBILITY_PRIVATE))
    assert entry.id is not None


def test_duplicate_title_in_same_category_rejected(app, registered_user, category_dict):
    """Negative: judul sama (beda huruf besar/kecil) di folder yg sama (termasuk tanpa folder) ditolak, walau URL & type beda."""
    create_access_entry(registered_user, build_entry_dict("Web"))
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict("Network", title="portal hr", url="", address="10.0.0.9"))
    assert "title" in get_error_field_list(error_info)


def test_same_title_in_other_category_or_sub_allowed(app, registered_user, category_dict):
    """Positive: judul sama boleh kalau beda folder (folder, sub-folder, tanpa folder)."""
    from app.services.category_service import create_category, create_sub_category

    folder = create_category(registered_user, {"name": "Intranet"})
    sub_folder = create_sub_category(registered_user, folder, {"name": "HR"})
    create_access_entry(registered_user, build_entry_dict("Web"))
    create_access_entry(registered_user, build_entry_dict(folder, url="https://hr2.spindo.com"))
    entry = create_access_entry(registered_user, build_entry_dict(sub_folder, url="https://hr3.spindo.com"))
    assert entry.title == "Portal HR"


def test_edit_title_to_existing_title_rejected(app, registered_user, category_dict):
    """Negative: edit judul jadi judul link lain di kategori yg sama ditolak; simpan judul sendiri tetep boleh."""
    create_access_entry(registered_user, build_entry_dict("Web"))
    entry = create_access_entry(registered_user, build_entry_dict("Web", title="Portal GA", url="https://ga.spindo.com"))
    update_access_entry(registered_user, entry, build_entry_dict("Web", title="PORTAL GA", url="https://ga.spindo.com"))
    with pytest.raises(ValidationError) as error_info:
        update_access_entry(registered_user, entry, build_entry_dict("Web", title="Portal HR", url="https://ga.spindo.com"))
    assert "title" in get_error_field_list(error_info)

# field tambahan (General)

def test_general_custom_fields_saved_sanitized_and_ordered(app, registered_user, category_dict):
    """Positive (revisi): field tambahan kesimpen urut & isinya udah dibersihin."""
    pair_list = [("Langkah VPN", "<b>Buka</b> FortiClient<script>alert(1)</script>"), ("Kontak", "<p>Ext 123</p>")]
    entry = create_access_entry(registered_user, build_entry_dict("General", title="Panduan VPN"), pair_list)
    label_list = [field.field_label for field in entry.custom_field_list]
    assert label_list == ["Langkah VPN", "Kontak"]
    assert "<b>Buka</b>" in entry.custom_field_list[0].field_content
    assert "script" not in entry.custom_field_list[0].field_content
    assert [field.sort_order for field in entry.custom_field_list] == [1, 2]


def test_general_custom_field_without_label_rejected(app, registered_user, category_dict):
    """Negative: judul field tambahan wajib diisi."""
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict("General"), [("", "<p>isi</p>")])
    assert "custom_field" in get_error_field_list(error_info)


def test_general_custom_field_over_limit_rejected(app, registered_user, category_dict):
    """Negative: lebih dari batas pengaman ditolak."""
    pair_list = [("Field", "<p>isi</p>")] * (CUSTOM_FIELD_MAX_COUNT + 1)
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict("General"), pair_list)
    assert "custom_field" in get_error_field_list(error_info)


def test_custom_fields_ignored_for_web(app, registered_user, category_dict):
    """Positive: kategori selain General ga nyimpen field tambahan."""
    entry = create_access_entry(registered_user, build_entry_dict("Web"), [("Judul", "<p>isi</p>")])
    assert entry.custom_field_list == []


# update & delete

def test_update_by_owner_success(app, registered_user, category_dict):
    """Positive: pemilik bisa ubah, kecatat di audit."""
    entry = create_access_entry(registered_user, build_entry_dict("Web"))
    update_access_entry(registered_user, entry, build_entry_dict("Web", title="Portal HR Baru"))
    assert entry.title == "Portal HR Baru"
    assert count_entry_audit(AUDIT_ACTION_UPDATE) == 1


def test_update_by_other_user_denied(app, registered_user, other_user, category_dict):
    """Negative (security): data public orang lain ga bisa diubah user biasa."""
    entry = create_entry_as_is(other_user, build_entry_dict("Web", visibility=VISIBILITY_PUBLIC))
    with pytest.raises(PermissionDeniedError):
        update_access_entry(registered_user, entry, build_entry_dict("Web", title="Diubah"))


def test_admin_update_public_cannot_move_out_of_public_folder(app, admin_user, other_user, category_dict):
    """Positive & negative: admin bisa edit link di folder Public orang lain, tapi ga bisa ngeluarin dari folder Public."""
    entry = create_entry_as_is(other_user, build_entry_dict("Web", visibility=VISIBILITY_PUBLIC))
    update_access_entry(admin_user, entry, build_entry_dict(category_dict["Public"], title="Diubah Admin"))
    assert entry.title == "Diubah Admin"
    with pytest.raises(ValidationError) as error_info:
        update_access_entry(admin_user, entry, build_entry_dict("Web", title="Keluar"))
    assert "category_id" in get_error_field_list(error_info)
    db.session.rollback()
    assert entry.visibility == VISIBILITY_PUBLIC and entry.category_id == category_dict["Public"].id


def test_delete_by_owner_removes_entry_and_fields(app, registered_user, category_dict):
    """Positive: data & field tambahannya kehapus, kecatat di audit."""
    entry = create_access_entry(
        registered_user, build_entry_dict("General"), [("A", "<p>1</p>"), ("B", "<p>2</p>")],
    )
    delete_access_entry(registered_user, entry)
    assert db.session.execute(db.select(db.func.count(AccessEntry.id))).scalar() == 0
    assert db.session.execute(db.select(db.func.count(AccessEntryField.id))).scalar() == 0
    assert count_entry_audit(AUDIT_ACTION_DELETE) == 1


# ambil data

def test_get_visible_entry_hides_private_of_other_user(app, registered_user, other_user, category_dict):
    """Negative (security): private orang lain ga bisa diambil lewat id."""
    private_entry = create_access_entry(other_user, build_entry_dict("Web", title="Portal a", url="https://a.spindo.com"))
    public_entry = create_entry_as_is(other_user, build_entry_dict(
        "Web", url="https://b.spindo.com", visibility=VISIBILITY_PUBLIC,
    ))
    assert get_visible_entry(registered_user, private_entry.id) is None
    assert get_visible_entry(registered_user, public_entry.id) is not None


def test_count_visible_entry_summary(app, registered_user, other_user, category_dict):
    """Positive: ringkasan cuma ngitung data yg boleh dilihat."""
    web = "Web"
    create_access_entry(registered_user, build_entry_dict(web, title="Portal 1", url="https://1.spindo.com"))
    create_entry_as_is(registered_user, build_entry_dict(web, title="Portal 2", url="https://2.spindo.com", visibility=VISIBILITY_PUBLIC))
    create_entry_as_is(other_user, build_entry_dict(web, title="Portal 3", url="https://3.spindo.com", visibility=VISIBILITY_PUBLIC))
    create_access_entry(other_user, build_entry_dict(web, title="Portal 4", url="https://4.spindo.com"))
    summary_dict = count_visible_entry_summary(registered_user)
    assert (summary_dict["total"], summary_dict["public"], summary_dict["private"], summary_dict["own"]) == (3, 2, 1, 2)
    assert sum(summary_dict["status"].values()) == 3


# folder Public: isinya keliatan semua akun, cuma admin yg boleh naruh link

def test_user_cannot_put_link_in_public_folder(app, registered_user, category_dict):
    """Negative: user biasa milih folder Public (form diakalin / request langsung) -> ditolak."""
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict(category_dict["Public"]))
    assert "category_id" in get_error_field_list(error_info)


def test_visibility_follows_folder_not_form(app, admin_user, category_dict):
    """Positive: link di folder Public otomatis Public, tanpa folder Private; kiriman visibility dari form dicuekin."""
    public_entry = create_access_entry(admin_user, build_entry_dict(category_dict["Public"], visibility=VISIBILITY_PRIVATE))
    private_entry = create_access_entry(admin_user, build_entry_dict("Web", title="Lain", visibility=VISIBILITY_PUBLIC))
    assert public_entry.visibility == VISIBILITY_PUBLIC
    assert private_entry.visibility == VISIBILITY_PRIVATE and private_entry.category_id is None


def test_user_cannot_move_own_link_into_public_folder(app, registered_user, category_dict):
    """Negative: edit link sendiri ke folder Public ditolak, link tetep Private."""
    entry = create_access_entry(registered_user, build_entry_dict("Web"))
    with pytest.raises(ValidationError):
        update_access_entry(registered_user, entry, build_entry_dict(category_dict["Public"], title="Diubah"))
    db.session.rollback()
    assert entry.visibility == VISIBILITY_PRIVATE


def test_user_old_public_link_kept_or_made_private(app, registered_user, category_dict):
    """Positive: link Public lama punya user biasa tetep di folder Public pas diedit, dan pemiliknya boleh ngeluarin (jadi Private)."""
    entry = create_entry_as_is(registered_user, build_entry_dict("Web", visibility=VISIBILITY_PUBLIC))
    update_access_entry(registered_user, entry, build_entry_dict(category_dict["Public"], title="Tetap"))
    assert entry.visibility == VISIBILITY_PUBLIC
    update_access_entry(registered_user, entry, build_entry_dict("Web", title="Tetap"))
    assert entry.visibility == VISIBILITY_PRIVATE
