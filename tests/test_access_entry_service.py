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
from tests.conftest import create_entry_as_is


def build_entry_dict(category, **override_dict):
    """Helper: data form contoh, bisa ditimpa per test."""
    entry_dict = {
        "category_id": category.id,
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
        category_dict["Web"], url="HTTPS://HR.Spindo.com/", access_note="Login via SSO #2",
    ))
    assert entry.url == "https://hr.spindo.com"
    assert entry.access_note == "Login via SSO #2"
    assert entry.user_id == registered_user.id
    assert count_entry_audit(AUDIT_ACTION_CREATE) == 1


def test_create_web_without_url_rejected(app, registered_user, category_dict):
    """Negative: kategori Web wajib URL."""
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict(category_dict["Web"], url=""))
    assert "url" in get_error_field_list(error_info)


def test_create_with_javascript_url_rejected(app, registered_user, category_dict):
    """Negative (security): URL javascript: ditolak."""
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict(category_dict["Web"], url="javascript:alert(1)"))
    assert "url" in get_error_field_list(error_info)


def test_create_network_requires_address(app, registered_user, category_dict):
    """Negative: kategori Network wajib Address."""
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict(category_dict["Network"], address=""))
    assert "address" in get_error_field_list(error_info)


def test_create_network_invalid_port_rejected(app, registered_user, category_dict):
    """Negative: port di luar 1-65535 ditolak."""
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict(category_dict["Network"], address="10.0.0.5", port="70000"))
    assert "port" in get_error_field_list(error_info)


def test_fields_outside_category_are_cleared(app, registered_user, category_dict):
    """Positive: field yg ga dipake kategori (address di Web) otomatis dikosongin."""
    entry = create_access_entry(registered_user, build_entry_dict(category_dict["Web"], address="10.0.0.1", port="22"))
    assert entry.address is None
    assert entry.port is None


# duplikat

def test_duplicate_url_of_own_entry_rejected(app, registered_user, category_dict):
    """Negative: URL sama (beda huruf besar & garis miring) dianggap duplikat."""
    create_access_entry(registered_user, build_entry_dict(category_dict["Web"]))
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict(category_dict["Web"], title="HR 2", url="https://HR.spindo.com/"))
    assert "url" in get_error_field_list(error_info)


def test_duplicate_of_public_entry_from_other_user_rejected(app, registered_user, other_user, category_dict):
    """Negative: URL yg udah ada di data public orang lain juga duplikat."""
    create_entry_as_is(other_user, build_entry_dict(category_dict["Web"], visibility=VISIBILITY_PUBLIC))
    with pytest.raises(ValidationError):
        create_access_entry(registered_user, build_entry_dict(category_dict["Web"]))


def test_private_entry_of_other_user_not_counted_as_duplicate(app, registered_user, other_user, category_dict):
    """Positive (security): private orang lain ga ikut dicek, biar keberadaannya ga bocor."""
    create_access_entry(other_user, build_entry_dict(category_dict["Web"], visibility=VISIBILITY_PRIVATE))
    entry = create_access_entry(registered_user, build_entry_dict(category_dict["Web"]))
    assert entry.id is not None


def test_same_url_in_other_sub_category_allowed(app, registered_user, category_dict):
    """Positive: URL sama boleh kalau beda kategori/sub."""
    from app.services.category_service import create_sub_category

    sub_category = create_sub_category(registered_user, category_dict["Web"], {"name": "Intranet"})
    create_access_entry(registered_user, build_entry_dict(category_dict["Web"]))
    entry = create_access_entry(registered_user, build_entry_dict(sub_category, title="HR Intranet"))
    assert entry.category_id == sub_category.id


def test_duplicate_address_and_port_rejected(app, registered_user, category_dict):
    """Negative: kombinasi Address + Port yg sama ditolak."""
    network_dict = build_entry_dict(category_dict["Network"], address="10.0.0.1", port="22")
    create_access_entry(registered_user, network_dict)
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, {**network_dict, "title": "Router lain"})
    assert "address" in get_error_field_list(error_info)



def test_duplicate_title_in_same_category_rejected(app, registered_user, category_dict):
    """Negative: judul sama (beda huruf besar/kecil) di kategori yg sama ditolak, walau URL-nya beda."""
    create_access_entry(registered_user, build_entry_dict(category_dict["Web"]))
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict(category_dict["Web"], title="portal hr", url="https://hr2.spindo.com"))
    assert "title" in get_error_field_list(error_info)


def test_same_title_in_other_category_or_sub_allowed(app, registered_user, category_dict):
    """Positive: judul sama boleh kalau beda kategori atau beda sub-kategori."""
    from app.services.category_service import create_sub_category

    sub_category = create_sub_category(registered_user, category_dict["Web"], {"name": "Intranet"})
    create_access_entry(registered_user, build_entry_dict(category_dict["Web"]))
    create_access_entry(registered_user, build_entry_dict(sub_category, url="https://hr2.spindo.com"))
    entry = create_access_entry(registered_user, build_entry_dict(category_dict["Network"], url="", address="10.0.0.9"))
    assert entry.title == "Portal HR"


def test_edit_title_to_existing_title_rejected(app, registered_user, category_dict):
    """Negative: edit judul jadi judul link lain di kategori yg sama ditolak; simpan judul sendiri tetep boleh."""
    create_access_entry(registered_user, build_entry_dict(category_dict["Web"]))
    entry = create_access_entry(registered_user, build_entry_dict(category_dict["Web"], title="Portal GA", url="https://ga.spindo.com"))
    update_access_entry(registered_user, entry, build_entry_dict(category_dict["Web"], title="PORTAL GA", url="https://ga.spindo.com"))
    with pytest.raises(ValidationError) as error_info:
        update_access_entry(registered_user, entry, build_entry_dict(category_dict["Web"], title="Portal HR", url="https://ga.spindo.com"))
    assert "title" in get_error_field_list(error_info)

# field tambahan (General)

def test_general_custom_fields_saved_sanitized_and_ordered(app, registered_user, category_dict):
    """Positive (revisi): field tambahan kesimpen urut & isinya udah dibersihin."""
    pair_list = [("Langkah VPN", "<b>Buka</b> FortiClient<script>alert(1)</script>"), ("Kontak", "<p>Ext 123</p>")]
    entry = create_access_entry(registered_user, build_entry_dict(category_dict["General"], title="Panduan VPN"), pair_list)
    label_list = [field.field_label for field in entry.custom_field_list]
    assert label_list == ["Langkah VPN", "Kontak"]
    assert "<b>Buka</b>" in entry.custom_field_list[0].field_content
    assert "script" not in entry.custom_field_list[0].field_content
    assert [field.sort_order for field in entry.custom_field_list] == [1, 2]


def test_general_custom_field_without_label_rejected(app, registered_user, category_dict):
    """Negative: judul field tambahan wajib diisi."""
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict(category_dict["General"]), [("", "<p>isi</p>")])
    assert "custom_field" in get_error_field_list(error_info)


def test_general_custom_field_over_limit_rejected(app, registered_user, category_dict):
    """Negative: lebih dari batas pengaman ditolak."""
    pair_list = [("Field", "<p>isi</p>")] * (CUSTOM_FIELD_MAX_COUNT + 1)
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, build_entry_dict(category_dict["General"]), pair_list)
    assert "custom_field" in get_error_field_list(error_info)


def test_custom_fields_ignored_for_web(app, registered_user, category_dict):
    """Positive: kategori selain General ga nyimpen field tambahan."""
    entry = create_access_entry(registered_user, build_entry_dict(category_dict["Web"]), [("Judul", "<p>isi</p>")])
    assert entry.custom_field_list == []


# update & delete

def test_update_by_owner_success(app, registered_user, category_dict):
    """Positive: pemilik bisa ubah, kecatat di audit."""
    entry = create_access_entry(registered_user, build_entry_dict(category_dict["Web"]))
    update_access_entry(registered_user, entry, build_entry_dict(category_dict["Web"], title="Portal HR Baru"))
    assert entry.title == "Portal HR Baru"
    assert count_entry_audit(AUDIT_ACTION_UPDATE) == 1


def test_update_by_other_user_denied(app, registered_user, other_user, category_dict):
    """Negative (security): data public orang lain ga bisa diubah user biasa."""
    entry = create_entry_as_is(other_user, build_entry_dict(category_dict["Web"], visibility=VISIBILITY_PUBLIC))
    with pytest.raises(PermissionDeniedError):
        update_access_entry(registered_user, entry, build_entry_dict(category_dict["Web"], title="Diubah"))


def test_admin_update_public_cannot_change_visibility(app, admin_user, other_user, category_dict):
    """Positive & negative: admin bisa edit data public, tapi ga bisa jadiin private."""
    entry = create_entry_as_is(other_user, build_entry_dict(category_dict["Web"], visibility=VISIBILITY_PUBLIC))
    update_access_entry(admin_user, entry, build_entry_dict(
        category_dict["Web"], title="Diubah Admin", visibility=VISIBILITY_PRIVATE,
    ))
    assert entry.title == "Diubah Admin"
    assert entry.visibility == VISIBILITY_PUBLIC


def test_delete_by_owner_removes_entry_and_fields(app, registered_user, category_dict):
    """Positive: data & field tambahannya kehapus, kecatat di audit."""
    entry = create_access_entry(
        registered_user, build_entry_dict(category_dict["General"]), [("A", "<p>1</p>"), ("B", "<p>2</p>")],
    )
    delete_access_entry(registered_user, entry)
    assert db.session.execute(db.select(db.func.count(AccessEntry.id))).scalar() == 0
    assert db.session.execute(db.select(db.func.count(AccessEntryField.id))).scalar() == 0
    assert count_entry_audit(AUDIT_ACTION_DELETE) == 1


# ambil data

def test_get_visible_entry_hides_private_of_other_user(app, registered_user, other_user, category_dict):
    """Negative (security): private orang lain ga bisa diambil lewat id."""
    private_entry = create_access_entry(other_user, build_entry_dict(category_dict["Web"], title="Portal a", url="https://a.spindo.com"))
    public_entry = create_entry_as_is(other_user, build_entry_dict(
        category_dict["Web"], url="https://b.spindo.com", visibility=VISIBILITY_PUBLIC,
    ))
    assert get_visible_entry(registered_user, private_entry.id) is None
    assert get_visible_entry(registered_user, public_entry.id) is not None


def test_count_visible_entry_summary(app, registered_user, other_user, category_dict):
    """Positive: ringkasan cuma ngitung data yg boleh dilihat."""
    web = category_dict["Web"]
    create_access_entry(registered_user, build_entry_dict(web, title="Portal 1", url="https://1.spindo.com"))
    create_entry_as_is(registered_user, build_entry_dict(web, title="Portal 2", url="https://2.spindo.com", visibility=VISIBILITY_PUBLIC))
    create_entry_as_is(other_user, build_entry_dict(web, title="Portal 3", url="https://3.spindo.com", visibility=VISIBILITY_PUBLIC))
    create_access_entry(other_user, build_entry_dict(web, title="Portal 4", url="https://4.spindo.com"))
    summary_dict = count_visible_entry_summary(registered_user)
    assert (summary_dict["total"], summary_dict["public"], summary_dict["private"], summary_dict["own"]) == (3, 2, 1, 2)
    assert sum(summary_dict["status"].values()) == 3


# Public cuma admin

def test_user_create_public_becomes_private(app, registered_user, category_dict):
    """Negative: user biasa minta Public (form diakalin / request langsung) -> kesimpen Private."""
    entry = create_access_entry(registered_user, build_entry_dict(category_dict["Web"], visibility=VISIBILITY_PUBLIC))
    assert entry.visibility == VISIBILITY_PRIVATE


def test_admin_create_public_stays_public(app, admin_user, category_dict):
    """Positive: admin boleh bikin link Public."""
    entry = create_access_entry(admin_user, build_entry_dict(category_dict["Web"], visibility=VISIBILITY_PUBLIC))
    assert entry.visibility == VISIBILITY_PUBLIC


def test_user_cannot_change_own_private_to_public(app, registered_user, category_dict):
    """Negative: edit link Private sendiri jadi Public ditolak diem-diem (tetep Private)."""
    entry = create_access_entry(registered_user, build_entry_dict(category_dict["Web"]))
    update_access_entry(registered_user, entry, build_entry_dict(category_dict["Web"], title="Diubah", visibility=VISIBILITY_PUBLIC))
    assert entry.title == "Diubah" and entry.visibility == VISIBILITY_PRIVATE


def test_user_old_public_link_kept_or_made_private(app, registered_user, category_dict):
    """Positive: link Public lama punya user biasa tetep Public pas diedit, dan pemiliknya boleh jadiin Private."""
    entry = create_entry_as_is(registered_user, build_entry_dict(category_dict["Web"], visibility=VISIBILITY_PUBLIC))
    update_access_entry(registered_user, entry, build_entry_dict(category_dict["Web"], title="Tetap", visibility=VISIBILITY_PUBLIC))
    assert entry.visibility == VISIBILITY_PUBLIC
    update_access_entry(registered_user, entry, build_entry_dict(category_dict["Web"], title="Tetap", visibility=VISIBILITY_PRIVATE))
    assert entry.visibility == VISIBILITY_PRIVATE
