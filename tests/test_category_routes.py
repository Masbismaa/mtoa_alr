"""Test halaman kelola folder: folder pribadi tiap user + folder Public (admin)."""
from app.extensions import db
from app.models import Category
from app.services.category_service import create_category, create_sub_category

def get_category_by_name(name):
    """Helper: ambil kategori dari nama."""
    return db.session.execute(db.select(Category).filter_by(name=name)).scalar_one_or_none()

def test_categories_require_login(client):
    """Negative (security): belum login dilempar ke halaman login."""
    response = client.get("/categories/")
    assert response.status_code == 302
    assert "/auth/login" in response.location

def test_user_manages_own_categories_on_category_page(logged_in_client, registered_user, other_user, category_dict):
    """Positive + negative (RBAC): user cuma bisa kelola folder sendiri, folder Public keliatan tapi ga bisa diubah."""
    public = category_dict["Public"]
    sap = create_category(registered_user, {"name": "SAP", "description": ""})
    other_sap = create_category(other_user, {"name": "SAP Orang", "description": ""})
    html_text = logged_in_client.get("/categories/").get_data(as_text=True)
    assert "SAP" in html_text and "SAP Orang" not in html_text and "Public" in html_text
    assert f"/categories/{sap.id}/edit" in html_text and f"/categories/{sap.id}/delete" in html_text
    assert f"/categories/{public.id}/edit" not in html_text and f"/categories/{public.id}/sub/new" not in html_text
    assert logged_in_client.post(f"/categories/{public.id}/toggle").status_code == 403
    assert logged_in_client.get(f"/categories/{public.id}/sub/new").status_code == 403
    assert logged_in_client.post(f"/categories/{other_sap.id}/toggle").status_code == 403
    logged_in_client.post(f"/categories/{sap.id}/toggle")
    assert sap.is_active is False

def test_admin_sees_category_table(admin_client, category_dict):
    """Positive: admin buka Public Folder -> ada tanda bawaan + bisa nambah sub-folder & link di sana."""
    html_text = admin_client.get("/categories/public").get_data(as_text=True)
    assert "Built-in" in html_text and "Add Data here" in html_text
    assert f"/categories/{category_dict['Public'].id}/sub/new" in html_text

def test_admin_sidebar_category_menu_is_link(admin_client, category_dict):
    """Positive: menu Categories udah bisa diklik (bukan 'Segera' lagi)."""
    assert 'href="/categories/"' in admin_client.get("/").get_data(as_text=True)

def test_user_adds_private_main_category(logged_in_client, other_user, category_dict):
    """Positive + negative: user bikin folder utama pribadi."""
    assert "Add Folder" in logged_in_client.get("/categories/").get_data(as_text=True)
    response = logged_in_client.post("/categories/new", data={"name": "Database", "description": "Server DB"})
    assert response.status_code == 302
    database = get_category_by_name("Database")
    assert database is not None and database.parent_id is None
    html_text = logged_in_client.get("/categories/").get_data(as_text=True)
    assert "Database" in html_text and f"/categories/{database.id}/edit" in html_text
    assert logged_in_client.get(f"/categories/{database.id}").status_code == 200
    from app.services.category_service import create_category
    other_main = create_category(other_user, {"name": "Punya Orang", "description": ""})
    assert "Punya Orang" not in logged_in_client.get("/categories/").get_data(as_text=True)
    assert logged_in_client.get(f"/categories/{other_main.id}").status_code == 404
    assert logged_in_client.post(f"/categories/{other_main.id}/toggle").status_code == 403

def test_create_main_category_same_as_builtin_shows_error(logged_in_client, category_dict):
    """Negative: folder utama ga boleh kembar sama folder Public (beda huruf besar/kecil tetep ditolak)."""
    response = logged_in_client.post("/categories/new", data={"name": "PUBLIC", "description": ""})
    assert response.status_code == 200
    assert "already exists" in response.get_data(as_text=True)

def test_create_duplicate_sub_shows_error(admin_client, category_dict):
    """Negative: nama sub dobel (beda huruf besar/kecil) balik ke form + pesan error."""
    url = f"/categories/{category_dict['Public'].id}/sub/new"
    assert admin_client.post(url, data={"name": "SAP", "description": ""}).status_code == 302
    response = admin_client.post(url, data={"name": "sap", "description": ""})
    assert response.status_code == 200
    assert "already exists" in response.get_data(as_text=True)

def test_admin_toggle_category(admin_client, admin_user, category_dict):
    """Positive: nonaktifin folder, ilang dari form tambah link."""
    category = create_sub_category(admin_user, category_dict["Public"], {"name": "Printer", "description": ""})
    # follow_redirects biar flash "Printer dinonaktifkan" kebaca di halaman ini, ga kebawa ke form link
    admin_client.post(f"/categories/{category.id}/toggle", follow_redirects=True)
    assert category.is_active is False
    assert "Printer" not in admin_client.get("/entries/new").get_data(as_text=True)

def test_admin_delete_default_category_blocked(admin_client, category_dict):
    """Negative: hapus folder Public bawaan ditolak, datanya tetep ada."""
    response = admin_client.post(f"/categories/{category_dict['Public'].id}/delete", follow_redirects=True)
    assert "be deleted" in response.get_data(as_text=True)
    assert get_category_by_name("Public") is not None

def test_unknown_category_returns_404(admin_client):
    """Negative: id ngasal -> 404."""
    assert admin_client.get("/categories/999/edit").status_code == 404
def test_private_folder_page_lists_only_own_folders(logged_in_client, registered_user, category_dict):
    """Positive + negative: Private Folder cuma isi folder pribadi, folder Public ga ikut (punya menu sendiri)."""
    office = create_category(registered_user, {"name": "Kantor", "description": ""})
    html_text = logged_in_client.get("/categories/").get_data(as_text=True)
    assert '<h1 class="app-titlebar-text">My Folders</h1>' in html_text
    assert f'href="/categories/{office.id}"' in html_text
    assert f'href="/categories/{category_dict["Public"].id}"' not in html_text and "Built-in" not in html_text

def test_admin_deactivates_public_sub_from_folder_page(admin_client, admin_user, category_dict):
    """Positive: admin bisa nonaktifin sub-folder Public dari halaman foldernya, balik ke folder Public."""
    public = category_dict["Public"]
    shared = create_sub_category(admin_user, public, {"name": "Bersama", "description": ""})
    html_text = admin_client.get(f"/categories/{shared.id}").get_data(as_text=True)
    assert f'action="/categories/{shared.id}/toggle"' in html_text
    assert f'action="/categories/{public.id}/toggle"' not in admin_client.get(f"/categories/{public.id}").get_data(as_text=True)
    response = admin_client.post(f"/categories/{shared.id}/toggle", data={"back": f"/categories/{public.id}"})
    assert response.location.endswith(f"/categories/{public.id}") and shared.is_active is False
