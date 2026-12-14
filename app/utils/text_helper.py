"""Helper olah teks yg dipake di banyak tempat."""
from app.utils.constants import (
    AUDIT_ACTION_LABEL_DICT,
    AUDIT_ENTITY_LABEL_DICT,
    LINK_STATUS_LABEL_DICT,
    ROLE_LABEL_DICT,
    USER_STATUS_LABEL_DICT,
)

def normalize_email(value):
    """Rapihin email: hapus spasi di ujung + huruf kecil semua."""
    return (value or "").strip().lower()

def complete_email(value, domain):
    """Isian email tanpa '@' dilengkapi domain kantor (budi -> budi@spindo.com). Yg udah ada '@' dibiarin."""
    clean_value = normalize_email(value)
    if clean_value and "@" not in clean_value:
        return f"{clean_value}@{domain.lower()}"
    return clean_value

def mask_email(email):
    """Samarin email buat ditampilin, misal user.login@spindo.com -> us********@spindo.com."""
    local_part, _, domain = email.partition("@")
    visible_text = local_part[:2]
    # minimal 1 bintang biar tetep keliatan disamarin
    hidden_count = max(len(local_part) - len(visible_text), 1)
    return f"{visible_text}{'*' * hidden_count}@{domain}"

def get_initials(full_name, max_letter_count=3):
    """Ambil huruf depan nama buat avatar (maks 3), misal 'Mochammad Bisma Prasetya' -> 'MBP'."""
    word_list = [word for word in (full_name or "").split() if word]
    if not word_list:
        return "?"
    return "".join(word[0] for word in word_list[:max_letter_count]).upper()

def get_role_label(role):
    """Ubah kode role jadi label yg enak dibaca, misal 'user_entry' -> 'User Entry'."""
    return ROLE_LABEL_DICT.get(role, role)


def get_link_status_label(status):
    """Ubah kode status link jadi label, misal 'unknown' -> 'Not checked'."""
    return LINK_STATUS_LABEL_DICT.get(status, status)

def format_file_size(size_bytes):
    if size_bytes is None:
        return "-"
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes/1024:.1f} KB"
    return f"{size_bytes/(1024*1024):.1f} MB"

def get_audit_action_label(action):
    """Ubah kode aksi audit jadi label, misal 'login_failed' -> 'Login Gagal'."""
    return AUDIT_ACTION_LABEL_DICT.get(action, action)

def get_audit_entity_label(entity_type):
    """Ubah nama tabel di audit log jadi label, misal 'access_entries' -> 'Link'."""
    return AUDIT_ENTITY_LABEL_DICT.get(entity_type, entity_type)

def get_audit_target_name(audit_log):
    """Nama yg diubah di satu catatan audit (judul data, nama group/folder, nama akun), kosong kalau ga kecatat."""
    data_dict = audit_log.new_data or audit_log.old_data or {}
    for key in ("title", "name", "full_name", "path", "email"):
        if isinstance(data_dict.get(key), str) and data_dict[key].strip():
            return data_dict[key]
    return ""

def get_user_status_label(status):
    # ubah code status akun jdi label contoh "active" -> "Active"
    return USER_STATUS_LABEL_DICT.get(status, status)