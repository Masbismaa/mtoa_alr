"""Isi dashboard, semua angka ngikut hak akses user."""

from app.extensions import db
from app.models import AccessEntry, AuditLog, User, UserFavorite
from app.security.access_policy import build_visible_entry_filter, is_admin
from app.services.access_entry_service import count_visible_entry_summary
from app.services.category_service import build_forum_row_list
from app.services.link_monitor_service import build_monitor_summary, get_monitor_run
from app.services.user_service import build_status_condition, build_user_summary
from app.services.group_service import (
    count_active_member,
    count_pending_invitation,
    count_visible_group_entries,
    list_user_group,
)
from app.utils.constants import (
    DASHBOARD_ATTENTION_LIMIT,
    DASHBOARD_RECENT_ACTIVITY_LIMIT,
    USER_STATUS_LOCKED,
    LINK_STATUS_DOWN,
    LINK_STATUS_UNKNOWN,
)
from app.utils.datetime_helper import to_local_time, utc_now

# ANGKA RINGKAS & YG PERLU DICEK

def count_visible_favorite(user):
    """Favorit yg link-nya masih boleh diliat."""
    return db.session.execute(
        db.select(db.func.count(UserFavorite.id))
        .join(AccessEntry, AccessEntry.id == UserFavorite.access_entry_id)
        .where(UserFavorite.user_id == user.id, build_visible_entry_filter(user))
    ).scalar()


def list_own_down_entry(user):
    """Link milik user yg hasil cek terakhirnya Down: yg paling perlu dibenerin pemiliknya."""
    return db.session.execute(
        db.select(AccessEntry)
        .where(AccessEntry.user_id == user.id, AccessEntry.status == LINK_STATUS_DOWN)
        .order_by(AccessEntry.status_checked_at.desc(), AccessEntry.id.desc())
        .limit(DASHBOARD_ATTENTION_LIMIT)
    ).scalars().all()


def list_recent_own_activity(user):
    """Aktivitas terakhir user sendiri (dari audit log)."""
    return db.session.execute(
        db.select(AuditLog)
        .where(AuditLog.user_id == user.id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(DASHBOARD_RECENT_ACTIVITY_LIMIT)
    ).scalars().all()


# TAMPILAN PER PERAN

def build_admin_panel():
    """Ringkasan sistem buat admin: akun, hasil cek link, antrean monitoring, akun yg lagi kekunci."""
    monitor_run = get_monitor_run()
    return {
        "user_summary": build_user_summary(),
        "monitor_summary": build_monitor_summary(),
        "monitor_state": monitor_run.state if monitor_run else "idle",
        "locked_user_list": db.session.execute(
            db.select(User).where(build_status_condition(USER_STATUS_LOCKED))
            .order_by(User.locked_until.desc()).limit(DASHBOARD_ATTENTION_LIMIT)
        ).scalars().all(),
    }


def build_dashboard_dict(user):
    """Semua data yg dibutuhin halaman dashboard dalam satu dict."""
    local_hour = to_local_time(utc_now()).hour
    greeting = "Good morning" if 5 <= local_hour < 12 else "Good afternoon" if 12 <= local_hour < 17 else "Good evening"
    summary_dict = count_visible_entry_summary(user)
    group_list = list_user_group(user)
    is_viewer_admin = is_admin(user)
    return {
        "greeting": greeting,
        "access_kind": "admin" if is_viewer_admin else "standard",
        "admin_panel": build_admin_panel() if is_viewer_admin else None,
        "summary": summary_dict,
        "own_count": summary_dict["own"],
        "favorite_count": count_visible_favorite(user),
        "down_count": summary_dict["status"].get(LINK_STATUS_DOWN, 0),
        "unknown_count": summary_dict["status"].get(LINK_STATUS_UNKNOWN, 0),
        "own_down_entry_list": list_own_down_entry(user),
        "group_list": group_list,
        "group_entry_count_dict": count_visible_group_entries(user, group_list),
        "active_member_count_dict": count_active_member(group_list),
        "invitation_count": count_pending_invitation(user),
        "forum_row_list": build_forum_row_list(user),
        "recent_activity_list": list_recent_own_activity(user),
    }
