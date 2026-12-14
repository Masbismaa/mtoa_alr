"""Test lampiran lewat halaman: upload dari form & download."""
import io
import struct
import subprocess
import zipfile
from pathlib import Path

from flask import current_app
from openpyxl import Workbook

from app.extensions import db
from app.models import AccessEntry, Attachment
from app.services.access_entry_service import create_access_entry
from app.services import attachment_preview_service
from app.services.attachment_service import get_preview_pdf_path, get_stored_file_path, remove_stored_file_list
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
    assert f'data-docx-src="/attachments/{attachment_id}/docx"' in html_text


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


def fake_soffice(monkeypatch, tmp_path, call_list, is_fail=False):
    """LibreOffice palsu: nyatet perintahnya & nulis document.pdf di --outdir (laptop/CI ga wajib punya LibreOffice)."""
    soffice_path = tmp_path / "soffice"
    soffice_path.write_text("palsu")
    monkeypatch.setitem(current_app.config, "SOFFICE_PATH", str(soffice_path))

    def run(command, **_):
        call_list.append(command)
        if is_fail:
            raise subprocess.CalledProcessError(1, command)
        output_folder = Path(command[command.index("--outdir") + 1])
        (output_folder / "document.pdf").write_bytes(b"%PDF-1.4\n%hasil konversi\n")
    monkeypatch.setattr(attachment_preview_service.subprocess, "run", run)


def test_word_preview_uses_libreoffice_pdf(app, logged_in_client, registered_user, category_dict, sample_file_dict,
                                           make_file_storage, monkeypatch, tmp_path):
    """Positive: Word diubah ke PDF (apa adanya), di-cache, cuma boleh dibingkai ALR, ikut kehapus bareng lampirannya."""
    call_list = []
    with app.app_context():
        fake_soffice(monkeypatch, tmp_path, call_list)
    attachment_id = upload_one(registered_user, sample_file_dict["docx"], "SOP VPN.docx", make_file_storage)
    html_text = logged_in_client.get(f"/attachments/{attachment_id}/preview").get_data(as_text=True)
    assert f'src="/attachments/{attachment_id}/pdf#view=FitH"' in html_text and "data-docx-src" not in html_text
    response = logged_in_client.get(f"/attachments/{attachment_id}/pdf")
    assert response.status_code == 200 and response.mimetype == "application/pdf"
    assert response.data.startswith(b"%PDF") and "SOP VPN.pdf" in response.headers["Content-Disposition"]
    assert response.headers["X-Frame-Options"] == "SAMEORIGIN" and "no-store" in response.headers["Cache-Control"]
    response.close()  # Windows: file yg masih kebuka ga bisa dihapus
    # profil LibreOffice terpisah + tanpa jendela; konversi cuma sekali (berikutnya dari cache)
    assert len(call_list) == 1 and "--headless" in call_list[0] and call_list[0][1].startswith("-env:UserInstallation=")
    stored_filename = db.session.get(Attachment, attachment_id).stored_filename
    assert get_preview_pdf_path(stored_filename).is_file()
    remove_stored_file_list([stored_filename])
    assert not get_preview_pdf_path(stored_filename).exists()


def test_word_preview_falls_back_when_conversion_fails(app, logged_in_client, registered_user, category_dict, sample_file_dict,
                                                       make_file_storage, monkeypatch, tmp_path):
    """Negative: LibreOffice gagal -> tampilan Word di browser (bukan error 500), route PDF 404."""
    with app.app_context():
        fake_soffice(monkeypatch, tmp_path, [], is_fail=True)
    attachment_id = upload_one(registered_user, sample_file_dict["docx"], "rusak.docx", make_file_storage)
    response = logged_in_client.get(f"/attachments/{attachment_id}/preview")
    assert response.status_code == 200 and f'data-docx-src="/attachments/{attachment_id}/docx"' in response.get_data(as_text=True)
    assert logged_in_client.get(f"/attachments/{attachment_id}/pdf").status_code == 404


def test_word_preview_without_libreoffice(app, logged_in_client, registered_user, category_dict, sample_file_dict,
                                          make_file_storage, monkeypatch):
    """Negative: LibreOffice belum dipasang -> tampilan Word di browser."""
    monkeypatch.setattr(attachment_preview_service, "find_soffice", lambda: None)
    attachment_id = upload_one(registered_user, sample_file_dict["docx"], "a.docx", make_file_storage)
    assert "data-docx-src" in logged_in_client.get(f"/attachments/{attachment_id}/preview").get_data(as_text=True)


def test_word_pdf_route_rejects_other_type_and_other_user(logged_in_client, registered_user, other_user, category_dict,
                                                          sample_file_dict, make_file_storage):
    """Negative (security): route PDF cuma buat docx yg boleh diliat."""
    own_id = upload_one(registered_user, sample_file_dict["txt"], "a.txt", make_file_storage)
    other_id = upload_one(other_user, sample_file_dict["docx"], "rahasia.docx", make_file_storage)
    assert logged_in_client.get(f"/attachments/{own_id}/pdf").status_code == 404
    assert logged_in_client.get(f"/attachments/{other_id}/pdf").status_code == 404


def test_copy_without_external_link(tmp_path):
    """Security (SSRF): gambar/template External dibuang sebelum dikasih ke LibreOffice, hyperlink & isi lain utuh."""
    source_path = tmp_path / "a.docx"
    with zipfile.ZipFile(source_path, "w") as zip_file:
        zip_file.writestr("word/document.xml", "<isi/>")
        zip_file.writestr("word/_rels/document.xml.rels", (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/logo.png"/>'
            '<Relationship Id="r2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="http://10.0.0.1/x.png" TargetMode="External"/>'
            '<Relationship Id="r3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://spindo.com" TargetMode="External"/>'
            '</Relationships>'))
    target_path = tmp_path / "b.docx"
    attachment_preview_service.copy_without_external_link(source_path, target_path)
    with zipfile.ZipFile(target_path) as zip_file:
        relation_text = zip_file.read("word/_rels/document.xml.rels").decode()
        assert zip_file.read("word/document.xml") == b"<isi/>"
    assert 'Id="r1"' in relation_text and 'Id="r3"' in relation_text and "10.0.0.1" not in relation_text
    assert "<Relationships " in relation_text


def build_bitmap_emf(extra_record=b""):
    """EMF kecil isi 1 bitmap 1x1 (kayak logo header Word yg di-paste dari gambar)."""
    info = struct.pack("<IiiHHIIiiII", 40, 1, 1, 1, 24, 0, 4, 0, 0, 0, 0)
    bits = b"\x00\x00\xff\x00"
    record_size = 80 + len(info) + len(bits)
    stretch_record = struct.pack("<II", 81, record_size) + b"\x00" * 40 + struct.pack("<IIII", 80, len(info), 80 + len(info), len(bits)) + b"\x00" * 16
    return struct.pack("<II", 1, 16) + b"\x00" * 8 + stretch_record + info + bits + extra_record + struct.pack("<II", 14, 20) + b"\x00" * 12


def test_convert_emf_to_bmp():
    """Positive: EMF bungkus bitmap -> BMP valid. Negative: EMF vektor (ada record gambar garis) ga diubah."""
    bmp_bytes = attachment_preview_service.convert_emf_to_bmp(build_bitmap_emf())
    assert bmp_bytes.startswith(b"BM") and struct.unpack_from("<I", bmp_bytes, 2)[0] == len(bmp_bytes)
    assert struct.unpack_from("<I", bmp_bytes, 10)[0] == 14 + 40 and bmp_bytes.endswith(b"\x00\x00\xff\x00")
    polyline_record = struct.pack("<II", 4, 8)
    assert attachment_preview_service.convert_emf_to_bmp(build_bitmap_emf(polyline_record)) is None
    assert attachment_preview_service.convert_emf_to_bmp(b"bukan emf") is None


def test_browser_docx_turns_emf_logo_into_bmp(logged_in_client, registered_user, category_dict, make_file_storage):
    """Positive: logo EMF di header Word jadi BMP di salinan buat browser (file aslinya ga diubah)."""
    source_bytes = build_office_zip_bytes("word/")
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(source_bytes)) as source_zip, zipfile.ZipFile(buffer, "w") as target_zip:
        for info in source_zip.infolist():
            target_zip.writestr(info, source_zip.read(info))
        target_zip.writestr("word/media/image3.emf", build_bitmap_emf())
        target_zip.writestr("word/_rels/header1.xml.rels", (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image3.emf"/></Relationships>'))
    attachment_id = upload_one(registered_user, buffer.getvalue(), "SOP.docx", make_file_storage)
    response = logged_in_client.get(f"/attachments/{attachment_id}/docx")
    assert response.status_code == 200 and "no-store" in response.headers["Cache-Control"]
    with zipfile.ZipFile(io.BytesIO(response.data)) as zip_file:
        assert zip_file.read("word/media/image3.bmp").startswith(b"BM") and "word/media/image3.emf" not in zip_file.namelist()
        assert 'Target="media/image3.bmp"' in zip_file.read("word/_rels/header1.xml.rels").decode()
        assert 'Extension="bmp" ContentType="image/bmp"' in zip_file.read("[Content_Types].xml").decode()
    stored_path = get_stored_file_path(db.session.get(Attachment, attachment_id).stored_filename)
    with zipfile.ZipFile(stored_path) as zip_file:
        assert "word/media/image3.emf" in zip_file.namelist()


def test_browser_docx_rejects_other_type_and_other_user(logged_in_client, registered_user, other_user, category_dict,
                                                        sample_file_dict, make_file_storage):
    """Negative (security): salinan Word cuma buat docx yg boleh diliat."""
    own_id = upload_one(registered_user, sample_file_dict["txt"], "a.txt", make_file_storage)
    other_id = upload_one(other_user, sample_file_dict["docx"], "rahasia.docx", make_file_storage)
    assert logged_in_client.get(f"/attachments/{own_id}/docx").status_code == 404
    assert logged_in_client.get(f"/attachments/{other_id}/docx").status_code == 404


def test_word_preview_uses_matching_pdf(logged_in_client, registered_user, category_dict, sample_file_dict, make_file_storage):
    """Positive: SOP.docx + SOP.pdf di data yg sama -> preview Word nampilin PDF-nya (apa adanya); nama beda ga dipake."""
    entry = create_access_entry(registered_user, build_service_dict("Web"), upload_file_list=[
        make_file_storage(sample_file_dict["docx"], "SOP VPN.docx"),
        make_file_storage(sample_file_dict["pdf"], "sop vpn.pdf"),
        make_file_storage(sample_file_dict["docx"], "Lain.docx"),
    ])
    word_id, pdf_id, other_id = [attachment.id for attachment in sorted(entry.attachment_list, key=lambda item: item.id)]
    html_text = logged_in_client.get(f"/attachments/{word_id}/preview").get_data(as_text=True)
    assert f'src="/attachments/{pdf_id}/inline"' in html_text and "Showing sop vpn.pdf" in html_text
    assert f'/attachments/{pdf_id}/inline' not in logged_in_client.get(f"/attachments/{other_id}/preview").get_data(as_text=True)
