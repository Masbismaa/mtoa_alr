"""Logika CRUD Access Entry. Route tinggal manggil fungsi di sini."""
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, selectinload, undefer

from app.extensions import db
from app.models import AccessEntry, AccessEntryField, Category, GroupEntry, User, UserFavorite
from app.security.access_policy import (
    build_shareable_entry_filter, build_visible_entry_filter, can_edit_entry, is_admin, is_entry_owner,
)
from app.services.attachment_service import (
    pick_entry_attachment_list,
    prepare_upload_list,
    enforce_upload_quota,
    enforce_entry_attachment_limit,
    remove_file_path_list,
    remove_stored_file_list,
    store_prepared_attachment_list,
)
from app.services.audit_service import log_audit
from app.services.category_service import (
    build_category_label,
    get_category,
    is_category_usable,
    is_category_visible,
    is_public_category,
    list_scope_category_id,
    list_usable_category,
)
from app.utils.constants import (
    AUDIT_ACTION_CREATE,
    AUDIT_ACTION_DELETE,
    AUDIT_ACTION_UPDATE,
    CATEGORY_SPECIFIC_FIELD_LIST,
    CUSTOM_FIELD_MAX_COUNT,
    MAX_ACCESS_NOTE_LENGTH,
    MAX_FIELD_LABEL_LENGTH,
    MAX_RICH_TEXT_LENGTH,
    MAX_TITLE_LENGTH,
    MAX_USERNAME_LENGTH,
    TYPE_DESCRIPTION_DICT,
    TYPE_FIELD_RULE_DICT,
    TYPE_LIST,
    VISIBILITY_PRIVATE,
    VISIBILITY_PUBLIC,
    PER_PAGE,
    MAX_SEARCH_KEYWORD_LENGTH,
    EXPORT_MAX_ROW_COUNT,
    LINK_STATUS_UNKNOWN,
)
from app.utils.data_table import build_order_list
from app.utils.exceptions import PermissionDeniedError, ValidationError, build_error
from app.utils.sanitizer import get_plain_text, sanitize_rich_text, sanitize_text
from app.utils.url_helper import normalize_address, normalize_url, parse_port
from app.utils.query_helper import build_keyword_filter
from app.utils.selection import apply_condition_list, build_date_range_filter, build_text_selection_filter

AUDIT_ENTITY_TYPE = "access_entries"

# relasi yg disentuh audit & cascade hapus: diambil sekaligus biar hapus banyak link ga 1 query per link
DELETE_LOAD_OPTION_LIST = [
    selectinload(AccessEntry.custom_field_list),
    selectinload(AccessEntry.attachment_list),
    selectinload(AccessEntry.group_entry_list).selectinload(GroupEntry.viewer_list),
    selectinload(AccessEntry.favorite_list),
]

# kolom yg langsung disalin dari data bersih ke model
ENTRY_COLUMN_FIELD_LIST = ["category_id", "entry_type", "title", "url", "address", "port", "username", "description", "visibility"]

# fungsi validasi tiap field khusus type
FIELD_NORMALIZER_DICT = {"url": normalize_url, "address": normalize_address, "port": parse_port}

# TYPE & FOLDER
def get_type_rule(entry_type):
    """Aturan field form ngikut type link."""
    return TYPE_FIELD_RULE_DICT[entry_type]

def build_type_option_list():
    """Data dropdown type + aturan field-nya (dipake JS form)."""
    return [
        {
            "name": entry_type,
            "description": TYPE_DESCRIPTION_DICT[entry_type],
            "field_list": ",".join(rule["field_list"]),
            "required_field_list": ",".join(rule["required_field_list"]),
            "has_custom_field": "true" if rule["has_custom_field"] else "false",
            "has_access_field": "true" if rule["has_access_field"] else "false",
        }
        for entry_type, rule in ((entry_type, get_type_rule(entry_type)) for entry_type in TYPE_LIST)
    ]

def list_active_category_option(user):
    """Pilihan kategori aktif buat isian Kriteria Pencarian Daftar Link: [(id, label lengkap)]."""
    return [(category.id, build_category_label(category)) for category in list_usable_category(user)]

def get_form_category_list(user, current_category=None):
    """Pilihan kategori di form; pas edit kategori lama tetep ikut."""
    category_list = list(list_usable_category(user))
    if current_category is not None and current_category not in category_list:
        category_list.append(current_category)
    return category_list

def get_category_from_id(user, raw_category_id, current_category_id=None):
    """Kategori dari id, None kalau ga valid atau ga boleh dipake."""
    try:
        category_id = int(raw_category_id)
    except (TypeError, ValueError):
        return None
    category = db.session.get(Category, category_id)
    if category is None:
        return None
    if category.id != current_category_id and not (is_category_usable(category) and is_category_visible(user, category)):
        return None
    return category

def build_category_option_list(category_list):
    """Data dropdown folder (dipake JS buat dropdown bertingkat)."""
    return [
        {
            "id": category.id,
            "name": build_category_label(category),
            # buat dropdown bertingkat (entry_form.js): induk + nama tanpa jalur
            "parent_id": category.parent_id or "",
            "short_name": category.name,
        }
        for category in category_list
    ]

# VALIDASI
def validate_entry_data(user, data_dict, current_category_id=None):
    """Cek & bersihin data utama. Return (clean_dict, error_list). Folder boleh kosong."""
    category = None
    if data_dict.get("category_id") not in (None, ""):
        category = get_category_from_id(user, data_dict.get("category_id"), current_category_id)
        if category is None:
            return {}, [build_error("category_id", "Invalid folder")]
    entry_type = data_dict.get("entry_type")
    if entry_type not in TYPE_LIST:
        return {}, [build_error("entry_type", "Choose a type")]

    rule = get_type_rule(entry_type)
    error_list = []
    # ga dipilih user: link di folder Public keliatan semua akun
    clean_dict = {
        "category_id": category.id if category is not None else None,
        "entry_type": entry_type,
        "visibility": VISIBILITY_PUBLIC if is_public_category(category) else VISIBILITY_PRIVATE,
    }

    clean_dict["title"] = sanitize_text(data_dict.get("title"), max_length=MAX_TITLE_LENGTH)
    if not clean_dict["title"]:
        error_list.append(build_error("title", "Title is required"))

    # field yg ga dipake type ini dikosongin
    for field_name in CATEGORY_SPECIFIC_FIELD_LIST:
        clean_dict[field_name] = None
        if field_name not in rule["field_list"]:
            continue
        raw_value = data_dict.get(field_name)
        is_empty = raw_value is None or str(raw_value).strip() == ""
        if is_empty and field_name not in rule["required_field_list"]:
            continue
        try:
            clean_dict[field_name] = FIELD_NORMALIZER_DICT[field_name](raw_value)
        except ValueError as error:
            error_list.append(build_error(field_name, str(error)))

    # username & access note cuma dipake type yg punya petunjuk akses (General ngga)
    clean_dict["username"] = None
    clean_dict["access_note"] = None
    if rule["has_access_field"]:
        clean_dict["username"] = sanitize_text(data_dict.get("username"), max_length=MAX_USERNAME_LENGTH) or None
        raw_access_note = data_dict.get("access_note") or ""
        if len(raw_access_note) > MAX_ACCESS_NOTE_LENGTH:
            error_list.append(build_error("access_note", f"Access note can be at most {MAX_ACCESS_NOTE_LENGTH} characters"))
        # ga di-sanitize biar teksnya utuh; aman karena Jinja auto-escape pas ditampilin
        clean_dict["access_note"] = raw_access_note if raw_access_note.strip() else None

    clean_dict["description"] = sanitize_text(data_dict.get("description")) or None
    return clean_dict, error_list

def validate_custom_field_list(entry_type, custom_field_pair_list):
    """Cek field tambahan (khusus type General). Return (clean_list, error_list)."""
    rule = get_type_rule(entry_type)
    if not rule["has_custom_field"]:
        return [], []

    pair_list = list(custom_field_pair_list or [])
    if len(pair_list) > CUSTOM_FIELD_MAX_COUNT:
        return [], [build_error("custom_field", f"Up to {CUSTOM_FIELD_MAX_COUNT} additional fields")]

    clean_list = []
    error_list = []
    for field_number, (raw_label, raw_content) in enumerate(pair_list, start=1):
        clean_label = sanitize_text(raw_label, max_length=MAX_FIELD_LABEL_LENGTH)
        clean_content = sanitize_rich_text(raw_content)

        if not clean_label:
            error_list.append(build_error("custom_field", f"Title of field {field_number} is required"))
        if len(raw_content or "") > MAX_RICH_TEXT_LENGTH:
            error_list.append(build_error("custom_field", f"Content of field {field_number} is too long"))
        elif not get_plain_text(clean_content):
            error_list.append(build_error("custom_field", f"Content of field {field_number} is required"))

        clean_list.append({"field_label": clean_label, "field_content": clean_content, "sort_order": field_number})
    return clean_list, error_list

DUPLICATE_TITLE_MESSAGE = "Title already used by other data in this folder"

def build_same_folder_filter(category_id_set):
    """Link di salah satu folder ini; None = link tanpa folder."""
    condition_list = [AccessEntry.category_id.in_(category_id_set - {None})]
    if None in category_id_set:
        condition_list.append(AccessEntry.category_id.is_(None))
    return db.or_(*condition_list)

def find_duplicate_entry(owner, clean_dict, exclude_entry_id=None, group_id=None):
    """Cari link lain dgn Title sama di folder yg sama (data pemilik + Public), atau di group yg sama
    kalau datanya milik group. URL/Address boleh sama."""
    # judul ga bedain huruf besar/kecil: "Portal HR" = "portal hr"
    same_title = db.func.lower(AccessEntry.title) == clean_dict["title"].lower()
    if group_id is not None:
        # data milik group cuma dibandingin sama data group itu: group lain / data pribadi boleh judul sama
        query = db.select(AccessEntry).where(AccessEntry.group_id == group_id, same_title)
    else:
        query = db.select(AccessEntry).where(
            # private orang lain (walau keliatan admin / dibagi lewat group) ga ikut: judul private per user
            build_shareable_entry_filter(owner), build_same_folder_filter({clean_dict["category_id"]}),
            AccessEntry.group_id.is_(None), same_title,
        )
    if exclude_entry_id is not None:
        query = query.where(AccessEntry.id != exclude_entry_id)
    return db.session.execute(query.limit(1)).scalar_one_or_none()

def find_duplicate_entry_dict(user, clean_dict_list):
    """Cek Title dobel semua baris import (per folder) dalam 1 query: {index baris: pesan}."""
    if not clean_dict_list:
        return {}
    found_set = set(db.session.execute(
        db.select(AccessEntry.category_id, db.func.lower(AccessEntry.title)).where(
            build_shareable_entry_filter(user), AccessEntry.group_id.is_(None),
            build_same_folder_filter({clean_dict["category_id"] for clean_dict in clean_dict_list}),
            db.func.lower(AccessEntry.title).in_({clean_dict["title"].lower() for clean_dict in clean_dict_list}),
        )
    ).tuples())
    return {
        index: DUPLICATE_TITLE_MESSAGE for index, clean_dict in enumerate(clean_dict_list)
        if (clean_dict["category_id"], clean_dict["title"].lower()) in found_set
    }

def prepare_entry_data(user, data_dict, custom_field_pair_list, upload_file_list=None,
                       existing_attachment_count=0, exclude_entry_id=None, current_category_id=None, check_duplicate=True,
                       owner=None, group_id=None):
    """Semua validasi create & update: (clean_dict, custom_list, upload_list). owner = pemilik link (default user)."""
    clean_dict, error_list = validate_entry_data(user, data_dict, current_category_id)
    # naruh link di folder Public cuma admin; link Public lama punya user biasa boleh tetep di foldernya
    if (clean_dict.get("visibility") == VISIBILITY_PUBLIC and not is_admin(user)
            and clean_dict["category_id"] != current_category_id):
        error_list.append(build_error("category_id", "Only admins can put data in the Public folder"))

    clean_custom_field_list = []
    if clean_dict:
        clean_custom_field_list, custom_error_list = validate_custom_field_list(clean_dict["entry_type"], custom_field_pair_list)
        error_list.extend(custom_error_list)

    # lampiran dicek sekalian biar semua error keluar barengan
    prepared_upload_list, upload_error_list = prepare_upload_list(upload_file_list, existing_attachment_count)
    error_list.extend(upload_error_list)

    # cek duplikat kalau yg lain udah beres aja (hemat query)
    if check_duplicate and not error_list:
        if find_duplicate_entry(owner or user, clean_dict, exclude_entry_id, group_id) is not None:
            error_list.append(build_error("title", DUPLICATE_TITLE_MESSAGE))

    if error_list:
        raise ValidationError(error_list)
    enforce_upload_quota(user, prepared_upload_list)
    return clean_dict, clean_custom_field_list, prepared_upload_list


# SIMPAN
def apply_entry_data(entry, clean_dict, clean_custom_field_list):
    """Salin data bersih ke entry (field tambahan diganti semua)."""
    for field_name in ENTRY_COLUMN_FIELD_LIST:
        setattr(entry, field_name, clean_dict[field_name])
    entry.access_note = clean_dict["access_note"] or None
    entry.custom_field_list = [AccessEntryField(**field_dict) for field_dict in clean_custom_field_list]

def build_entry_audit_dict(entry):
    """Data buat audit log."""
    return {
        "title": entry.title,
        "category_id": entry.category_id,
        "entry_type": entry.entry_type,
        "url": entry.url,
        "address": entry.address,
        "port": entry.port,
        "username": entry.username,
        "access_note": entry.access_note,
        "description": entry.description,
        "visibility": entry.visibility,
        "is_archived": entry.is_archived,
        "custom_field_label_list": [field.field_label for field in entry.custom_field_list],
        "attachment_name_list": [attachment.original_filename for attachment in entry.attachment_list],
    }

def save_entry_change(user, entry, prepared_upload_list, action, old_data_dict=None):
    """Tulis lampiran + catat audit + commit. Kalau gagal, file yg udah ketulis dihapus lagi."""
    written_path_list = []
    try:
        # flush dulu biar entry.id keisi
        db.session.flush()
        written_path_list = store_prepared_attachment_list(entry, user, prepared_upload_list)
        log_audit(
            action, AUDIT_ENTITY_TYPE, entity_id=entry.id,
            old_data_dict=old_data_dict, new_data_dict=build_entry_audit_dict(entry), user=user,
        )
        db.session.commit()
    except Exception:
        db.session.rollback()
        remove_file_path_list(written_path_list)
        raise

def create_access_entry(user, data_dict, custom_field_pair_list=None, upload_file_list=None, home_group=None):
    """Bikin data link baru (+ lampiran kalau ada). home_group = dibuat lewat group: disimpen di group itu, tanpa folder."""
    if home_group is not None:
        data_dict = {**data_dict, "category_id": ""}
    clean_dict, clean_custom_field_list, prepared_upload_list = prepare_entry_data(
        user, data_dict, custom_field_pair_list, upload_file_list,
        group_id=home_group.id if home_group is not None else None,
    )

    entry = AccessEntry(user_id=user.id, group_id=home_group.id if home_group is not None else None)
    apply_entry_data(entry, clean_dict, clean_custom_field_list)
    db.session.add(entry)
    save_entry_change(user, entry, prepared_upload_list, AUDIT_ACTION_CREATE)
    return entry

def update_access_entry(user, entry, data_dict, custom_field_pair_list=None,
                        upload_file_list=None, delete_attachment_id_list=None):
    """Ubah data link, bisa sekalian nambah & hapus lampiran."""
    if not can_edit_entry(user, entry):
        raise PermissionDeniedError("You don't have access to change this data")

    # lampiran yg mau dihapus (cuma yg emang punya entry ini)
    delete_attachment_list = pick_entry_attachment_list(entry, delete_attachment_id_list)
    existing_attachment_count = len(entry.attachment_list) - len(delete_attachment_list)
    # data milik group tetep di group-nya, ga bisa dipindah ke folder
    if entry.group_id is not None:
        data_dict = {**data_dict, "category_id": ""}

    clean_dict, clean_custom_field_list, prepared_upload_list = prepare_entry_data(
        user, data_dict, custom_field_pair_list, upload_file_list,
        existing_attachment_count=existing_attachment_count, exclude_entry_id=entry.id,
        current_category_id=entry.category_id, owner=entry.owner, group_id=entry.group_id,
    )
    # dicek ulang setelah link dikunci (upload barengan ke link yg sama ga boleh lewat batas)
    enforce_entry_attachment_limit(entry, prepared_upload_list, [attachment.id for attachment in delete_attachment_list])
    # keluar-masuk folder Public (= ganti siapa yg bisa liat) cuma boleh pemiliknya
    if not is_entry_owner(user, entry) and clean_dict["visibility"] != entry.visibility:
        raise ValidationError([build_error("category_id", "Only the owner can move this data in or out of the Public folder")])

    old_data_dict = build_entry_audit_dict(entry)
    old_target = (entry.url, entry.address, entry.port)
    apply_entry_data(entry, clean_dict, clean_custom_field_list)
    # alamat yg dicek berubah -> status lama udah ga berlaku buat alamat baru, balik ke "belum dicek"
    if (entry.url, entry.address, entry.port) != old_target:
        entry.status = LINK_STATUS_UNKNOWN
        entry.status_note = None
        entry.status_checked_at = None

    removed_filename_list = [attachment.stored_filename for attachment in delete_attachment_list]
    for attachment in delete_attachment_list:
        entry.attachment_list.remove(attachment)

    save_entry_change(user, entry, prepared_upload_list, AUDIT_ACTION_UPDATE, old_data_dict)
    # file lama baru dihapus setelah DB aman
    remove_stored_file_list(removed_filename_list)
    return entry

def delete_access_entry(user, entry):
    """Hapus data link + field tambahan + lampiran (DB & file)."""
    if not can_edit_entry(user, entry):
        raise PermissionDeniedError("You don't have access to delete this data")

    old_data_dict = build_entry_audit_dict(entry)
    stored_filename_list = [attachment.stored_filename for attachment in entry.attachment_list]
    entry_id = entry.id

    db.session.delete(entry)
    log_audit(AUDIT_ACTION_DELETE, AUDIT_ENTITY_TYPE, entity_id=entry_id, old_data_dict=old_data_dict, user=user)
    db.session.commit()
    remove_stored_file_list(stored_filename_list)

def delete_access_entry_list(user, entry_id_list):
    """Hapus banyak link yg boleh dihapus user, 1 transaksi. Return jumlahnya."""
    entry_list = db.session.execute(
        db.select(AccessEntry)
        .options(*DELETE_LOAD_OPTION_LIST)
        .where(AccessEntry.id.in_(entry_id_list), build_visible_entry_filter(user))
    ).scalars().all()
    stored_filename_list = []
    deleted_count = 0
    for entry in entry_list:
        if not can_edit_entry(user, entry):
            continue
        stored_filename_list.extend(attachment.stored_filename for attachment in entry.attachment_list)
        log_audit(AUDIT_ACTION_DELETE, AUDIT_ENTITY_TYPE, entity_id=entry.id, old_data_dict=build_entry_audit_dict(entry), user=user)
        db.session.delete(entry)
        deleted_count += 1
    db.session.commit()
    remove_stored_file_list(stored_filename_list)
    return deleted_count

def move_entry_list(user, entry_id_list, raw_category_id):
    """Pindahin banyak data ke satu folder ('' = tanpa folder), 1 transaksi.
    Return (jumlah dipindah, [{"title", "reason"}] yg dilewati, folder tujuan)."""
    category = None
    if raw_category_id not in (None, ""):
        category = get_category_from_id(user, raw_category_id)
        if category is None:
            raise ValidationError([build_error("category_id", "Invalid folder")])
    target_category_id = category.id if category is not None else None
    target_visibility = VISIBILITY_PUBLIC if is_public_category(category) else VISIBILITY_PRIVATE
    if target_visibility == VISIBILITY_PUBLIC and not is_admin(user):
        raise ValidationError([build_error("category_id", "Only admins can put data in the Public folder")])

    entry_list = db.session.execute(
        db.select(AccessEntry)
        .options(selectinload(AccessEntry.custom_field_list), selectinload(AccessEntry.attachment_list))
        .where(AccessEntry.id.in_(entry_id_list), build_visible_entry_filter(user))
        .order_by(AccessEntry.title)
    ).scalars().all()
    moved_count = 0
    skipped_list = []
    for entry in entry_list:
        # aturannya sama kayak ganti folder lewat form edit (update_access_entry)
        if not can_edit_entry(user, entry):
            reason = "You don't have access to change this data"
        elif entry.group_id is not None:
            reason = "Group data stays in its group"
        elif entry.category_id == target_category_id:
            reason = "Already in this folder"
        elif entry.visibility != target_visibility and not is_entry_owner(user, entry):
            reason = "Only the owner can move this data in or out of the Public folder"
        # autoflush: data yg barusan dipindah di loop ini ikut kecek, jadi 2 judul sama ga bisa masuk barengan
        elif find_duplicate_entry(entry.owner, {"title": entry.title, "category_id": target_category_id},
                                  exclude_entry_id=entry.id) is not None:
            reason = DUPLICATE_TITLE_MESSAGE
        else:
            reason = None
        if reason:
            skipped_list.append({"title": entry.title, "reason": reason})
            continue
        old_data_dict = build_entry_audit_dict(entry)
        entry.category_id = target_category_id
        entry.visibility = target_visibility
        log_audit(AUDIT_ACTION_UPDATE, AUDIT_ENTITY_TYPE, entity_id=entry.id,
                  old_data_dict=old_data_dict, new_data_dict=build_entry_audit_dict(entry), user=user)
        moved_count += 1
    db.session.commit()
    return moved_count, skipped_list, category

def delete_private_entry_list(actor, owner):
    """Hapus link Private owner (hapus akun), belum commit. Return (jumlah, nama file lampiran)."""
    entry_list = db.session.execute(
        db.select(AccessEntry).options(*DELETE_LOAD_OPTION_LIST)
        .where(AccessEntry.user_id == owner.id, AccessEntry.visibility == VISIBILITY_PRIVATE)
    ).scalars().all()
    stored_filename_list = []
    for entry in entry_list:
        stored_filename_list.extend(attachment.stored_filename for attachment in entry.attachment_list)
        log_audit(AUDIT_ACTION_DELETE, AUDIT_ENTITY_TYPE, entity_id=entry.id, old_data_dict=build_entry_audit_dict(entry), user=actor)
        db.session.delete(entry)
    return len(entry_list), stored_filename_list

def count_owned_entry(owner, visibility):
    """Jumlah link punya owner dgn visibilitas tertentu."""
    return db.session.scalar(
        db.select(db.func.count(AccessEntry.id)).where(AccessEntry.user_id == owner.id, AccessEntry.visibility == visibility)
    )

# AMBIL DATA
def get_visible_entry(user, entry_id):
    """Satu data kalau boleh diliat, None kalau nggak (dua-duanya jadi 404)."""
    return db.session.execute(
        db.select(AccessEntry)
        .options(
            joinedload(AccessEntry.category),
            joinedload(AccessEntry.home_group),
            joinedload(AccessEntry.owner),
            selectinload(AccessEntry.custom_field_list),
            selectinload(AccessEntry.attachment_list),
        )
        .where(AccessEntry.id == entry_id, build_visible_entry_filter(user))
    ).scalar_one_or_none()

def apply_entry_selection(user, query, selection, is_include_sub=True):
    """Tempel kriteria Select Screen ke query link."""
    owner_condition = build_text_selection_filter([User.full_name, User.email], selection["owner"])
    category_id_list = selection["category_id_list"]
    return apply_condition_list(query, [
        build_text_selection_filter([AccessEntry.title], selection["title"]),
        build_text_selection_filter([AccessEntry.url, AccessEntry.address], selection["access"]),
        AccessEntry.user_id.in_(db.select(User.id).where(owner_condition)) if owner_condition is not None else None,
        AccessEntry.category_id.in_(list_scope_category_id(user, category_id_list, is_include_sub)) if category_id_list else None,
        AccessEntry.entry_type.in_(selection["type_list"]) if selection["type_list"] else None,
        AccessEntry.status.in_(selection["status_list"]) if selection["status_list"] else None,
        build_date_range_filter(AccessEntry.created_at, *selection["created_range"]),
    ])

# kolom yg bisa diurutin di tabel Daftar Link (kunci = key kolom di table_schema). Teks dibandingin huruf kecil
ENTRY_SORT_COLUMN_DICT = {
    "title": db.func.lower(AccessEntry.title),
    "category": db.select(db.func.lower(Category.name)).where(Category.id == AccessEntry.category_id).scalar_subquery(),
    "entry_type": AccessEntry.entry_type,
    "access": db.func.lower(db.func.coalesce(db.func.nullif(AccessEntry.url, ""), AccessEntry.address)),
    "status": AccessEntry.status,
    "owner": db.select(db.func.lower(User.full_name)).where(User.id == AccessEntry.user_id).scalar_subquery(),
    "created": AccessEntry.created_at,
}

def build_visible_entry_query(user, keyword=None, category_id=None, is_include_sub=True, selection=None,
                              sort=None):
    """Query link yg boleh diliat user + filter + urutan (tabel & export)."""
    query = (
        db.select(AccessEntry)
        .options(
            joinedload(AccessEntry.category),
            joinedload(AccessEntry.home_group),
            joinedload(AccessEntry.owner),
            undefer(AccessEntry.attachment_count),
        )
        .where(build_visible_entry_filter(user))
    )
    clean_keyword = sanitize_text(keyword, max_length=MAX_SEARCH_KEYWORD_LENGTH)
    if clean_keyword:
        search_column_list = [AccessEntry.title, AccessEntry.url, AccessEntry.address, AccessEntry.description]
        query = query.where(build_keyword_filter(search_column_list, clean_keyword))
    if category_id:
        query = query.where(AccessEntry.category_id.in_(list_scope_category_id(user, [category_id], is_include_sub)))
    if selection:
        query = apply_entry_selection(user, query, selection, is_include_sub)
        if selection.get("is_favorite_only"):
            query = query.where(AccessEntry.id.in_(
                db.select(UserFavorite.access_entry_id).where(UserFavorite.user_id == user.id)
            ))
    default_order_list = [AccessEntry.updated_at.desc(), AccessEntry.id.desc()]
    # link yg diarsip selalu di bawah, urutan pilihan user berlaku di masing-masing bagian
    return query.order_by(
        AccessEntry.is_archived.asc(),
        *build_order_list(sort, ENTRY_SORT_COLUMN_DICT, default_order_list, AccessEntry.id),
    )

def search_visible_entries(user, keyword=None, category_id=None, page=1, per_page=PER_PAGE,
                           is_include_sub=True, selection=None, sort=None):
    """Cari data yg boleh diliat user, hasilnya per halaman. Filter kategori ikut ngambil isi sub-nya."""
    query = build_visible_entry_query(user, keyword, category_id, is_include_sub, selection, sort)
    return db.paginate(query, page=page, per_page=per_page, error_out=False)

def list_visible_entries_for_export(user, keyword=None, category_id=None, max_count=EXPORT_MAX_ROW_COUNT,
                                    selection=None, sort=None):
    """Link hasil filter buat export, dibatesin. Return (entry_list, is_truncated)."""
    query = build_visible_entry_query(user, keyword, category_id, selection=selection, sort=sort).limit(max_count + 1)
    entry_list = db.session.execute(query).unique().scalars().all()
    return entry_list[:max_count], len(entry_list) > max_count

def count_visible_entry_summary(user):
    """Jumlah data yg boleh dilihat per visibilitas, per status cek, & punya sendiri, dalam 1 query."""
    row_list = db.session.execute(
        db.select(
            AccessEntry.visibility, AccessEntry.status, db.func.count(AccessEntry.id),
            db.func.sum(db.case((AccessEntry.user_id == user.id, 1), else_=0)),
        )
        .where(build_visible_entry_filter(user))
        .group_by(AccessEntry.visibility, AccessEntry.status)
    ).all()
    summary_dict = {"total": 0, "public": 0, "private": 0, "own": 0, "status": {}}
    for visibility, status, count, own_count in row_list:
        summary_dict["total"] += count
        summary_dict["own"] += own_count or 0
        if visibility in (VISIBILITY_PUBLIC, VISIBILITY_PRIVATE):
            summary_dict[visibility] += count
        summary_dict["status"][status] = summary_dict["status"].get(status, 0) + count
    return summary_dict

def is_favorite_entry(user, entry):
    return db.session.execute(
        db.select(UserFavorite.id).filter_by(user_id=user.id, access_entry_id=entry.id)
    ).first() is not None

def list_favorite_entry_id_set(user, entry_id_list):
    """Id link favorit user ini di antara entry_id_list (bintang di tabel, 1 query sekaligus)."""
    if not entry_id_list:
        return set()
    return set(db.session.execute(
        db.select(UserFavorite.access_entry_id)
        .where(UserFavorite.user_id == user.id, UserFavorite.access_entry_id.in_(entry_id_list))
    ).scalars())

def list_visible_favorite_entry(user, limit):
    """Link favorit yg masih boleh diliat, urut judul (folder Favorites di Home)."""
    return db.session.execute(
        db.select(AccessEntry)
        .join(UserFavorite, UserFavorite.access_entry_id == AccessEntry.id)
        .where(UserFavorite.user_id == user.id, build_visible_entry_filter(user))
        .order_by(AccessEntry.title, AccessEntry.id)
        .limit(limit)
    ).scalars().all()

def toggle_favorite(user, entry):
    """Tandain / lepas favorit. Return True kalau sekarang favorit."""
    favorite = db.session.execute(
        db.select(UserFavorite).filter_by(user_id=user.id, access_entry_id=entry.id)
    ).scalar_one_or_none()
    if favorite is not None:
        db.session.delete(favorite)
        db.session.commit()
        return False
    db.session.add(UserFavorite(user_id=user.id, access_entry_id=entry.id))
    try:
        db.session.commit()
    except IntegrityError:
        # klik dobel barengan: yg satu udah nyimpen duluan, hasilnya tetep favorit
        db.session.rollback()
    return True

def toggle_archive(user, entry):
    """Pindahin link ke arsip / balikin lagi (yg boleh edit aja). Return True kalau sekarang diarsip."""
    if not can_edit_entry(user, entry):
        raise PermissionDeniedError("You don't have access to change this data")
    old_data_dict = build_entry_audit_dict(entry)
    entry.is_archived = not entry.is_archived
    log_audit(
        AUDIT_ACTION_UPDATE, AUDIT_ENTITY_TYPE, entity_id=entry.id,
        old_data_dict=old_data_dict, new_data_dict=build_entry_audit_dict(entry), user=user,
    )
    db.session.commit()
    return entry.is_archived
