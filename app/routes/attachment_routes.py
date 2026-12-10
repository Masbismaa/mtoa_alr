"""Download & preview lampiran. Wajib login + boleh liat data induknya."""
from flask import Blueprint, abort, render_template, send_file
from flask_login import login_required

from app.security.file_validator import get_file_extension
from app.services.attachment_preview_service import INLINE_EXTENSION_SET, build_attachment_preview
from app.services.attachment_service import get_stored_file_path, get_visible_attachment
from app.utils.request_helper import get_current_user

attachments_bp = Blueprint("attachments", __name__, url_prefix="/attachments")


def get_attachment_file(attachment_id):
    """Lampiran yg boleh diliat user + path file-nya, 404 kalau ga ada/ga boleh."""
    attachment = get_visible_attachment(get_current_user(), attachment_id)
    if attachment is None:
        abort(404)
    file_path = get_stored_file_path(attachment.stored_filename)
    if not file_path.is_file():
        abort(404)
    return attachment, file_path


def send_attachment(attachment, file_path, as_attachment):
    response = send_file(file_path, mimetype=attachment.content_type, as_attachment=as_attachment,
                         download_name=attachment.original_filename, max_age=0)
    # browser ga boleh nebak-nebak tipe file + jangan disimpen di cache
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, no-store"
    return response


@attachments_bp.get("/<int:attachment_id>")
@login_required
def download(attachment_id):
    """Download lampiran, selalu sebagai file (ga dibuka langsung di browser)."""
    return send_attachment(*get_attachment_file(attachment_id), as_attachment=True)


@attachments_bp.get("/<int:attachment_id>/preview")
@login_required
def preview(attachment_id):
    """Isi jendela preview (potongan HTML, dipasang attachment_preview.js)."""
    attachment, file_path = get_attachment_file(attachment_id)
    return render_template("components/attachment_preview.html", attachment=attachment,
                           preview=build_attachment_preview(attachment, file_path))


@attachments_bp.get("/<int:attachment_id>/inline")
@login_required
def inline(attachment_id):
    """Gambar/PDF dibuka langsung di jendela preview. Tipe lain ditolak (tetep lewat download)."""
    attachment, file_path = get_attachment_file(attachment_id)
    if get_file_extension(attachment.original_filename) not in INLINE_EXTENSION_SET:
        abort(404)
    response = send_attachment(attachment, file_path, as_attachment=False)
    # cuma boleh dibingkai halaman ALR sendiri (PDF tampil di iframe jendela preview)
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'self'"
    return response
