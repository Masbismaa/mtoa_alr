"""Test Export > With attachments: ZIP lampiran dari data yg sama dgn export Excel."""
import re
import zipfile
from io import BytesIO
from app.extensions import db
from app.models import AuditLog
from app.routes import main_routes
from app.services.attachment_service import get_stored_file_path
from app.utils.constants import AUDIT_ACTION_EXPORT, EXPORT_ENTITY_ATTACHMENT, VISIBILITY_PUBLIC
from tests.conftest import create_entry_as_is
from tests.test_export import build_entry_dict

ZIP_URL = "/export/attachments"


def read_zip_name_list(response):
    return sorted(zipfile.ZipFile(BytesIO(response.data)).namelist())


def add_entry(user, title, file_list, make_file_storage, **override_dict):
    """Data Web + lampiran [(isi, nama file)]."""
    url = "https://" + re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") + ".spindo.com"
    # create_entry_as_is: data Public punya user biasa dipasang langsung (user biasa ga boleh lewat form)
    return create_entry_as_is(user, build_entry_dict("Web", title, url, **override_dict),
                              upload_file_list=[make_file_storage(content, name) for content, name in file_list])


def test_zip_requires_login(client):
    """Negative: belum login dilempar ke halaman login."""
    response = client.get(ZIP_URL)
    assert response.status_code == 302 and "/auth/login" in response.headers["Location"]


def test_zip_has_attachments_per_excel_row(logged_in_client, registered_user, other_user, category_dict,
                                           make_file_storage, sample_file_dict):
    """Positive + negative (security): folder per data, nomornya = kolom No Excel; lampiran data Private orang lain ga ikut."""
    pdf, png = sample_file_dict["pdf"], sample_file_dict["png"]
    add_entry(registered_user, "Alpha HR/Payroll", [(pdf, "kontrak.pdf"), (pdf, "kontrak.pdf")], make_file_storage)
    add_entry(registered_user, "Beta Tanpa File", [], make_file_storage)
    add_entry(other_user, "Gamma Public", [(png, "logo.png")], make_file_storage, visibility=VISIBILITY_PUBLIC)
    add_entry(other_user, "Delta Rahasia", [(pdf, "rahasia.pdf")], make_file_storage)

    response = logged_in_client.get(ZIP_URL + "?sort=title")
    assert response.status_code == 200 and response.mimetype == "application/zip"
    assert read_zip_name_list(response) == [
        "0001 - Alpha HR_Payroll/kontrak (2).pdf",
        "0001 - Alpha HR_Payroll/kontrak.pdf",
        "0003 - Gamma Public/logo.png",
    ]
    archive = zipfile.ZipFile(BytesIO(response.data))
    assert archive.read("0001 - Alpha HR_Payroll/kontrak.pdf") == pdf


def test_zip_follows_filter(logged_in_client, registered_user, category_dict, make_file_storage, sample_file_dict):
    """Positive: cuma lampiran data yg kesaring (sama kayak Excel)."""
    add_entry(registered_user, "Portal HR", [(sample_file_dict["pdf"], "hr.pdf")], make_file_storage)
    add_entry(registered_user, "Router Lantai 2", [(sample_file_dict["pdf"], "router.pdf")], make_file_storage)
    response = logged_in_client.get(ZIP_URL + "?q=portal")
    assert read_zip_name_list(response) == ["0001 - Portal HR/hr.pdf"]


def test_zip_without_attachments_has_note(logged_in_client, registered_user, category_dict, make_file_storage):
    """Positive: ga ada lampiran -> ZIP tetap kekirim, isinya keterangan."""
    add_entry(registered_user, "Portal HR", [], make_file_storage)
    assert read_zip_name_list(logged_in_client.get(ZIP_URL)) == ["no_attachments.txt"]


def test_zip_lists_missing_file(logged_in_client, registered_user, category_dict, make_file_storage, sample_file_dict):
    """Negative: file di disk ilang -> ga bikin error, dicatat di missing_files.txt."""
    entry = add_entry(registered_user, "Portal HR", [(sample_file_dict["pdf"], "hilang.pdf")], make_file_storage)
    get_stored_file_path(entry.attachment_list[0].stored_filename).unlink()
    response = logged_in_client.get(ZIP_URL)
    assert read_zip_name_list(response) == ["missing_files.txt"]
    assert "0001 - Portal HR: hilang.pdf" in zipfile.ZipFile(BytesIO(response.data)).read("missing_files.txt").decode()


def test_zip_name_follows_last_excel_and_is_audited(logged_in_client, registered_user, category_dict, make_file_storage, sample_file_dict):
    """Positive: nama ZIP = nama Excel terakhir + -Attachments; ZIP ga nambah nomor Excel; tercatat di audit."""
    add_entry(registered_user, "Portal HR", [(sample_file_dict["pdf"], "hr.pdf")], make_file_storage)
    logged_in_client.get("/export")
    second_excel = logged_in_client.get("/export").headers["Content-Disposition"]
    zip_text = logged_in_client.get(ZIP_URL).headers["Content-Disposition"]
    third_excel = logged_in_client.get("/export").headers["Content-Disposition"]
    assert re.search(r"ALR_UL_\d{4}-\d{2}-\d{2}-V2\.xlsx", second_excel)
    assert re.search(r"ALR_UL_\d{4}-\d{2}-\d{2}-V2-Attachments\.zip", zip_text)
    assert re.search(r"ALR_UL_\d{4}-\d{2}-\d{2}-V3\.xlsx", third_excel)
    audit_log = db.session.execute(
        db.select(AuditLog).filter_by(action=AUDIT_ACTION_EXPORT, entity_type=EXPORT_ENTITY_ATTACHMENT)
    ).scalar_one()
    assert audit_log.new_data["row_count"] == 1 and audit_log.new_data["file_count"] == 1


def test_zip_too_large_is_refused(logged_in_client, registered_user, category_dict, make_file_storage, sample_file_dict, monkeypatch):
    """Negative: total lampiran lewat batas -> ga bikin ZIP, balik ke Search Data (filter tetap) + pesan."""
    add_entry(registered_user, "Portal HR", [(sample_file_dict["pdf"], "hr.pdf")], make_file_storage)
    monkeypatch.setattr(main_routes, "EXPORT_ATTACHMENT_MAX_BYTES", 1)
    response = logged_in_client.get(ZIP_URL + "?q=portal")
    assert response.status_code == 302
    assert response.headers["Location"] == "/entries/?q=portal#daftar_link"
    assert "Attachments are too large" in logged_in_client.get(response.headers["Location"]).get_data(as_text=True)


def test_table_payload_has_zip_url(logged_in_client, registered_user, category_dict, make_file_storage, read_entry_table):
    """Positive: tombol Export di Search Data dapet URL ZIP dgn filter yg sama."""
    add_entry(registered_user, "Portal HR", [], make_file_storage)
    payload = read_entry_table(logged_in_client, "/entries/?run=1&q=portal")
    assert payload["export_attachment_url"] == "/export/attachments?run=1&q=portal"
