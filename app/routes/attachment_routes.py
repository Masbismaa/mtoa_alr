"""Download & preview lampiran. Wajib login + boleh liat data induknya."""
from io import BytesIO
from pathlib import Path

from flask import Blueprint, abort, current_app, render_template, send_file
from flask_login import login_required

from app.security.file_validator import get_file_extension
from app.services.attachment_preview_service import (
    INLINE_EXTENSION_SET,
    build_attachment_preview,
    build_browser_docx,
    build_word_pdf,
)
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


def allow_preview_frame(response):
    """Cuma boleh dibingkai halaman ALR sendiri (PDF tampil di iframe jendela preview)."""
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'self'"
    return response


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
    return allow_preview_frame(send_attachment(attachment, file_path, as_attachment=False))


@attachments_bp.get("/<int:attachment_id>/pdf")
@login_required
def word_pdf(attachment_id):
    """Word yg udah diubah ke PDF (LibreOffice), biar preview-nya persis kayak dibuka di Word."""
    attachment, file_path = get_attachment_file(attachment_id)
    if get_file_extension(attachment.original_filename) != "docx":
        abort(404)
    try:
        pdf_path = build_word_pdf(attachment, file_path)
    except Exception:  # noqa: BLE001 - jendela preview udah pake cadangan kalau gagal
        current_app.logger.warning("Konversi Word lampiran %s ke PDF gagal", attachment.id, exc_info=True)
        pdf_path = None
    if pdf_path is None:
        abort(404)
    response = send_file(pdf_path, mimetype="application/pdf", download_name=f"{Path(attachment.original_filename).stem}.pdf", max_age=0)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, no-store"
    return allow_preview_frame(response)


@attachments_bp.get("/<int:attachment_id>/docx")
@login_required
def browser_docx(attachment_id):
    """Salinan Word buat dirender di browser (logo EMF udah jadi BMP). Dipake kalau LibreOffice belum ada."""
    attachment, file_path = get_attachment_file(attachment_id)
    if get_file_extension(attachment.original_filename) != "docx":
        abort(404)
    response = send_file(BytesIO(build_browser_docx(file_path)), mimetype=attachment.content_type,
                         download_name=attachment.original_filename, max_age=0)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, no-store"
    return response
