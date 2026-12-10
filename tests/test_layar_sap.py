"""Test layar ala SAP: judul layar, Jalankan, filter per kolom."""
import html
import re
import pytest
from tests.conftest import create_entry_as_is, entry_place
from app.services.audit_service import log_audit
from app.services.group_service import create_group
from app.utils.constants import AUDIT_ACTION_LOGIN_FAILED, VISIBILITY_PRIVATE, VISIBILITY_PUBLIC

def create_entry(user, category, title, visibility=VISIBILITY_PRIVATE):
    """Helper: bikin link contoh, URL-nya beda tiap judul (URL dobel ditolak)."""
    return create_entry_as_is(user, {
        **entry_place(category, visibility), "title": title, "url": f"https://{title.lower().replace(' ', '-')}.spindo.com",
        "address": "", "port": "", "username": "", "access_note": "", "description": "", "visibility": visibility,
    })

def get_html(client, url):
    """Helper: isi halaman."""
    return client.get(url).get_data(as_text=True)

def get_screen_title(html_text):
    """Helper: judul layar di panel judul atas."""
    return re.search(r'<h1 class="app-titlebar-text">([^<]*)</h1>', html_text).group(1)

# JUDUL LAYAR & KEPALA HALAMAN
def test_access_link_screen_titles(logged_in_client, registered_user, category_dict):
    """Positive: layar Data Link judulnya Access Link, form diawali Create/Edit."""
    entry = create_entry(registered_user, "Web", "Portal HR")
    assert get_screen_title(get_html(logged_in_client, "/entries/")) == "Search Data"
    assert get_screen_title(get_html(logged_in_client, f"/entries/{entry.id}")) == "Access Data: Portal HR"
    assert get_screen_title(get_html(logged_in_client, "/entries/new")) == "Create Access Data"
    assert get_screen_title(get_html(logged_in_client, f"/entries/{entry.id}/edit")) == "Edit Access Data: Portal HR"

def test_other_screen_titles(logged_in_client, registered_user):
    """Positive: layar lain ikut pola Create/Edit, Dashboard & Settings tetep namanya."""
    group = create_group(registered_user, {"name": "Tim Network"})
    assert get_screen_title(get_html(logged_in_client, "/groups/")) == "Groups"
    assert get_screen_title(get_html(logged_in_client, f"/groups/{group.id}")) == "Group: Tim Network"
    assert get_screen_title(get_html(logged_in_client, "/groups/new")) == "Create Group"
    assert get_screen_title(get_html(logged_in_client, f"/groups/{group.id}/edit")) == "Edit Group: Tim Network"
    assert get_screen_title(get_html(logged_in_client, "/")) == "Access Link Register"
    assert get_screen_title(get_html(logged_in_client, "/dashboard/")) == "Dashboard"
    assert get_screen_title(get_html(logged_in_client, "/settings/")) == "Settings"

def test_page_header_remarked(logged_in_client):
    """Positive: kepala halaman lama udah ga tampil."""
    html_text = get_html(logged_in_client, "/entries/")
    assert 'class="page-header' not in html_text and 'class="page-pretitle"' not in html_text
    assert '<div class="app-toolbar-title d-lg-none">Search Data</div>' in html_text


def get_nav_path(html_text):
    """Helper: jalur menu di tengah status bar bawah (kosong kalau ga ada)."""
    match = re.search(r'aria-label="Breadcrumb" title="You are here">\s*<ol>(.*?)</ol>', html_text)
    return re.findall(r"<li>([^<]*)</li>", match.group(1)) if match else []

def test_screen_identity_follows_menu(logged_in_client, registered_user, category_dict):
    """Positive: tiap layar nunjukin jalur menu + judulnya, submenu Folders ga ketuker satu sama lain."""
    entry = create_entry(registered_user, "Web", "Portal HR")
    for url, nav_path, screen_title in [
        ("/entries/", ["Data", "Search Data"], "Search Data"),
        ("/entries/?favorite=1", ["Data", "Favorites"], "Favorites"),
        ("/categories/public", ["Folders", "Public"], "Folder: Public"),
        (f"/entries/{entry.id}", ["Data", "Search Data", "Access Data: Portal HR"], "Access Data: Portal HR"),
        ("/entries/new", ["Data", "Search Data", "Create Access Data"], "Create Access Data"),
        ("/entries/import", ["Data", "Import Data"], "Import Access Data"),
        ("/groups/", ["Manage", "Manage Groups"], "Groups"),
        ("/categories/", ["Folders", "My Folders"], "My Folders"),
        ("/dashboard/", ["Overview", "Dashboard"], "Dashboard"),
    ]:
        html_text = get_html(logged_in_client, url)
        assert get_nav_path(html_text) == nav_path, url
        assert get_screen_title(html_text) == screen_title, url
        assert f'app-menubar-item is-current" data-bs-toggle="dropdown" data-bs-auto-close="outside" aria-expanded="false">{nav_path[0]}<' in html_text, url
    favorite_html = get_html(logged_in_client, "/entries/?favorite=1")
    assert "<title>Favorites - ALR</title>" in favorite_html
    assert '<div class="app-toolbar-path d-lg-none">Data › Favorites</div>' in favorite_html

def test_home_and_settings_have_no_guessed_path(logged_in_client):
    """Negative: Home & Settings ga ada di menu bar, jadi jalurnya ga ditebak (judul layar tetep ada)."""
    for url in ("/", "/settings/"):
        html_text = get_html(logged_in_client, url)
        assert get_nav_path(html_text) == [] and "is-current" not in html_text

# DAFTAR LINK: TABEL ABIS JALANKAN
def test_entry_list_shows_table_with_quick_search_first(logged_in_client, registered_user, category_dict):
    """Positive: buka Search Data -> tabel langsung ada, Quick search keliatan, kriteria lain dilipet di More filters."""
    create_entry(registered_user, "Web", "Portal HR")
    html_text = get_html(logged_in_client, "/entries/")
    assert 'id="daftar_link"' in html_text and "data-selection-hint" not in html_text
    assert '<input type="hidden" name="run" value="1">' in html_text
    quick_index, folded_index = html_text.index('id="filter_keyword"'), html_text.index('id="selection_body"')
    assert quick_index < folded_index and 'class="collapse" id="selection_body"' in html_text and "More filters" in html_text

def test_entry_list_shows_table_after_run(logged_in_client, registered_user, category_dict, read_entry_table):
    """Positive: Jalankan tanpa kriteria -> semua link, penanda run ikut kebawa ke urutan/halaman."""
    create_entry(registered_user, "Web", "Portal HR")
    html_text = get_html(logged_in_client, "/entries/?run=1")
    assert 'id="daftar_link"' in html_text and "data-selection-hint" not in html_text
    payload = read_entry_table(logged_in_client, "/entries/?run=1")
    assert [row["title"] for row in payload["rows"]] == ["Portal HR"]
    assert payload["heading"]["text"] == "All data: 1"
    assert payload["query"] == {"run": ["1"]}
    assert {column["key"]: column["next_sort"] for column in payload["columns"]}["title"] == "title"

def test_sidebar_filter_shows_table(logged_in_client, registered_user, category_dict):
    """Positive: menu Public Folder langsung nampilin tabel isi folder Public."""
    create_entry(registered_user, "Web", "Portal Umum", visibility=VISIBILITY_PUBLIC)
    html_text = get_html(logged_in_client, "/categories/public")
    assert 'id="daftar_link"' in html_text and "Portal Umum" in html_text

# FILTER PER KOLOM
def test_column_filter_row(logged_in_client, registered_user, category_dict, read_entry_table):
    """Positive: filter per kolom ada (teks & pilihan), nilai yg kepake keisi, urutan & penanda run ikut kebawa."""
    create_entry(registered_user, "Web", "Portal HR")
    payload = read_entry_table(logged_in_client, "/entries/?run=1&title=portal*&sort=-title")
    filter_dict = {column["key"]: column["filter"] for column in payload["columns"]}
    assert filter_dict["title"] == {"key": "title", "kind": "text", "value": "portal*", "option_list": [], "is_locked": False}
    assert filter_dict["entry_type"]["kind"] == "choice"
    assert filter_dict["description"] is None
    assert payload["sort"] == "-title"
    assert payload["query"] == {"run": ["1"], "sort": ["-title"], "title": ["portal*"]}

def test_column_filter_locked_for_multi_value(logged_in_client, registered_user, category_dict, read_entry_table):
    """Negative: isian yg lagi diisi banyak nilai (Multi Selection) dikunci di baris filter, nilainya tetep kebawa."""
    create_entry(registered_user, "Web", "Portal HR")
    payload = read_entry_table(logged_in_client, "/entries/?title=portal*&title=router*")
    assert {column["key"]: column["filter"] for column in payload["columns"]}["title"]["is_locked"] is True
    assert payload["query"]["title"] == ["portal*", "router*"]

def test_column_filter_filters_table(logged_in_client, registered_user, category_dict):
    """Positive: isi filter kolom Judul (sama kayak isian Kriteria) -> tabel cuma nampilin yg cocok."""
    create_entry(registered_user, "Web", "Portal HR")
    create_entry(registered_user, "Web", "Router Lantai")
    table_html = get_html(logged_in_client, "/entries/?run=1&title=router*").split('id="daftar_link"')[1].split("data-status-bar")[0]
    assert "Router Lantai" in table_html and "Portal HR" not in table_html

@pytest.mark.parametrize("url, form_id", [("/users/", "column_filter_user"), ("/audit-logs/", "column_filter_audit")])
def test_column_filter_on_admin_tables(admin_client, url, form_id):
    """Positive: tabel Users & Audit Logs juga punya filter per kolom."""
    log_audit(AUDIT_ACTION_LOGIN_FAILED, "users", actor_email="penyusup@luar.com", is_commit=True)
    html_text = get_html(admin_client, url)
    assert f'id="{form_id}"' in html_text and f'form="{form_id}"' in html_text

def test_column_filter_keeps_run_marker(logged_in_client, registered_user, category_dict, read_entry_table):
    """Positive: dibuka dari menu (tanpa run) lalu filter kolom dikosongin -> tabel tetep tampil (run ikut kebawa)."""
    create_entry(registered_user, "Web", "Portal Umum")
    payload = read_entry_table(logged_in_client, "/entries/?favorite=1")
    assert payload["query"] == {"run": ["1"], "favorite": ["1"]}

def test_page_info_still_shown(logged_in_client, registered_user, category_dict):
    """Positive: keterangan halaman (type & folder di detail) tetep tampil walau kepala halaman di-remark."""
    entry = create_entry(registered_user, "Web", "Portal HR")
    page_info_html = get_html(logged_in_client, f"/entries/{entry.id}").split('class="page-info"')[1].split("data-flash-list")[0]
    assert "Web" in page_info_html and "No folder" in page_info_html


# MENU BAR
def get_menu_label_list(html_text):
    """Helper: semua isi dropdown di menu bar (Overview/Data/Manage/Administration)."""
    menu_html = html_text.split('aria-label="Menu bar"')[1].split('class="app-menubar-end"')[0]
    return [html.unescape(label.strip()) for label in re.findall(r'class="dropdown-item">\s*(?:<svg.*?</svg>)?\s*([^<]+)</a>', menu_html, re.S)]

def test_menu_lists_only_allowed_menu_without_code(logged_in_client):
    """Positive + security: user biasa dapet menu biasa, menu khusus admin ga ikut; kolom kode menu udah ga ada."""
    html_text = get_html(logged_in_client, "/")
    label_list = get_menu_label_list(html_text)
    assert {"Dashboard", "Public", "My Folders", "Search Data", "Favorites", "Import Data", "Manage Groups", "Manage Folders"} <= set(label_list)
    # menu Links lama (All Links / Add Link) udah diganti Folders
    assert not {"All Links", "Add Link"} & set(label_list)
    assert not {"Manage Users", "Data Monitoring", "URL Monitoring", "Backup & Restore", "Audit Logs", "Change Path Backup"} & set(label_list)
    assert "data-command-input" not in html_text and "Menu code" not in html_text

def test_menu_admin_gets_admin_menu(admin_client):
    """Positive: admin dapet menu kelola juga."""
    html_text = get_html(admin_client, "/")
    assert {"Manage Users", "Data Monitoring", "URL Monitoring", "Backup & Restore", "Change Path Backup", "My Folders", "Audit Logs"} <= set(get_menu_label_list(html_text))
    assert 'aria-expanded="false">Administration</button>' in html_text

def test_menu_bar_and_system_toolbar_on_every_screen(logged_in_client):
    """Positive: menu bar + toolbar sistem ada (tanpa shortcut keyboard)."""
    html_text = get_html(logged_in_client, "/entries/new")
    assert 'aria-label="Menu bar"' in html_text
    for title in ("Overview", "Data"):
        assert f'aria-expanded="false">{title}' in html_text
    # Manage masih ada Manage Groups/Folders buat user biasa; isi Administration dikunci semua -> ga nongol, Account udah dihapus
    assert 'aria-expanded="false">Manage</button>' in html_text
    assert 'aria-expanded="false">Administration</button>' not in html_text
    assert 'aria-expanded="false">Account</button>' not in html_text
    assert 'aria-expanded="false">Tools</button>' not in html_text
    system_html = html_text.split('aria-label="System toolbar"')[1].split("</header>")[0]
    # Save ga ada di toolbar sistem, cuma di toolbar layar (deket form)
    assert 'aria-label="Save"' not in system_html and 'aria-label="Cancel"' in system_html
    assert "data-fkey" not in system_html
    # tiap tombol toolbar sistem ada tulisannya, ga cuma ikon
    for label in ("Back", "Exit", "Cancel", "Find", "Help", "Appearance"):
        assert f'<span class="app-system-label">{label}</span>' in system_html
    # layar besar: tombol Save bertulisan juga ada di toolbar layar (layar Display ga ada)
    assert 'app-toolbar-save d-none d-lg-inline-flex" title="Save changes"' in html_text
    search_html = get_html(logged_in_client, "/entries/")
    assert 'app-toolbar-save d-none d-lg-inline-flex" title="Save changes"' not in search_html
    # Search Data punya tombol Add Link
    assert '<a href="/entries/new" class="btn btn-primary">' in search_html.split('class="app-toolbar-actions"')[1]

# EASY ACCESS (layar awal)
def test_easy_access_tree_shows_favorites_and_locked_admin_transactions(logged_in_client, registered_user, other_user, category_dict):
    """Positive + security: Favorites isinya link favorit yg masih boleh diliat, transaksi admin tampil digembok tanpa link."""
    from app.services.access_entry_service import toggle_favorite
    own_entry = create_entry(registered_user, "Web", "Portal Favorit")
    other_entry = create_entry(other_user, "Web", "Portal Orang", visibility=VISIBILITY_PUBLIC)
    toggle_favorite(registered_user, own_entry)
    toggle_favorite(registered_user, other_entry)
    # link orang lain diganti Private: favoritnya ga boleh nongol lagi
    other_entry.visibility = VISIBILITY_PRIVATE
    from app.extensions import db
    db.session.commit()
    html_text = get_html(logged_in_client, "/")
    tree_html = html_text.split('aria-label="ALR menu tree"')[1].split("</nav>")[0]
    assert f'href="/entries/{own_entry.id}"' in tree_html and "Portal Favorit" in tree_html
    assert "Portal Orang" not in tree_html
    # lebar pohon paten: ga ada garis geser
    assert "data-easy-access-splitter" not in html_text
    assert "<span>Search Data</span>" in tree_html and "ea-code" not in tree_html
    for label in ("Manage Users", "Data Monitoring", "URL Monitoring", "Audit Logs", "Backup &amp; Restore", "Change Path Backup"):
        assert f'data-locked-message="You are not authorized to open the {label} menu. Admins only."' in tree_html
    assert tree_html.count("ea-leaf-locked") == 6
    # kartu aksi di kanan pohon buat user baru
    action_html = html_text.split('class="ea-action-list"')[1].split('class="ea-recent"')[0]
    assert all(f'href="{url}"' in action_html for url in ("/entries/", "/entries/new", "/categories/", "/entries/import"))
    assert not any(f'href="{url}"' in tree_html for url in ("/users/", "/link-monitoring/", "/backups/", "/audit-logs/", "/manage/"))

def test_home_lists_recently_updated_data(logged_in_client, registered_user, other_user, category_dict):
    """Positive: Home nunjukin data yg terakhir diubah (yg boleh diliat aja); belum ada data -> ajakan Add Data."""
    assert "No data yet." in get_html(logged_in_client, "/")
    create_entry(registered_user, "Web", "Portal HR")
    create_entry(other_user, "Web", "Portal Orang")
    recent_html = get_html(logged_in_client, "/").split('class="ea-recent"')[1]
    assert "Portal HR" in recent_html and "Portal Orang" not in recent_html

def test_easy_access_admin_tree_has_admin_transactions(admin_client):
    """Positive: admin dapet folder Manage lengkap di pohon."""
    tree_html = get_html(admin_client, "/").split('aria-label="ALR menu tree"')[1].split("</nav>")[0]
    assert "<span>Manage Users</span>" in tree_html and "<span>Audit Logs</span>" in tree_html
    assert "data-locked-message" not in tree_html

def test_dashboard_is_transaction_db(logged_in_client):
    """Positive: Dashboard pindah ke /dashboard, layar awal jadi Easy Access."""
    assert 'data-access-level="standard"' in get_html(logged_in_client, "/dashboard/")
    # alamat tanpa garis miring (diketik manual) dibelokin ke /dashboard/, bukan 404
    response = logged_in_client.get("/dashboard")
    assert response.status_code == 308 and response.headers["Location"].endswith("/dashboard/")
    assert "Dashboard" in get_menu_label_list(get_html(logged_in_client, "/"))

def test_easy_access_has_no_duplicate_folders_node(logged_in_client, category_dict):
    """Negative: Folders cuma ada sekali di pohon Easy Access (di dalem ALR Menu), ga dobel."""
    tree_html = get_html(logged_in_client, "/").split('aria-label="ALR menu tree"')[1].split("</nav>")[0]
    assert tree_html.count("<span>Folders</span>") == 1
    assert "<span>Public</span>" in tree_html and "<span>My Folders</span>" in tree_html
    # Dashboard langsung di bawah ALR Menu, ga dibungkus folder Overview
    assert "<span>Overview</span>" not in tree_html and 'href="/dashboard/"' in tree_html
