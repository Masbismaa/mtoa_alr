"""Halaman kategori: jelajah ala forum + kelola kategori, semua user (sub-kategori pribadi masing-masing)."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import login_required
from app.extensions import limiter
from app.schemas.category_schema import CategoryForm
from app.security.role_guard import api_login_required
from app.services.category_service import (
    build_category_label,
    build_forum_row_list,
    can_add_sub_category,
    can_manage_category,
    create_category,
    create_sub_category,
    delete_category,
    get_category,
    get_category_path_list,
    get_public_category,
    has_active_child_category,
    is_category_usable,
    is_category_visible,
    is_default_category,
    list_category_summary,
    toggle_category_active,
    update_category,
    can_manage_category_master,
)
from app.services.entry_table_service import build_category_scope, build_entry_table_payload, build_scope_field_list
from app.utils.constants import MAX_CATEGORY_DEPTH
from app.utils.exceptions import ValidationError
from app.utils.form_helper import attach_form_error_list, flash_error_list, read_form_data
from app.utils.request_helper import get_current_user
from app.utils.response_formatter import error_response, success_response
from app.utils.url_helper import get_safe_back_url

categories_bp = Blueprint("categories", __name__, url_prefix="/categories")

CATEGORY_FIELD_NAME_LIST = ["name", "description"]

def get_category_or_404(category_id):
    """Kategori ga ada -> 404."""
    category = get_category(category_id)
    if category is None:
        abort(404)
    return category

def get_visible_category_or_404(user, category_id):
    """Sub-kategori pribadi orang lain / kategori nonaktif (kecuali admin) -> 404."""
    category = get_category_or_404(category_id)
    if not is_category_visible(user, category) or (not is_category_usable(category) and not can_manage_category_master(user)):
        abort(404)
    return category

def build_back_url(parent_id):
    """Balik ke halaman induknya. Kategori utama balik ke tabel kelola kategori."""
    if parent_id is not None:
        return url_for("categories.browse", category_id=parent_id)
    return url_for("categories.index")

def render_category_form(form, page_title, form_action, cancel_url, parent=None, is_name_locked=False, screen_title=None):
    """Render form tambah/edit kategori (utama maupun sub). screen_title = judul layar ala SAP (Create/Change)."""
    return render_template(
        "pages/categories/form.html",
        form=form,
        page_title=page_title,
        screen_title=screen_title,
        form_action=form_action,
        cancel_url=cancel_url,
        parent_label=build_category_label(parent) if parent is not None else None,
        is_name_locked=is_name_locked,
    )

@categories_bp.get("/")
@login_required
def index():
    """Private Folder: pohon folder pribadi user (folder Public punya menu sendiri)."""
    return render_template(
        "pages/categories/index.html",
        page_title="Private Folder",
        category_summary_list=[node for node in list_category_summary(get_current_user()) if not node["is_default"]],
        max_category_depth=MAX_CATEGORY_DEPTH,
    )

@categories_bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    """Tambah kategori utama pribadi, semua user boleh."""
    form = CategoryForm()
    if form.validate_on_submit():
        try:
            category = create_category(get_current_user(), read_form_data(form, CATEGORY_FIELD_NAME_LIST))
        except ValidationError as error:
            flash_error_list(attach_form_error_list(form, error.error_list))
        else:
            flash(f'Folder "{category.name}" added', "success")
            return redirect(url_for("categories.index"))
    return render_category_form(form, "Add Folder", url_for("categories.create"), url_for("categories.index"),
                                screen_title="Create Folder")

@categories_bp.get("/<int:category_id>")
@login_required
def browse(category_id):
    """Isi satu kategori ala forum: sub-kategori + tabel link yg ada langsung di kategori ini (tabelnya React)."""
    user = get_current_user()
    category = get_visible_category_or_404(user, category_id)
    forum_row_list = build_forum_row_list(user, parent=category)
    scope = build_category_scope(category, has_sub_category=bool(forum_row_list))
    path_list = get_category_path_list(category)
    return render_template(
        "pages/categories/browse.html",
        page_title=category.name,
        category=category,
        path_list=path_list,
        folder_tree_list=list_category_summary(user),
        open_folder_id_set={path_category.id for path_category in path_list},
        forum_row_list=forum_row_list,
        selection_field_list=build_scope_field_list(user, scope),
        entry_table_payload=build_entry_table_payload(user, request.args, scope),
        can_add_sub=can_manage_category(user, category) and can_add_sub_category(category),
        can_manage=can_manage_category(user, category),
        is_default=is_default_category(category),
    )

@categories_bp.get("/public")
@login_required
def public():
    """Menu Public Folder: isi folder Public (url sendiri biar menunya ketandain aktif)."""
    category = get_public_category()
    if category is None:
        abort(404)
    return browse(category.id)

@categories_bp.get("/<int:category_id>/table-data")
@api_login_required
@limiter.limit("120 per minute")
def table_data(category_id):
    """API tabel link di kategori ini (dipanggil React)."""
    user = get_current_user()
    category = get_category(category_id)
    if category is None or not is_category_visible(user, category) or (
        not is_category_usable(category) and not can_manage_category_master(user)
    ):
        return error_response("Folder not found", 404)
    scope = build_category_scope(category, has_sub_category=has_active_child_category(user, category))
    return success_response(data=build_entry_table_payload(user, request.args, scope))

@categories_bp.route("/<int:category_id>/sub/new", methods=["GET", "POST"])
@login_required
def create_sub(category_id):
    """Tambah sub-folder di folder sendiri (folder Public: admin), maksimal 4 tingkat."""
    user = get_current_user()
    parent = get_visible_category_or_404(user, category_id)
    if not can_manage_category(user, parent):
        abort(403)
    if not can_add_sub_category(parent):
        flash(f"This folder is already at the deepest level (max {MAX_CATEGORY_DEPTH} levels)", "warning")
        return redirect(url_for("categories.browse", category_id=parent.id))

    form = CategoryForm()
    if form.validate_on_submit():
        try:
            category = create_sub_category(user, parent, read_form_data(form, CATEGORY_FIELD_NAME_LIST))
        except ValidationError as error:
            flash_error_list(attach_form_error_list(form, error.error_list))
        else:
            flash(f'Sub-folder "{category.name}" added', "success")
            return redirect(url_for("categories.browse", category_id=category.id))
    return render_category_form(
        form, "Add Sub-folder", url_for("categories.create_sub", category_id=parent.id),
        url_for("categories.browse", category_id=parent.id), parent=parent, screen_title="Create Sub-folder",
    )

@categories_bp.route("/<int:category_id>/edit", methods=["GET", "POST"])
@login_required
def edit(category_id):
    """Edit kategori: sub-kategori cuma pembuatnya, kategori utama admin. Nama kategori bawaan dikunci."""
    user = get_current_user()
    category = get_category_or_404(category_id)
    if not can_manage_category(user, category):
        abort(403)

    form = CategoryForm(obj=category)
    if form.validate_on_submit():
        try:
            update_category(user, category, read_form_data(form, CATEGORY_FIELD_NAME_LIST))
        except ValidationError as error:
            flash_error_list(attach_form_error_list(form, error.error_list))
        else:
            flash(f'Folder "{category.name}" updated', "success")
            return redirect(url_for("categories.browse", category_id=category.id))
    return render_category_form(
        form, "Edit Folder", url_for("categories.edit", category_id=category.id),
        url_for("categories.browse", category_id=category.id),
        parent=category.parent, is_name_locked=is_default_category(category), screen_title=f"Change Folder: {category.name}",
    )

@categories_bp.post("/<int:category_id>/toggle")
@login_required
def toggle(category_id):
    """Aktifin / nonaktifin sub-kategori, cuma pembuatnya."""
    user = get_current_user()
    category = get_category_or_404(category_id)
    if not can_manage_category(user, category):
        abort(403)
    try:
        toggle_category_active(user, category)
    except ValidationError as error:
        flash_error_list(error.error_list)
    else:
        status_text = "activated" if category.is_active else "deactivated"
        flash(f'Folder "{category.name}" {status_text}', "success")
    # dari halaman isi folder -> balik ke induknya (folder nonaktif ga bisa dibuka user biasa)
    return redirect(get_safe_back_url(request.form.get("back")) or url_for("categories.index"))

@categories_bp.post("/<int:category_id>/delete")
@login_required
def delete(category_id):
    """Hapus sub-kategori + sub di dalemnya (konfirmasinya di browser), cuma pembuatnya. Link-nya pindah ke induknya."""
    user = get_current_user()
    category = get_category_or_404(category_id)
    if not can_manage_category(user, category):
        abort(403)

    category_name = category.name
    parent_id = category.parent_id
    parent_label = build_category_label(category.parent) if category.parent is not None else None
    try:
        moved_count = delete_category(user, category)
    except ValidationError as error:
        flash_error_list(error.error_list)
        return redirect(url_for("categories.browse", category_id=category.id))
    moved_text = f". {moved_count} link(s) moved to {parent_label or 'no folder'}" if moved_count else ""
    flash(f'Folder "{category_name}" deleted{moved_text}', "success")
    return redirect(build_back_url(parent_id))
