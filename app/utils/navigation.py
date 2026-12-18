"""Daftar menu sidebar (dikelompokin per bagian). Satu tempat, dipake layout di semua halaman."""
from flask import current_app, request, url_for

from app.security.access_policy import is_admin

# parameter URL yg ikut nentuin menu mana yg aktif (misal filter favorit di Daftar Link)
NAV_MATCH_QUERY_KEY_LIST = ["favorite", "monitor"]

# endpoint yg belum ada tampil "Segera"; menu tanpa akses tampil dikunci
SIDEBAR_SECTION_LIST = [
    {"title": "Overview", "item_list": [
        {"label": "Dashboard", "endpoint": "main.dashboard", "icon": "dashboard"},
    ]},
    # link selalu ada di folder; Add Link lewat tombol "Add Link here" di tiap folder
    {"title": "Folders", "item_list": [
        {"label": "Public", "endpoint": "categories.public", "icon": "globe"},
        {"label": "My Folders", "endpoint": "categories.index", "icon": "lock"},
    ]},
    {"title": "Data", "item_list": [
        {"label": "Search Data", "endpoint": "entries.index", "icon": "search"},
        {"label": "Favorites", "endpoint": "entries.index", "query_dict": {"favorite": "1"}, "icon": "star"},
        {"label": "Import Data", "endpoint": "entries.import_page", "icon": "upload"},
    ]},
    # shortcut: Manage Folders belum punya halaman sendiri, numpang My Folders; ganti endpoint-nya pas halamannya ada
    {"title": "Manage", "item_list": [
        {"label": "Manage Users", "endpoint": "users.index", "icon": "user", "is_admin_only": True},
        {"label": "Manage Groups", "endpoint": "groups.index", "icon": "group"},
        {"label": "Manage Folders", "endpoint": "categories.index", "icon": "folder"},
    ]},
    # Settings & Logout ada di menu profil kanan atas
    {"title": "Administration", "item_list": [
        # admin di Search Data udah liat semua data; monitor=1 cuma penanda biar menu ini yg nyala, bukan Search Data
        {"label": "Data Monitoring", "endpoint": "entries.index", "query_dict": {"monitor": "1"}, "icon": "chart_bar", "is_admin_only": True},
        {"label": "URL Monitoring", "endpoint": "link_monitor.index", "icon": "world_check", "is_admin_only": True},
        {"label": "Audit Logs", "endpoint": "audit.index", "icon": "audit", "is_admin_only": True},
        {"label": "Backup & Restore", "endpoint": "backup.index", "icon": "database_export", "is_admin_only": True},
        {"label": "Change Path Backup", "endpoint": "storage.index", "icon": "folder_cog", "is_admin_only": True},
    ]},
]


def build_nav_link(nav_item, active_endpoint):
    """Lengkapin satu menu: url, udah ada halamannya atau belum, lagi aktif atau nggak."""
    endpoint = nav_item["endpoint"]
    query_dict = nav_item.get("query_dict", {})
    is_available = endpoint in current_app.view_functions
    is_query_match = all(request.args.get(key, "") == query_dict.get(key, "") for key in NAV_MATCH_QUERY_KEY_LIST)
    return {
        **nav_item,
        "url": url_for(endpoint, **query_dict) if is_available else None,
        "is_available": is_available,
        "is_active": endpoint == active_endpoint and is_query_match,
    }

def can_open_nav_item(user, nav_item):
    """Menu khusus admin cuma bisa dibuka admin, sisanya semua user."""
    return not nav_item.get("is_admin_only") or is_admin(user)

def build_sidebar_section_list(user, active_endpoint):
    """Susun semua menu per bagian + tandain yg lagi aktif & yg dikunci karena user ga punya aksesnya."""
    section_list = []
    for section in SIDEBAR_SECTION_LIST:
        item_list = []
        for nav_item in section["item_list"]:
            if not can_open_nav_item(user, nav_item):
                item_list.append({**nav_item, "is_locked": True, "lock_reason": "Admins only"})
                continue
            if "child_list" in nav_item:
                child_list = [build_nav_link(child_item, active_endpoint) for child_item in nav_item["child_list"]]
                # menu induk kebuka kalau salah satu anaknya lagi aktif
                item_list.append({**nav_item, "child_list": child_list, "is_open": any(child["is_active"] for child in child_list)})
            else:
                item_list.append(build_nav_link(nav_item, active_endpoint))
        section_list.append({
            "title": section["title"], "item_list": item_list,
            "is_open": any(item.get("is_active") or item.get("is_open") for item in item_list),
        })
    return section_list

def is_nav_path_exact(section_list):
    """True kalau halaman ini emang salah satu menu (bukan halaman turunan kayak tambah/edit/detail)."""
    return any(child.get("is_active") for section in section_list for item in section["item_list"]
               for child in item.get("child_list") or [item])


def build_nav_path(section_list, endpoint):
    """Jalur menu halaman ini (Bagian > Menu > Submenu) buat penanda posisi; halaman di luar menu ikut menu blueprint-nya."""
    blueprint = (endpoint or "").split(".")[0]
    fallback_path = []
    for section in section_list:
        for item in section["item_list"]:
            for child in item.get("child_list") or [item]:
                path = [section["title"], item["label"]] if child is item else [section["title"], item["label"], child["label"]]
                if child.get("is_active"):
                    return path
                # halaman detail/edit: cukup bagian + menu induknya. Blueprint main (Home & Dashboard) ga bisa ditebak
                if not fallback_path and blueprint != "main" and not item.get("is_locked") and child["endpoint"].split(".")[0] == blueprint:
                    fallback_path = path[:2]
    return fallback_path
