"""Test lampiran lewat halaman: upload dari form & download."""
import io

from openpyxl import Workbook

from app.extensions import db
from app.models import AccessEntry, Attachment
from app.services.access_entry_service import create_access_entry
from app.services.attachment_service import get_stored_file_path
from app.utils.constants import VISIBILITY_PRIVATE
from tests.conftest import build_office_zip_bytes, entry_place

def build_service_dict(category, **override_dict):
    """Helper: data link buat dibikin langsung lewat service."""
    service_dict = {
        **entry_place(category), "title": "Server File", "url": "https://file.spindo.com",
        "address": "", "port": "", "username": "", "access_note": "", "description": "",
        "visibility": VISIBILITY_PRIVATE,
    }
    service_dict.update(override_dict)
    return service_dict

def test_upload_attachment_via_form(logged_in_client, category_dict, sample_file_dict):
    """Positive: upload dari form tambah link."""
    response = logged_in_client.post(
        "/entries/new",
        data={
            "entry_type": "Web",
            "title": "Printer Lt 3",
            "url": "https://printer.spindo.com",
            "visibility": VISIBILITY_PRIVATE,
            "attachments": (io.BytesIO(sample_file_dict["png"]), "foto printer.png"),
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 302
    assert db.session.execute(db.select(db.func.count(Attachment.id))).scalar() == 1

def test_invalid_file_via_form_shows_error(logged_in_client, category_dict, sample_file_dict):
    """Negative (security): file palsu ditolak, form nampilin error, data ga kesimpen."""
    response = logged_in_client.post(
        "/entries/new",
        data={
            "entry_type": "Web",
            "title": "Tagihan",
            "url": "https://tagihan.spindo.com",
            "visibility": VISIBILITY_PRIVATE,
            "attachments": (io.BytesIO(sample_file_dict["exe"]), "tagihan.pdf"),
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    assert "match the" in response.get_data(as_text=True)
    assert db.session.execute(db.select(db.func.count(AccessEntry.id))).scalar() == 0

def test_download_own_attachment(logged_in_client, registered_user, category_dict, sample_file_dict, make_file_storage):
    """Positive: download lampiran sendiri, selalu sebagai file + header aman."""
    entry = create_access_entry(
        registered_user, build_service_dict("Web"),
        upload_file_list=[make_file_storage(sample_file_dict["txt"], "catatan.txt")],
    )
    response = logged_in_client.get(f"/attachments/{entry.attachment_list[0].id}")
    assert response.status_code == 200
    assert "attachment" in response.headers["Content-Disposition"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.data == sample_file_dict["txt"]
    response.close()

def test_download_private_attachment_of_other_user_returns_404(logged_in_client, other_user, category_dict, sample_file_dict, make_file_storage):
    """Negative (security/IDOR): lampiran di data private orang lain -> 404."""
    entry = create_access_entry(
        other_user, build_service_dict("Web"),
        upload_file_list=[make_file_storage(sample_file_dict["png"], "rahasia.png")],
    )
    assert logged_in_client.get(f"/attachments/{entry.attachment_list[0].id}").status_code == 404

def test_download_requires_login(client):
    """Negative (security): belum login ga bisa download."""
    response = client.get("/attachments/1")
    assert response.status_code == 302
    assert "/auth/login" in response.location

def test_detail_page_lists_attachment(logged_in_client, registered_user, category_dict, sample_file_dict, make_file_storage):
    """Positive: nama lampiran muncul di halaman detail."""
    entry = create_access_entry(
        registered_user, build_service_dict("Web"),
        upload_file_list=[make_file_storage(sample_file_dict["pdf"], "panduan akses.pdf")],
    )
    html_text = logged_in_client.get(f"/entries/{entry.id}").get_data(as_text=True)
    assert "panduan akses.pdf" in html_text
    assert "Download" in html_text

def upload_one(user, content_bytes, filename, make_file_storage):
    entry = create_access_entry(user, build_service_dict("Web", title=f"Server {filename}"),
                                upload_file_list=[make_file_storage(content_bytes, filename)])
    return entry.attachment_list[0].id


def test_detail_page_has_preview_button(logged_in_client, registered_user, category_dict, sample_file_dict, make_file_storage):
    """Positive: tombol Preview di samping Download + jendela preview kepasang."""
    attachment_id = upload_one(registered_user, sample_file_dict["txt"], "catatan.txt", make_file_storage)
    html_text = logged_in_client.get(f"/entries/{db.session.get(Attachment, attachment_id).access_entry_id}").get_data(as_text=True)
    assert f'data-attachment-preview="/attachments/{attachment_id}/preview"' in html_text
    assert 'id="attachment_viewer"' in html_text and "attachment_preview.js" in html_text
    # render Word mirip aslinya (bundle Vite docx_preview)
    assert '/static/dist/assets/docx_preview-' in html_text


def test_preview_text_is_escaped(logged_in_client, registered_user, category_dict, make_file_storage):
    """Positive + security: isi txt tampil, tapi tag HTML di dalamnya cuma jadi teks (ga dijalanin)."""
    attachment_id = upload_one(registered_user, b"Router lt 2\n<script>alert(1)</script>", "catatan.txt", make_file_storage)
    html_text = logged_in_client.get(f"/attachments/{attachment_id}/preview").get_data(as_text=True)
    assert "Router lt 2" in html_text and "&lt;script&gt;alert(1)&lt;/script&gt;" in html_text
    assert "<script>" not in html_text


def test_preview_xlsx_shows_sheet_table(logged_in_client, registered_user, category_dict, make_file_storage):
    """Positive: xlsx jadi tabel + tab per sheet, nilai rumus bukan rumusnya ditampilin apa adanya (teks)."""
    workbook = Workbook()
    workbook.active.title = "Perangkat"
    workbook.active.append(["Nama", "IP"])
    workbook.active.append(["Core Switch", "10.0.0.1"])
    workbook.create_sheet("Kosong")
    buffer = io.BytesIO()
    workbook.save(buffer)
    attachment_id = upload_one(registered_user, buffer.getvalue(), "perangkat.xlsx", make_file_storage)
    html_text = logged_in_client.get(f"/attachments/{attachment_id}/preview").get_data(as_text=True)
    assert "<td>Core Switch</td><td>10.0.0.1</td>" in html_text
    assert ">Perangkat</button>" in html_text and ">Kosong</button>" in html_text and "This sheet is empty." in html_text
    assert "Only the first" not in html_text


def test_preview_docx_shows_heading_paragraph_table(logged_in_client, registered_user, category_dict, make_file_storage):
    """Positive: docx dibaca urut: judul, paragraf, tabel."""
    word = "w:"
    body_xml = (
        f'<{word}p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Prosedur VPN</w:t></w:r></{word}p>'
        '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:r><w:t>Buka </w:t></w:r><w:r><w:t>FortiClient.</w:t></w:r></w:p>'
        '<w:tbl xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:tr><w:tc><w:p><w:r><w:t>Port</w:t></w:r></w:p></w:tc>'
        '<w:tc><w:p><w:r><w:t>443</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
    )
    attachment_id = upload_one(registered_user, build_office_zip_bytes("word/", body_xml=body_xml), "vpn.docx", make_file_storage)
    html_text = logged_in_client.get(f"/attachments/{attachment_id}/preview").get_data(as_text=True)
    assert "<h3>Prosedur VPN</h3>" in html_text and "<p>Buka FortiClient.</p>" in html_text
    assert "<td>Port</td><td>443</td>" in html_text
    # browser ngambil file aslinya buat dirender kayak Word; teks di atas jadi cadangan
    assert f'data-docx-src="/attachments/{attachment_id}"' in html_text


def test_preview_image_and_inline_headers(logged_in_client, registered_user, category_dict, sample_file_dict, make_file_storage):
    """Positive + security: gambar dibuka inline, cuma boleh dibingkai halaman ALR sendiri, ga di-cache."""
    attachment_id = upload_one(registered_user, sample_file_dict["png"], "foto.png", make_file_storage)
    assert f'src="/attachments/{attachment_id}/inline"' in logged_in_client.get(f"/attachments/{attachment_id}/preview").get_data(as_text=True)
    response = logged_in_client.get(f"/attachments/{attachment_id}/inline")
    assert response.status_code == 200 and response.mimetype == "image/png"
    assert not response.headers.get("Content-Disposition", "").startswith("attachment")
    assert response.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert response.headers["Content-Security-Policy"] == "frame-ancestors 'self'"
    assert response.headers["X-Content-Type-Options"] == "nosniff" and "no-store" in response.headers["Cache-Control"]


def test_inline_refuses_office_and_text(logged_in_client, registered_user, category_dict, sample_file_dict, make_file_storage):
    """Negative (security): txt/docx ga dibuka mentah di browser, cuma lewat preview server / download."""
    for content_bytes, filename in [(sample_file_dict["txt"], "a.txt"), (sample_file_dict["docx"], "a.docx")]:
        attachment_id = upload_one(registered_user, content_bytes, filename, make_file_storage)
        assert logged_in_client.get(f"/attachments/{attachment_id}/inline").status_code == 404


def test_preview_of_other_user_attachment_returns_404(logged_in_client, other_user, category_dict, sample_file_dict, make_file_storage):
    """Negative (security/IDOR): preview & inline lampiran private orang lain -> 404."""
    attachment_id = upload_one(other_user, sample_file_dict["png"], "rahasia.png", make_file_storage)
    assert logged_in_client.get(f"/attachments/{attachment_id}/preview").status_code == 404
    assert logged_in_client.get(f"/attachments/{attachment_id}/inline").status_code == 404


def test_preview_requires_login(client):
    """Negative (security): belum login ga bisa preview."""
    assert "/auth/login" in client.get("/attachments/1/preview").location
    assert "/auth/login" in client.get("/attachments/1/inline").location


def test_preview_broken_file_falls_back(logged_in_client, registered_user, category_dict, sample_file_dict, make_file_storage):
    """Negative: file rusak di disk -> pesan ga bisa di-preview (bukan error 500), download tetep jalan."""
    attachment_id = upload_one(registered_user, sample_file_dict["docx"], "rusak.docx", make_file_storage)
    get_stored_file_path(db.session.get(Attachment, attachment_id).stored_filename).write_bytes(b"bukan zip")
    response = logged_in_client.get(f"/attachments/{attachment_id}/preview")
    assert response.status_code == 200 and "could not be read" in response.get_data(as_text=True)
    assert logged_in_client.get(f"/attachments/{attachment_id}").status_code == 200
