"""Test halaman group."""
from app.extensions import db
from app.models import AccessEntry, Category, GroupEntry, GroupMember
from app.services.access_entry_service import create_access_entry
from app.services.group_service import accept_invitation, create_group, delete_group, invite_member, list_addable_entry
from app.utils.constants import GROUP_MEMBER_STATUS_INVITED, VISIBILITY_PRIVATE
from tests.conftest import entry_place


def create_entry(user, category, title, url):
    """Helper: bikin link private."""
    return create_access_entry(user, {
        **entry_place(category), "title": title, "url": url,
        "address": "", "port": "", "username": "", "access_note": "", "description": "",
        "visibility": VISIBILITY_PRIVATE,
    })


def test_groups_require_login(client):
    """Negative (security): belum login ga bisa buka group."""
    response = client.get("/groups/")
    assert response.status_code == 302
    assert "/auth/login" in response.location


def test_create_group_via_form(logged_in_client):
    """Positive: bikin group dari form -> masuk ke detail."""
    response = logged_in_client.post("/groups/new", data={"name": "Tim Server", "description": "Link server"})
    assert response.status_code == 302
    assert "Tim Server" in logged_in_client.get(response.location).get_data(as_text=True)


def test_non_member_group_returns_404(logged_in_client, other_user):
    """Negative (security): bukan anggota -> 404."""
    group = create_group(other_user, {"name": "Group Orang"})
    assert logged_in_client.get(f"/groups/{group.id}").status_code == 404


def test_member_cannot_edit_group(logged_in_client, registered_user, other_user):
    """Negative (security): anggota biasa ga bisa edit -> 403."""
    group = create_group(other_user, {"name": "Group Orang"})
    accept_invitation(registered_user, invite_member(other_user, group, registered_user.email))
    assert logged_in_client.get(f"/groups/{group.id}").status_code == 200
    assert logged_in_client.get(f"/groups/{group.id}/edit").status_code == 403


def test_invite_member_via_form(logged_in_client, registered_user, other_user):
    """Positive: undang lewat form -> status invited."""
    group = create_group(registered_user, {"name": "Tim Network"})
    response = logged_in_client.post(f"/groups/{group.id}/members", data={"email": other_user.email})
    assert response.status_code == 302
    member = db.session.execute(db.select(GroupMember).filter_by(user_id=other_user.id)).scalar_one()
    assert member.status == GROUP_MEMBER_STATUS_INVITED


def test_add_existing_entry_via_form(logged_in_client, registered_user, category_dict):
    """Positive: tambah link yg udah ada -> muncul di halaman group."""
    group = create_group(registered_user, {"name": "Tim Network"})
    entry = create_entry(registered_user, "Web", "Portal Absensi", "https://absen.spindo.com")
    response = logged_in_client.post(f"/groups/{group.id}/entries", data={"entry_id": str(entry.id)})
    assert response.status_code == 302
    assert "Portal Absensi" in logged_in_client.get(f"/groups/{group.id}").get_data(as_text=True)


def test_create_entry_directly_into_group(logged_in_client, registered_user, category_dict):
    """Positive: tombol Link Baru di group -> abis simpan langsung masuk group."""
    group = create_group(registered_user, {"name": "Tim Network"})
    response = logged_in_client.post("/entries/new", data={
        "entry_type": "Web",
        "title": "Portal Baru",
        "url": "https://baru.spindo.com",
        "visibility": VISIBILITY_PRIVATE,
        "group_id": str(group.id),
    })
    assert response.status_code == 302
    assert f"/groups/{group.id}" in response.location
    assert db.session.execute(db.select(db.func.count(GroupEntry.id))).scalar() == 1


def test_groups_menu_available_in_sidebar(logged_in_client):
    """Positive: menu Groups di sidebar udah bisa diklik."""
    assert 'href="/groups/"' in logged_in_client.get("/").get_data(as_text=True)


def test_dashboard_counts_group(logged_in_client, registered_user):
    """Dashboard menampilkan group milik user beserta jumlah anggota dan link-nya."""
    import re

    group = create_group(registered_user, {"name": "Tim Network"})
    response = logged_in_client.get("/dashboard/")
    assert response.status_code == 200
    group_card = re.search(
        rf'<a\b[^>]*href="/groups/{group.id}"[^>]*>(.*?)</a>', response.get_data(as_text=True), re.DOTALL,
    )
    assert group_card is not None
    assert "Tim Network" in group_card.group(1)
    assert "1 members" in group_card.group(1)
    assert "0 data" in group_card.group(1)


def post_group_entry(client, group, title, **extra_dict):
    """Helper: bikin data lewat tombol Add Data di halaman group."""
    return client.post("/entries/new", data={
        "entry_type": "Web", "title": title, "url": "https://wiki.spindo.com", "group_id": str(group.id), **extra_dict,
    })


def find_entry(title):
    return db.session.execute(db.select(AccessEntry).where(AccessEntry.title == title)).scalars().all()


def test_entry_created_in_group_stays_in_group(logged_in_client, registered_user):
    """Positive: data dari group disimpen di group itu, ga masuk folder walau ada folder yg dikirim."""
    folder = Category(parent_id=None, user_id=registered_user.id, name="Kerja", is_active=True)
    db.session.add(folder)
    db.session.commit()
    group = create_group(registered_user, {"name": "Tim Network"})
    assert post_group_entry(logged_in_client, group, "Wiki Tim", category_id=str(folder.id)).status_code == 302
    entry = find_entry("Wiki Tim")[0]
    assert entry.group_id == group.id and entry.category_id is None
    form_html = logged_in_client.get(f"/entries/{entry.id}/edit").get_data(as_text=True)
    assert "Group: <strong>Tim Network</strong>" in form_html and 'id="category_id"' not in form_html


def test_same_title_allowed_in_other_group_but_not_same_group(logged_in_client, registered_user):
    """Positive: judul sama di group lain / data pribadi aman. Negative: judul sama di group yg sama ditolak."""
    group_a = create_group(registered_user, {"name": "Tim A"})
    group_b = create_group(registered_user, {"name": "Tim B"})
    create_entry(registered_user, "Web", "Wiki Tim", "https://wiki.spindo.com")
    assert post_group_entry(logged_in_client, group_a, "Wiki Tim").status_code == 302
    assert post_group_entry(logged_in_client, group_b, "wiki tim").status_code == 302
    response = post_group_entry(logged_in_client, group_a, "WIKI TIM")
    assert response.status_code == 200 and "already" in response.get_data(as_text=True).lower()
    assert len([entry for entry in AccessEntry.query.all() if entry.title.lower() == "wiki tim"]) == 3


def test_group_entry_not_addable_to_other_group(logged_in_client, registered_user):
    """Negative: data milik group A ga bisa ditambahin ke group B (cukup tinggal di group A)."""
    group_a = create_group(registered_user, {"name": "Tim A"})
    group_b = create_group(registered_user, {"name": "Tim B"})
    post_group_entry(logged_in_client, group_a, "Wiki Tim")
    entry = find_entry("Wiki Tim")[0]
    assert entry not in list_addable_entry(registered_user, group_b)
    logged_in_client.post(f"/groups/{group_b.id}/entries", data={"entry_id": str(entry.id)})
    assert db.session.execute(db.select(db.func.count(GroupEntry.id)).where(GroupEntry.group_id == group_b.id)).scalar() == 0


def test_deleting_group_keeps_its_data_for_creator(logged_in_client, registered_user):
    """Positive: group dihapus -> data yg dibuat di situ ga ilang, balik jadi data pribadi pembuatnya."""
    group = create_group(registered_user, {"name": "Tim A"})
    post_group_entry(logged_in_client, group, "Wiki Tim")
    delete_group(registered_user, group)
    entry = find_entry("Wiki Tim")[0]
    assert entry.group_id is None and entry.user_id == registered_user.id
