"""Route group: daftar, bikin, detail, edit, hapus, anggota, link."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import login_required
from app.extensions import limiter
from app.schemas.group_schema import GroupForm
from app.schemas.selection_schema import GROUP_FIELD_LIST, read_group_selection
from app.security.access_policy import can_add_group_entry, is_group_owner
from app.services.access_entry_service import list_favorite_entry_id_set
from app.services.group_service import (
    accept_invitation,
    add_group_entry,
    can_remove_group_entry,
    create_group,
    count_visible_group_entries,
    decline_invitation,
    delete_group,
    get_group_entry,
    get_member_group,
    get_own_invitation,
    invite_member,
    leave_group,
    list_addable_entry,
    list_pending_invitation,
    list_user_group,
    count_active_member,
    list_viewer_candidate,
    search_visible_group_entry,
    remove_group_entry,
    remove_member,
    set_group_entry_viewers,
    set_member_can_add_entry,
    update_group,
)
from app.utils.exceptions import ValidationError
from app.utils.form_helper import flash_error_list, read_form_data
from app.utils.query_helper import parse_positive_int
from app.utils.request_helper import get_current_user
from app.utils.selection import build_selection_query_dict

groups_bp = Blueprint("groups", __name__, url_prefix="/groups")

GROUP_FIELD_NAME_LIST = ["name", "description"]


def get_group_or_404(user, group_id):
    """Bukan anggota aktif -> 404."""
    group = get_member_group(user, group_id)
    if group is None:
        abort(404)
    return group


def require_group_owner(user, group):
    """Anggota biasa -> 403."""
    if not is_group_owner(user, group):
        abort(403)


def render_group_form(form, page_title, cancel_url, screen_title):
    """Render form bikin/edit group. screen_title = judul layar (Create/Edit)."""
    return render_template(
        "pages/groups/form.html", form=form, page_title=page_title, cancel_url=cancel_url, screen_title=screen_title,
    )


@groups_bp.get("/")
@login_required
def index():
    """Daftar group + undangan yg nunggu."""
    user = get_current_user()
    group_list = list_user_group(user, read_group_selection(request.args))
    return render_template(
        "pages/groups/index.html",
        page_title="Groups",
        group_list=group_list,
        selection_field_list=GROUP_FIELD_LIST,
        selection_query_dict=build_selection_query_dict(request.args, GROUP_FIELD_LIST),
        # jumlah link yg boleh diliat (link terbatas buat orang lain ga ikut dihitung)
        visible_entry_count_dict=count_visible_group_entries(user, group_list),
        active_member_count_dict=count_active_member(group_list),
        invitation_list=list_pending_invitation(user),
    )


@groups_bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    """Bikin group baru."""
    form = GroupForm()
    if form.validate_on_submit():
        try:
            group = create_group(get_current_user(), read_form_data(form, GROUP_FIELD_NAME_LIST))
        except ValidationError as error:
            flash_error_list(error.error_list)
        else:
            flash(f'Group "{group.name}" created', "success")
            return redirect(url_for("groups.detail", group_id=group.id))
    return render_group_form(form, "Create Group", url_for("groups.index"), "Create Group")


@groups_bp.get("/<int:group_id>")
@login_required
def detail(group_id):
    """Detail group: link yg boleh diliat & anggota."""
    user = get_current_user()
    group = get_group_or_404(user, group_id)
    can_add_entry = can_add_group_entry(user, group)
    page = parse_positive_int(request.args.get("page")) or 1
    group_entry_pagination = search_visible_group_entry(user, group, page)
    return render_template(
        "pages/groups/detail.html",
        page_title="Group",
        group=group,
        group_entry_pagination=group_entry_pagination,
        # bintang favorit di depan judul link
        favorite_id_set=list_favorite_entry_id_set(user, [item.access_entry_id for item in group_entry_pagination.items]),
        can_add_entry=can_add_entry,
        addable_entry_list=list_addable_entry(user, group) if can_add_entry else [],
        can_remove_group_entry=can_remove_group_entry,
    )


@groups_bp.route("/<int:group_id>/edit", methods=["GET", "POST"])
@login_required
def edit(group_id):
    """Edit nama/deskripsi, cuma pemilik."""
    user = get_current_user()
    group = get_group_or_404(user, group_id)
    require_group_owner(user, group)
    form = GroupForm(obj=group)
    if form.validate_on_submit():
        try:
            update_group(user, group, read_form_data(form, GROUP_FIELD_NAME_LIST))
        except ValidationError as error:
            flash_error_list(error.error_list)
        else:
            flash("Group updated", "success")
            return redirect(url_for("groups.detail", group_id=group.id))
    return render_group_form(form, "Edit Group", url_for("groups.detail", group_id=group.id), f"Edit Group: {group.name}")


@groups_bp.post("/<int:group_id>/delete")
@login_required
def delete(group_id):
    """Hapus group, cuma pemilik."""
    user = get_current_user()
    group = get_group_or_404(user, group_id)
    require_group_owner(user, group)
    group_name = group.name
    delete_group(user, group)
    flash(f'Group "{group_name}" deleted', "success")
    return redirect(url_for("groups.index"))


@groups_bp.post("/<int:group_id>/members")
@login_required
@limiter.limit("20 per minute")
def invite(group_id):
    """Undang anggota lewat email."""
    user = get_current_user()
    group = get_group_or_404(user, group_id)
    require_group_owner(user, group)
    email = request.form.get("email", "")
    try:
        invite_member(user, group, email)
    except ValidationError as error:
        flash_error_list(error.error_list)
    else:
        flash(f"Invitation sent to {email.strip().lower()}", "success")
    return redirect(url_for("groups.detail", group_id=group.id))


@groups_bp.post("/<int:group_id>/members/<int:member_id>/remove")
@login_required
def remove_group_member(group_id, member_id):
    """Keluarin anggota / batalin undangan."""
    user = get_current_user()
    group = get_group_or_404(user, group_id)
    require_group_owner(user, group)
    try:
        remove_member(user, group, member_id)
    except ValidationError as error:
        flash_error_list(error.error_list)
    else:
        flash("Member removed", "success")
    return redirect(url_for("groups.detail", group_id=group.id))


@groups_bp.post("/<int:group_id>/members/<int:member_id>/permission")
@login_required
def update_member_permission(group_id, member_id):
    """Kasih / cabut izin anggota buat nambah link."""
    user = get_current_user()
    group = get_group_or_404(user, group_id)
    require_group_owner(user, group)
    can_add_entry = request.form.get("can_add_entry") == "1"
    try:
        member = set_member_can_add_entry(user, group, member_id, can_add_entry)
    except ValidationError as error:
        flash_error_list(error.error_list)
    else:
        status_text = "can now add data" if can_add_entry else "can now only view"
        flash(f"{member.user.full_name} {status_text}", "success")
    return redirect(url_for("groups.detail", group_id=group.id))


@groups_bp.post("/<int:group_id>/leave")
@login_required
def leave(group_id):
    """Keluar dari group."""
    user = get_current_user()
    group = get_group_or_404(user, group_id)
    try:
        leave_group(user, group)
    except ValidationError as error:
        flash_error_list(error.error_list)
        return redirect(url_for("groups.detail", group_id=group.id))
    flash("You have left the group", "info")
    return redirect(url_for("groups.index"))


@groups_bp.post("/invitations/<int:member_id>/accept")
@login_required
def accept(member_id):
    """Terima undangan."""
    user = get_current_user()
    invitation = get_own_invitation(user, member_id)
    if invitation is None:
        abort(404)
    accept_invitation(user, invitation)
    flash("Invitation accepted, welcome aboard!", "success")
    return redirect(url_for("groups.detail", group_id=invitation.group_id))


@groups_bp.post("/invitations/<int:member_id>/decline")
@login_required
def decline(member_id):
    """Tolak undangan."""
    user = get_current_user()
    invitation = get_own_invitation(user, member_id)
    if invitation is None:
        abort(404)
    decline_invitation(user, invitation)
    flash("Invitation declined", "info")
    return redirect(url_for("groups.index"))


@groups_bp.post("/<int:group_id>/entries")
@login_required
def add_entry(group_id):
    """Tambah link yg udah ada ke group."""
    user = get_current_user()
    group = get_group_or_404(user, group_id)
    try:
        add_group_entry(user, group, request.form.get("entry_id"))
    except ValidationError as error:
        flash_error_list(error.error_list)
    else:
        flash("Data added to the group", "success")
    return redirect(url_for("groups.detail", group_id=group.id))


@groups_bp.post("/<int:group_id>/entries/<int:group_entry_id>/remove")
@login_required
def remove_entry(group_id, group_entry_id):
    """Cabut link dari group."""
    user = get_current_user()
    group = get_group_or_404(user, group_id)
    try:
        remove_group_entry(user, group, group_entry_id)
    except ValidationError as error:
        flash_error_list(error.error_list)
    else:
        flash("Data removed from the group", "success")
    return redirect(url_for("groups.detail", group_id=group.id))


@groups_bp.route("/<int:group_id>/entries/<int:group_entry_id>/viewers", methods=["GET", "POST"])
@login_required
def entry_viewers(group_id, group_entry_id):
    """Atur siapa yg bisa liat link ini: semua anggota atau anggota tertentu."""
    user = get_current_user()
    group = get_group_or_404(user, group_id)
    require_group_owner(user, group)
    try:
        group_entry = get_group_entry(group, group_entry_id)
    except ValidationError:
        abort(404)
    if request.method == "POST":
        try:
            set_group_entry_viewers(
                user, group, group_entry.id,
                request.form.get("is_restricted") == "1", request.form.getlist("viewer_user_id"),
            )
        except ValidationError as error:
            flash_error_list(error.error_list)
        else:
            flash(f'Access settings for "{group_entry.access_entry.title}" saved', "success")
            return redirect(url_for("groups.detail", group_id=group.id))
    return render_template(
        "pages/groups/viewers.html",
        page_title="Data Access Settings",
        group=group,
        group_entry=group_entry,
        candidate_member_list=list_viewer_candidate(group),
        viewer_user_id_set={viewer.user_id for viewer in group_entry.viewer_list},
    )
