"""Test folder bertingkat: folder pribadi per akun, folder Public bersama, batas tingkat, filter, tampilan forum."""
import pytest
from app.services.access_entry_service import create_access_entry, search_visible_entries
from app.services.category_service import (
    build_category_label,
    build_forum_row_list,
    create_category,
    create_sub_category,
    delete_category,
    is_default_category,
    list_usable_category,
    toggle_category_active,
    update_category,
)
from app.services.seed_service import seed_default_categories
from app.utils.constants import VISIBILITY_PRIVATE, VISIBILITY_PUBLIC
from app.utils.exceptions import PermissionDeniedError, ValidationError
from tests.conftest import entry_place

def create_entry(user, category, title):
    """Helper: data link (type Web) di folder ini, URL dibikin dari judul biar ga dobel."""
    return create_access_entry(user, {
        **entry_place(category), "title": title, "url": f"https://{title.lower().replace(' ', '-')}.spindo.com",
        "address": "", "port": "", "username": "", "access_note": "", "description": "",
    })

def build_root(user, name="Kantor"):
    """Helper: folder utama pribadi."""
    return create_category(user, {"name": name, "description": ""})

def build_sub(user, parent, name):
    """Helper: bikin sub-folder."""
    return create_sub_category(user, parent, {"name": name, "description": ""})

def test_user_can_create_sub_category(app, registered_user, category_dict):
    """Positive: user biasa boleh bikin sub-folder di folder sendiri, labelnya lengkap sama induknya."""
    office = build_root(registered_user)
    sap = build_sub(registered_user, office, "SAP")
    assert sap.parent_id == office.id
    assert sap.user_id == registered_user.id
    assert build_category_label(sap) == "Kantor › SAP"
    assert sap in list_usable_category(registered_user)

def test_same_name_allowed_under_different_parent(app, registered_user, category_dict):
    """Positive: Kantor › SAP & Rumah › SAP boleh barengan."""
    build_sub(registered_user, build_root(registered_user, "Kantor"), "SAP")
    assert build_sub(registered_user, build_root(registered_user, "Rumah"), "SAP").name == "SAP"

def test_duplicate_name_same_parent_rejected(app, registered_user, category_dict):
    """Negative: nama sama di induk yg sama ditolak (huruf besar/kecil dianggap sama)."""
    office = build_root(registered_user)
    build_sub(registered_user, office, "SAP")
    with pytest.raises(ValidationError):
        build_sub(registered_user, office, "sap")

def test_max_three_levels(app, registered_user, category_dict):
    """Negative: folder utama + 2 sub oke (kayak file explorer 3 tingkat), tingkat ke-4 ditolak."""
    level_2 = build_sub(registered_user, build_root(registered_user), "SAP")
    level_3 = build_sub(registered_user, level_2, "Modul FI")
    assert build_category_label(level_3) == "Kantor › SAP › Modul FI"
    with pytest.raises(ValidationError):
        build_sub(registered_user, level_3, "Kedalaman")

def test_sub_under_inactive_parent_rejected(app, admin_user, category_dict):
    """Negative: ga bisa nambah sub di folder nonaktif, dan sub-nya ikut ilang dari pilihan."""
    sap = build_sub(admin_user, category_dict["Public"], "SAP")
    modul = build_sub(admin_user, sap, "Modul FI")
    toggle_category_active(admin_user, sap)
    assert modul not in list_usable_category(admin_user)
    with pytest.raises(ValidationError):
        build_sub(admin_user, sap, "Modul MM")

def test_field_rule_follows_type_not_folder(app, registered_user, category_dict):
    """Negative: link type Web wajib URL di folder mana pun."""
    sap = build_sub(registered_user, build_root(registered_user), "SAP")
    with pytest.raises(ValidationError) as error_info:
        create_access_entry(registered_user, {
            "entry_type": "Web", "category_id": sap.id, "title": "SAP GUI", "url": "", "address": "", "port": "",
            "username": "", "access_note": "", "description": "",
        })
    assert "url" in [error_dict["field"] for error_dict in error_info.value.error_list]

def test_filter_includes_sub_category(app, registered_user, category_dict):
    """Positive: filter folder ikut nampilin link di sub-foldernya, kecuali diminta langsung aja."""
    office = build_root(registered_user)
    sap = build_sub(registered_user, office, "SAP")
    create_entry(registered_user, office, "Portal HR")
    create_entry(registered_user, sap, "SAP Fiori")
    all_title_list = [entry.title for entry in search_visible_entries(registered_user, category_id=office.id).items]
    direct_title_list = [entry.title for entry in search_visible_entries(registered_user, category_id=office.id, is_include_sub=False).items]
    assert sorted(all_title_list) == ["Portal HR", "SAP Fiori"]
    assert direct_title_list == ["Portal HR"]

def test_forum_count_hides_private_of_other_user(app, registered_user, other_user, category_dict):
    """Negative (security): forum cuma nampilin folder Public + folder sendiri, link Private orang lain ga kehitung."""
    office = build_root(registered_user)
    sap = build_sub(registered_user, office, "SAP")
    other_office = build_root(other_user, "Kantor Orang")
    create_entry(registered_user, sap, "SAP Fiori")
    create_entry(other_user, other_office, "Rahasia Orang")
    row_dict = {row["category"].name: row for row in build_forum_row_list(registered_user)}
    assert set(row_dict) == {"Public", "Kantor"}
    assert row_dict["Kantor"]["entry_count"] == 1
    assert row_dict["Kantor"]["latest_entry"].title == "SAP Fiori"
    assert [sub.name for sub in row_dict["Kantor"]["sub_category_list"]] == ["SAP"]

def test_only_creator_can_edit_sub(app, registered_user, other_user, admin_user, category_dict):
    """Negative (RBAC): folder pribadi cuma bisa diubah pembuatnya, admin pun ga bisa."""
    sap = build_sub(registered_user, build_root(registered_user), "SAP")
    for actor in (other_user, admin_user):
        with pytest.raises(PermissionDeniedError):
            update_category(actor, sap, {"name": "SAP Baru", "description": ""})
    update_category(registered_user, sap, {"name": "SAP ERP", "description": ""})
    assert sap.name == "SAP ERP"

def test_sub_category_is_private_per_account(app, admin_user, other_user, category_dict):
    """Positive + negative (security): folder pribadi per akun, sub-folder Public keliatan semua tapi cuma admin yg ngisi."""
    office = build_root(admin_user)
    sap = build_sub(admin_user, office, "SAP")
    create_entry(admin_user, sap, "SAP Fiori")
    assert sap not in list_usable_category(other_user)
    with pytest.raises(PermissionDeniedError):
        build_sub(other_user, sap, "Modul FI")
    with pytest.raises(ValidationError) as error_info:
        create_entry(other_user, sap, "Numpang")
    assert error_info.value.error_list[0]["field"] == "category_id"
    assert build_category_label(sap, other_user) == "-"
    assert build_category_label(sap, admin_user) == "Kantor › SAP"
    public_sap = build_sub(admin_user, category_dict["Public"], "SAP Bersama")
    assert build_category_label(public_sap, other_user) == "Public › SAP Bersama"
    assert public_sap not in list_usable_category(other_user)
    with pytest.raises(PermissionDeniedError):
        build_sub(other_user, public_sap, "Nyusup")
    with pytest.raises(ValidationError):
        create_entry(other_user, public_sap, "Numpang Public")

def test_user_cannot_edit_root_category(app, registered_user, category_dict):
    """Negative (RBAC): user biasa ga bisa ubah folder Public."""
    with pytest.raises(PermissionDeniedError):
        update_category(registered_user, category_dict["Public"], {"name": "Public", "description": "diubah"})

def test_delete_sub_with_child_moves_all_links_to_parent(app, registered_user, category_dict):
    """Positive: hapus sub bertingkat, semua link pindah ke induk."""
    from app.extensions import db
    from app.models import AccessEntry, Category

    office = build_root(registered_user)
    sap = build_sub(registered_user, office, "SAP")
    modul = build_sub(registered_user, sap, "Modul FI")
    entry_id_list = [create_entry(registered_user, category, f"Link {category.name}").id for category in (sap, modul)]
    sub_id_list = [sap.id, modul.id]
    assert delete_category(registered_user, sap) == 2
    db.session.expire_all()
    assert all(db.session.get(Category, category_id) is None for category_id in sub_id_list)
    assert {db.session.get(AccessEntry, entry_id).category_id for entry_id in entry_id_list} == {office.id}

def test_delete_nested_sub_moves_links_to_direct_parent(app, registered_user, category_dict):
    """Positive: hapus sub tingkat dalem -> link-nya pindah ke induk langsungnya, bukan ke folder utama."""
    sap = build_sub(registered_user, build_root(registered_user), "SAP")
    modul = build_sub(registered_user, sap, "Modul FI")
    from app.extensions import db

    entry = create_entry(registered_user, modul, "Link Modul")
    delete_category(registered_user, modul)
    db.session.refresh(entry)
    assert entry.category_id == sap.id

def test_delete_public_sub_keeps_links_public(app, admin_user, registered_user, category_dict):
    """Positive (security): hapus sub-folder Public -> link-nya pindah ke folder Public, tetep Public."""
    from app.extensions import db

    shared = build_sub(admin_user, category_dict["Public"], "Bersama")
    entry = create_entry(admin_user, shared, "Portal Bersama")
    delete_category(admin_user, shared)
    db.session.refresh(entry)
    assert entry.category_id == category_dict["Public"].id and entry.visibility == VISIBILITY_PUBLIC

def test_creator_can_delete_empty_sub(app, registered_user, category_dict):
    """Positive: pembuat folder boleh hapus folder-nya yg masih kosong."""
    sap = build_sub(registered_user, build_root(registered_user), "SAP")
    delete_category(registered_user, sap)
    assert sap not in list_usable_category(registered_user)

def test_sub_named_like_default_is_not_locked(app, registered_user, category_dict):
    """Positive: sub-folder pribadi bernama 'Public' bukan folder bawaan, & seed ga ketipu."""
    fake_public = build_sub(registered_user, build_root(registered_user), "Public")
    assert is_default_category(fake_public) is False
    assert seed_default_categories() == 0

def test_folders_sorted_like_file_explorer(app, registered_user, category_dict):
    """Positive: folder urut ala File Explorer di semua level: Public duluan, A-Z tanpa beda huruf besar/kecil, angka dibaca angka."""
    from app.services.category_service import list_category_summary

    for name in ["Folder 10", "beta", "Folder 2", "Alpha"]:
        build_root(registered_user, name)
    parent = build_root(registered_user, "Zeta")
    for name in ["Sub 10", "sub 9", "Sub 1"]:
        build_sub(registered_user, parent, name)
    summary_list = list_category_summary(registered_user)
    assert [node["category"].name for node in summary_list] == ["Public", "Alpha", "beta", "Folder 2", "Folder 10", "Zeta"]
    assert [child["category"].name for child in summary_list[-1]["child_list"]] == ["Sub 1", "sub 9", "Sub 10"]
    usable_name_list = [category.name for category in list_usable_category(registered_user)]
    assert usable_name_list.index("Folder 2") < usable_name_list.index("Folder 10")
