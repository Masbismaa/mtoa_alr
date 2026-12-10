"""Test halaman jelajah folder & sub-folder lewat route."""
from app.extensions import db
from app.models import Category
from app.services.category_service import create_category, create_sub_category

def get_category_by_name(name):
    """Helper: ambil folder dari nama (nama di test ini unik)."""
    return db.session.execute(db.select(Category).filter_by(name=name)).scalar_one_or_none()

def make_folder(user, name, parent=None):
    """Helper: folder utama (parent None) atau sub-folder milik user."""
    data_dict = {"name": name, "description": ""}
    return create_sub_category(user, parent, data_dict) if parent else create_category(user, data_dict)

def test_home_shows_category_forum(logged_in_client, registered_user, category_dict):
    """Positive: Home (ringkasan) nampilin daftar folder (Public + punya sendiri). Tabel link udah pindah ke Daftar Link."""
    make_folder(registered_user, "Kantor")
    html_text = logged_in_client.get("/dashboard/").get_data(as_text=True)
    assert 'id="kategori"' in html_text
    assert 'id="daftar_link"' not in html_text
    assert "Kantor" in html_text and "Public" in html_text

def test_user_can_browse_category(logged_in_client, registered_user, category_dict):
    """Positive: user biasa bisa buka folder sendiri, keliatan sub-nya & bisa nambah link di situ."""
    office = make_folder(registered_user, "Kantor")
    make_folder(registered_user, "SAP", office)
    html_text = logged_in_client.get(f"/categories/{office.id}").get_data(as_text=True)
    assert "Sub-folders" in html_text
    assert "SAP" in html_text
    assert "Add Link here" in html_text

def test_user_can_browse_public_but_not_add(logged_in_client, category_dict):
    """Positive + negative: folder Public bisa dibuka user biasa, tapi tombol tambah link/sub-folder ga ada."""
    html_text = logged_in_client.get("/categories/public").get_data(as_text=True)
    assert '<h1 class="app-titlebar-text">Folder: Public</h1>' in html_text
    assert "Add Link here" not in html_text and "/sub/new" not in html_text

def test_user_can_create_sub_via_form(logged_in_client, registered_user, category_dict):
    """Positive: user biasa nambah sub-folder di folder sendiri lewat form."""
    office = make_folder(registered_user, "Kantor")
    response = logged_in_client.post(f"/categories/{office.id}/sub/new", data={"name": "SAP", "description": ""})
    assert response.status_code == 302
    assert get_category_by_name("SAP").parent_id == office.id

def test_user_cannot_create_sub_in_public(logged_in_client, category_dict):
    """Negative (RBAC): user biasa nambah sub-folder di folder Public -> 403, ga ada yg kebikin."""
    response = logged_in_client.post(f"/categories/{category_dict['Public'].id}/sub/new", data={"name": "Nyusup", "description": ""})
    assert response.status_code == 403
    assert get_category_by_name("Nyusup") is None

def test_other_user_cannot_edit_sub(client, registered_user, other_user, user_password, category_dict):
    """Negative (RBAC): folder bikinan orang lain -> 403."""
    sap = make_folder(registered_user, "SAP")
    client.post("/auth/login", data={"email": other_user.email, "password": user_password})
    assert client.post(f"/categories/{sap.id}/edit", data={"name": "Hack"}).status_code == 403
    assert client.post(f"/categories/{sap.id}/delete").status_code == 403
    assert sap.name == "SAP"

def test_inactive_category_hidden_from_user(logged_in_client, registered_user, category_dict):
    """Negative: folder nonaktif -> 404 buat user biasa."""
    sap = make_folder(registered_user, "SAP")
    sap.is_active = False
    db.session.commit()
    assert logged_in_client.get(f"/categories/{sap.id}").status_code == 404

def test_private_sub_category_of_other_user_hidden(logged_in_client, other_user, category_dict):
    """Negative (security): folder pribadi orang lain -> 404."""
    other_sap = make_folder(other_user, "SAP Orang")
    assert logged_in_client.get(f"/categories/{other_sap.id}").status_code == 404
    assert logged_in_client.get(f"/categories/{other_sap.id}/table-data").status_code == 404
    assert logged_in_client.get(f"/categories/{other_sap.id}/sub/new").status_code == 404
    assert "SAP Orang" not in logged_in_client.get("/categories/").get_data(as_text=True)
    assert "SAP Orang" not in logged_in_client.get("/entries/new").get_data(as_text=True)

def test_add_link_here_preselects_category(logged_in_client, registered_user, category_dict):
    """Positive: tombol 'Add Link here' bikin foldernya langsung kepilih."""
    office = make_folder(registered_user, "Kantor")
    sap = make_folder(registered_user, "SAP", office)
    html_text = logged_in_client.get(f"/entries/new?category_id={sap.id}").get_data(as_text=True)
    assert f'value="{sap.id}"' in html_text
    assert "Kantor › SAP" in html_text
    option_html = html_text.split(f'value="{sap.id}"')[1].split(">")[0]
    assert "selected" in option_html

def test_owner_deletes_sub_with_links_via_page(logged_in_client, registered_user, other_user, category_dict):
    """Positive + negative: pemilik hapus sub-folder berisi link, link pindah ke induk."""
    from app.models import AccessEntry
    from tests.conftest import create_entry_as_is

    office = make_folder(registered_user, "Kantor")
    sap = make_folder(registered_user, "SAP", office)
    entry = create_entry_as_is(registered_user, {
        "entry_type": "Web", "category_id": sap.id, "title": "SAP Fiori", "url": "https://fiori.spindo.com", "address": "",
        "port": "", "username": "", "access_note": "", "description": "", "visibility": "private",
    })
    other_sap = make_folder(other_user, "SAP Orang")
    assert logged_in_client.post(f"/categories/{other_sap.id}/delete").status_code == 403
    # tombol Delete ada di baris sub-folder di halaman induknya
    assert f'action="/categories/{sap.id}/delete"' in logged_in_client.get(f"/categories/{office.id}").get_data(as_text=True)
    response = logged_in_client.post(f"/categories/{sap.id}/delete", follow_redirects=True)
    assert "1 link(s) moved to Kantor" in response.get_data(as_text=True)
    assert get_category_by_name("SAP") is None
    assert db.session.get(AccessEntry, entry.id).category_id == office.id

def test_owner_deletes_main_folder_links_become_folderless(logged_in_client, registered_user, category_dict):
    """Positive: hapus folder utama berisi link -> link-nya jadi tanpa folder, ga ada yg ilang."""
    from app.models import AccessEntry
    from tests.conftest import create_entry_as_is

    office = make_folder(registered_user, "Kantor")
    entry = create_entry_as_is(registered_user, {
        "entry_type": "Web", "category_id": office.id, "title": "Portal", "url": "https://portal.spindo.com", "address": "",
        "port": "", "username": "", "access_note": "", "description": "", "visibility": "private",
    })
    response = logged_in_client.post(f"/categories/{office.id}/delete", follow_redirects=True)
    assert "1 link(s) moved to no folder" in response.get_data(as_text=True)
    assert db.session.get(AccessEntry, entry.id).category_id is None

def test_browse_shows_explorer_tree(logged_in_client, registered_user, other_user, category_dict):
    """Positive + negative (security): panel kiri = pohon Public + folder sendiri, folder aktif ditandai, induknya kebuka."""
    office = make_folder(registered_user, "Kantor")
    sap = make_folder(registered_user, "SAP", office)
    make_folder(registered_user, "Rumah")
    make_folder(other_user, "Rahasia Orang")
    html_text = logged_in_client.get(f"/categories/{sap.id}").get_data(as_text=True)
    tree_html = html_text.split('aria-label="Folders"')[1].split("</nav>")[0]
    assert "Public" in tree_html and "Rumah" in tree_html and "Rahasia Orang" not in tree_html
    assert tree_html.count("folder-tree-link active") == 1
    assert tree_html.split("folder-tree-link active")[0].rsplit('href="', 1)[1].startswith(f'/categories/{sap.id}"')
    assert 'aria-current="page"' in tree_html
    office_block = tree_html.split(f'href="/categories/{office.id}"')[1]
    assert "<details open>" in office_block.split("</details>")[0]
