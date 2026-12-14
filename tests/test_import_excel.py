"""Test import link dari Excel."""
import io

from openpyxl import Workbook, load_workbook

from app.extensions import db
from app.models import AccessEntry, AuditLog, Category
from app.services import import_service
from app.services.access_entry_service import create_access_entry
from app.services.category_service import build_category_label, create_category, create_sub_category
from app.utils.constants import AUDIT_ACTION_CREATE, AUDIT_ACTION_IMPORT
from tests.conftest import build_office_zip_bytes
from tests.test_entry_routes import build_service_dict

HEADER_LIST = ["Title", "Type", "Folder", "URL", "Address", "Port", "Username", "Access Note", "Description"]


def build_xlsx(row_list, header_list=HEADER_LIST):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(header_list)
    for row in row_list:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def post_import(client, content_bytes, filename="links.xlsx", is_create_category=False):
    data = {"import_file": (io.BytesIO(content_bytes), filename)}
    if is_create_category:
        data["create_category"] = "1"
    return client.post("/entries/import", data=data, content_type="multipart/form-data")


def count_entry():
    return db.session.execute(db.select(db.func.count(AccessEntry.id))).scalar()


def web_row(title, url, **override):
    row = {"Title": title, "Type": "Web", "Folder": "", "URL": url, "Address": "", "Port": "", "Username": "",
           "Access Note": "", "Description": ""}
    row.update(override)
    return [row[header] for header in HEADER_LIST]


def make_office_folder(user):
    """Helper: folder Kantor › SAP punya user."""
    office = create_category(user, {"name": "Kantor", "description": ""})
    return create_sub_category(user, office, {"name": "SAP", "description": ""})


def test_template_download_has_columns_types_and_folders(logged_in_client, registered_user, category_dict):
    """Positive: template berisi judul kolom yg dipake import + daftar type + folder yg bisa dipake (Public ga, user biasa)."""
    make_office_folder(registered_user)
    response = logged_in_client.get("/entries/import/template")
    assert response.status_code == 200 and "attachment" in response.headers["Content-Disposition"]
    workbook = load_workbook(io.BytesIO(response.data))
    assert workbook.sheetnames == ["Data", "Example", "Guide", "Types", "Folders"]
    header_list = [cell.value for cell in workbook["Data"][5]]
    # kolom terakhir Row check (rumus pengecek baris), diabaikan import
    assert header_list == ["Title *", "Type *"] + HEADER_LIST[2:] + ["Row check"]
    type_list = [row[0] for row in workbook["Types"].iter_rows(min_row=6, max_row=9, values_only=True)]
    assert type_list == ["Web", "Application", "Network", "General"]
    folder_list = [row[0] for row in workbook["Folders"].iter_rows(min_row=6, values_only=True)]
    assert folder_list == ["Kantor", "Kantor › SAP"]
    validation_range_list = [str(validation.sqref) for validation in workbook["Data"].data_validations.dataValidation]
    assert "B6:B505" in validation_range_list and "C6:C505" in validation_range_list
    guide_text = " ".join(str(cell) for row in workbook["Guide"].iter_rows(values_only=True) for cell in row if cell)
    assert "only admins can import into it" in guide_text


def test_template_columns_follow_type(logged_in_client, category_dict):
    """Positive + negative: kolom yg ngikut Type dikunci per baris sesuai aturan form, matriks Types sama dgn aturannya."""
    workbook = load_workbook(io.BytesIO(logged_in_client.get("/entries/import/template").data))
    validation_dict = {str(validation.sqref): validation for validation in workbook["Data"].data_validations.dataValidation}
    url_validation = validation_dict["D6:D505"]
    assert url_validation.type == "custom" and '$B6="Web"' in url_validation.formula1 and '$B6="Application"' in url_validation.formula1
    assert '$B6="General"' not in url_validation.formula1 and '$B6="Network"' not in url_validation.formula1
    assert "Required for Web" in url_validation.prompt
    assert "65535" in validation_dict["F6:F505"].formula1
    # abu (ga dipake) / kuning (wajib) per baris
    assert len(workbook["Data"].conditional_formatting) >= 5
    matrix = {row[0]: row[2:7] for row in workbook["Types"].iter_rows(min_row=6, max_row=9, values_only=True)}
    assert matrix["Web"] == ("Required", "-", "-", "Optional", "Optional")
    assert matrix["Network"] == ("-", "Required", "Optional", "Optional", "Optional")
    assert matrix["General"] == ("-", "-", "-", "-", "-")


def test_template_row_check_and_example_sheet(logged_in_client, registered_user, category_dict):
    """Positive: tiap baris punya rumus Row check + ringkasan di kop; sheet Example keisi tapi ga ikut ke-import."""
    template_bytes = logged_in_client.get("/entries/import/template").data
    workbook = load_workbook(io.BytesIO(template_bytes))
    row_check = workbook["Data"]["J6"].value
    assert row_check.startswith('=IF(COUNTA(A6:I6)=0,""') and "✓ Ready" in row_check
    assert '"Remove URL (not used by "&B6&")"' in row_check and '"URL is required for "&B6' in row_check
    assert workbook["Data"]["J505"].value.startswith('=IF(COUNTA(A505:I505)=0')
    assert workbook["Data"]["I2"].value == '=COUNTIF(J6:J505,"✓ Ready")'
    example_title_list = [row[0] for row in workbook["Example"].iter_rows(min_row=6, max_row=9, values_only=True)]
    assert example_title_list == ["HR Portal", "SAP GUI Production", "Core Switch Lt. 2", "Vendor Support Hotline"]
    # template kosong (sheet Example keisi) tetep ga ada yg ke-import
    assert "no data to import" in post_import(logged_in_client, template_bytes).get_data(as_text=True)
    assert count_entry() == 0


def test_admin_template_lists_public_folder(admin_client, category_dict):
    """Positive: template admin bisa milih folder Public."""
    workbook = load_workbook(io.BytesIO(admin_client.get("/entries/import/template").data))
    assert "Public" in [row[0] for row in workbook["Folders"].iter_rows(min_row=6, values_only=True)]


def test_filled_official_template_imports(logged_in_client, registered_user, category_dict):
    """Positive: template resmi (header di bawah kop) diisi pake nilai dropdown -> ke-import sebagai Private."""
    sap = make_office_folder(registered_user)
    workbook = load_workbook(io.BytesIO(logged_in_client.get("/entries/import/template").data))
    sheet = workbook["Data"]
    for column_index, value in enumerate(["SAP Prod", "Web", "Kantor › SAP", "https://sap.spindo.com", "", None, "", "", ""], start=1):
        sheet.cell(row=6, column=column_index, value=value)
    buffer = io.BytesIO()
    workbook.save(buffer)
    response = post_import(logged_in_client, buffer.getvalue(), "ALR_import_template.xlsx")
    assert response.status_code == 302, response.get_data(as_text=True)[:2000]
    entry = db.session.execute(db.select(AccessEntry)).scalar_one()
    assert (entry.title, entry.category_id, entry.visibility, entry.user_id) == ("SAP Prod", sap.id, "private", registered_user.id)


def test_empty_official_template_has_nothing_to_import(logged_in_client, category_dict):
    """Negative: template belum diisi (ga ada baris contoh yg ikut ke-import) -> pesan jelas, ga ada yg kesimpen."""
    template_bytes = logged_in_client.get("/entries/import/template").data
    assert "no data to import" in post_import(logged_in_client, template_bytes).get_data(as_text=True)
    assert count_entry() == 0


def test_import_creates_all_rows_with_access_note(logged_in_client, registered_user, category_dict):
    """Positive: semua baris bener -> kesimpen semua (milik yg upload), access note kesimpen, kecatat audit."""
    sap = make_office_folder(registered_user)
    content = build_xlsx([
        web_row("Portal HR", "https://hr.spindo.com", **{"Access Note": "Login via SSO"}),
        web_row("SAP Prod", "https://sap.spindo.com", Folder="kantor > sap"),
        ["Switch Core", "network", "", "", "10.0.0.2", 22, "admin", "", ""],
    ])
    response = post_import(logged_in_client, content)
    assert response.status_code == 302 and "/entries/" in response.location
    entry_list = db.session.execute(db.select(AccessEntry).order_by(AccessEntry.id)).scalars().all()
    assert [(entry.title, entry.user_id) for entry in entry_list] == [
        ("Portal HR", registered_user.id), ("SAP Prod", registered_user.id), ("Switch Core", registered_user.id),
    ]
    assert {entry.visibility for entry in entry_list} == {"private"}
    assert entry_list[0].category_id is None and entry_list[1].category_id == sap.id
    assert entry_list[2].entry_type == "Network" and entry_list[2].port == 22
    assert entry_list[0].access_note == "Login via SSO"
    import_log = db.session.execute(db.select(AuditLog).filter_by(action=AUDIT_ACTION_IMPORT)).scalar_one()
    assert import_log.new_data == {"row_count": 3, "filename": "links.xlsx"}
    assert db.session.execute(db.select(db.func.count(AuditLog.id)).filter_by(action=AUDIT_ACTION_CREATE)).scalar() >= 3


def test_one_bad_row_imports_nothing(logged_in_client, category_dict):
    """Negative: 1 baris salah (Web tanpa URL) -> ga ada yg disimpen, error nyebut nomor baris Excel."""
    content = build_xlsx([web_row("Bagus", "https://ok.spindo.com"), web_row("Rusak", "")])
    response = post_import(logged_in_client, content)
    html_text = response.get_data(as_text=True)
    assert response.status_code == 200 and "Nothing was imported" in html_text
    assert "Row 3: URL is required" in html_text
    assert count_entry() == 0


def test_same_url_inside_file_and_database_allowed(logged_in_client, registered_user, category_dict):
    """Positive: URL kembar antar baris & sama dgn database boleh, asal Title beda."""
    create_access_entry(registered_user, build_service_dict("Web", title="Lama", url="https://lama.spindo.com"))
    content = build_xlsx([
        web_row("A", "https://baru.spindo.com"),
        web_row("B", "https://baru.spindo.com"),
        web_row("C", "https://lama.spindo.com"),
    ])
    post_import(logged_in_client, content)
    assert count_entry() == 4


def test_duplicate_title_inside_file_and_against_database(logged_in_client, registered_user, category_dict):
    """Negative: judul kembar di folder yg sama (antar baris & ke database) ditolak, URL beda pun."""
    create_access_entry(registered_user, build_service_dict("Web", title="Lama", url="https://lama.spindo.com"))
    content = build_xlsx([
        web_row("Baru", "https://a.spindo.com"),
        web_row("baru", "https://b.spindo.com"),
        web_row("LAMA", "https://c.spindo.com"),
    ])
    html_text = post_import(logged_in_client, content).get_data(as_text=True)
    assert "Row 3: Same Title as row 2" in html_text
    assert "Row 4: Title already used by other data in this folder" in html_text
    assert count_entry() == 1

def test_unknown_folder_and_bad_type(admin_client, category_dict):
    """Negative: folder ga dikenal / type aneh -> error jelas."""
    content = build_xlsx([web_row("A", "https://a.spindo.com", Folder="Ngasal"),
                          web_row("B", "https://b.spindo.com", Type="Rahasia")])
    html_text = post_import(admin_client, content).get_data(as_text=True)
    assert "Row 2: Unknown or inactive folder" in html_text and "tick &#34;Create folders" in html_text
    assert "Row 3: Unknown type &#34;Rahasia&#34;" in html_text


def test_inactive_category_rejected(logged_in_client, registered_user, category_dict):
    """Negative: folder nonaktif ga bisa dipake import (sama kayak form)."""
    printer = Category(name="Printer", user_id=registered_user.id, is_active=False)
    db.session.add(printer)
    db.session.commit()
    content = build_xlsx([["Printer Lt 2", "General", "Printer", "", "", "", "", "", ""]])
    assert "Unknown or inactive folder" in post_import(logged_in_client, content).get_data(as_text=True)


def test_user_cannot_import_into_public_folder(logged_in_client, category_dict):
    """Negative (security): user biasa ga bisa naruh link di folder Public lewat import."""
    content = build_xlsx([web_row("Nyusup", "https://nyusup.spindo.com", Folder="Public")])
    assert "Unknown or inactive folder" in post_import(logged_in_client, content).get_data(as_text=True)
    assert count_entry() == 0


def test_dangerous_or_wrong_files_rejected(logged_in_client, category_dict, sample_file_dict):
    """Negative (security): bukan .xlsx, exe diganti nama, & xlsx bermakro ditolak sebelum dibaca."""
    assert "Upload the .xlsx file" in post_import(logged_in_client, b"a,b", "links.csv").get_data(as_text=True)
    assert "File rejected" in post_import(logged_in_client, sample_file_dict["exe"]).get_data(as_text=True)
    macro_xlsx = build_office_zip_bytes("xl/", has_macro=True)
    assert "File rejected" in post_import(logged_in_client, macro_xlsx).get_data(as_text=True)
    assert count_entry() == 0


def test_missing_columns_and_empty_file(logged_in_client, category_dict):
    """Negative: kolom wajib ga ada / file kosong -> pesan jelas."""
    no_type = build_xlsx([["A", "https://a.spindo.com"]], header_list=["Title", "URL"])
    assert "Missing column(s): Type" in post_import(logged_in_client, no_type).get_data(as_text=True)
    assert "no data to import" in post_import(logged_in_client, build_xlsx([])).get_data(as_text=True)


def test_row_limit(logged_in_client, category_dict, monkeypatch):
    """Negative: lewat batas baris -> ditolak semua (biar server ga berat)."""
    monkeypatch.setattr(import_service, "IMPORT_MAX_ROW_COUNT", 2)
    content = build_xlsx([web_row(f"L{index}", f"https://l{index}.spindo.com") for index in range(3)])
    assert "Up to 2 data per import" in post_import(logged_in_client, content).get_data(as_text=True)
    assert count_entry() == 0


def test_import_requires_login(client):
    """Negative: belum login ga bisa import / download template."""
    assert "/auth/login" in client.get("/entries/import").location
    assert "/auth/login" in client.get("/entries/import/template").location


def test_filled_column_not_used_by_category_is_rejected(logged_in_client, category_dict):
    """Negative (data hilang): access note di baris General & URL di baris Network ditolak, bukan dibuang diem-diem."""
    general_row = web_row("Catatan", "", Type="General", **{"Access Note": "Login via SSO"})
    network_row = web_row("Switch", "https://switch.spindo.com", Type="Network", Address="10.0.0.9")
    response = post_import(logged_in_client, build_xlsx([general_row, network_row]))
    html_text = response.get_data(as_text=True)
    assert "Row 2: Access Note is not used by type General" in html_text
    assert "Row 3: URL is not used by type Network" in html_text
    assert count_entry() == 0


def test_import_query_count_does_not_grow_per_row(app, registered_user, category_dict):
    """Positive (efisiensi, temuan audit): cek duplikat & simpan dikerjain sekaligus, bukan beberapa query per baris."""
    from sqlalchemy import event
    from werkzeug.datastructures import FileStorage

    def count_statement(row_count):
        content = build_xlsx([web_row(f"Link {row_count}-{index}", f"https://q{row_count}-{index}.spindo.com")
                              for index in range(row_count)])
        counter = [0]
        def on_execute(_conn, _cursor, statement, *_):
            # cuma SELECT yg dihitung: INSERT digabung atau nggak tergantung database (PostgreSQL digabung, SQLite nggak)
            counter[0] += statement.lstrip().upper().startswith("SELECT")
        event.listen(db.engine, "before_cursor_execute", on_execute)
        try:
            import_service.import_entries(registered_user, FileStorage(stream=io.BytesIO(content), filename="x.xlsx"))
        finally:
            event.remove(db.engine, "before_cursor_execute", on_execute)
        return counter[0]

    with app.test_request_context("/"):
        # pemanasan: import pertama ngisi cache kategori, abis commit data user dibaca ulang sekali
        count_statement(1)
        small, large = count_statement(10), count_statement(60)
    # 50 baris tambahan ga boleh nambah query baca sama sekali
    assert large == small, (small, large)


def test_admin_import_keeps_public(admin_client, admin_user, category_dict):
    """Positive: admin boleh import link ke folder Public -> link-nya Public."""
    response = post_import(admin_client, build_xlsx([web_row("Portal Umum", "https://umum.spindo.com", Folder="public")]))
    assert response.status_code == 302
    assert db.session.execute(db.select(AccessEntry.visibility)).scalar_one() == "public"


# FOLDER BARU LEWAT IMPORT (centang "Create folders that don't exist yet")

def list_category_path(user):
    return sorted(build_category_label(category) for category in db.session.execute(
        db.select(Category).where(Category.user_id == user.id)).scalars())


def test_create_category_option_creates_missing_paths(logged_in_client, registered_user, category_dict):
    """Positive: opsi create folder bikin jalur folder yg belum ada."""
    content = build_xlsx([
        web_row("Absensi", "https://absensi.spindo.com", Folder="HR > Absensi"),
        web_row("Absensi 2", "https://absensi2.spindo.com", Folder="hr › absensi"),
        web_row("Server Proyek", "", Type="Application", Folder="Proyek X > Server", Address="10.9.9.9"),
    ])
    response = post_import(logged_in_client, content, is_create_category=True)
    assert response.status_code == 302
    assert list_category_path(registered_user) == ["HR", "HR › Absensi", "Proyek X", "Proyek X › Server"]
    category_by_title = {entry.title: build_category_label(entry.category)
                         for entry in db.session.execute(db.select(AccessEntry)).scalars()}
    assert category_by_title == {"Absensi": "HR › Absensi", "Absensi 2": "HR › Absensi", "Server Proyek": "Proyek X › Server"}
    category_log_count = db.session.execute(db.select(db.func.count(AuditLog.id)).where(
        AuditLog.entity_type == "categories", AuditLog.action == AUDIT_ACTION_CREATE)).scalar()
    assert category_log_count == 4
    html_text = logged_in_client.get(response.location).get_data(as_text=True)
    assert "3 data imported, 4 new folders: HR, HR › Absensi, Proyek X and 1 more" in html_text


def test_new_folder_rolled_back_when_type_rule_fails(logged_in_client, registered_user, category_dict):
    """Negative: link Web tanpa URL di folder baru -> ditolak, folder barunya ikut batal."""
    content = build_xlsx([web_row("Tanpa URL", "", Folder="HR > Absensi")])
    html_text = post_import(logged_in_client, content, is_create_category=True).get_data(as_text=True)
    assert "Row 2: URL is required" in html_text
    assert list_category_path(registered_user) == [] and count_entry() == 0


def test_bad_row_rolls_back_new_categories(logged_in_client, registered_user, category_dict):
    """Negative: 1 baris lain salah -> ga ada link & ga ada folder baru yg kesimpen."""
    content = build_xlsx([web_row("Absensi", "https://absensi.spindo.com", Folder="HR > Absensi"),
                          web_row("Rusak", "")])
    html_text = post_import(logged_in_client, content, is_create_category=True).get_data(as_text=True)
    assert "Nothing was imported" in html_text and "Row 3: URL is required" in html_text
    assert list_category_path(registered_user) == [] and count_entry() == 0
    assert 'name="create_category" value="1" checked' in html_text


def test_option_off_never_creates_category(logged_in_client, registered_user, category_dict):
    """Negative: ga dicentang -> folder baru ga dibikin, baris ditolak (typo ga jadi folder sampah)."""
    content = build_xlsx([web_row("Absensi", "https://absensi.spindo.com", Folder="HR > Absnsi")])
    html_text = post_import(logged_in_client, content).get_data(as_text=True)
    assert "Unknown or inactive folder &#34;HR &gt; Absnsi&#34;" in html_text
    assert list_category_path(registered_user) == [] and count_entry() == 0


def test_create_category_follows_category_rules(logged_in_client, registered_user, category_dict):
    """Negative: folder dari import ikut aturan menu Folders."""
    db.session.add(Category(name="Printer", user_id=registered_user.id, is_active=False))
    db.session.commit()
    content = build_xlsx([
        web_row("Dalam", "https://dalam.spindo.com", Folder="HR > A1 > B2 > C3"),
        web_row("Pendek", "https://pendek.spindo.com", Folder="X"),
        web_row("Panjang", "https://panjang.spindo.com", Folder="HR > " + "N" * 51),
        web_row("Printer", "https://printer.spindo.com", Folder="Printer > Lantai 2"),
    ])
    html_text = post_import(logged_in_client, content, is_create_category=True).get_data(as_text=True)
    assert "Row 2: Can&#39;t create folder &#34;HR › A1 › B2 › C3&#34;: Folders can be at most 3 levels deep" in html_text
    assert "Row 3: Can&#39;t create folder &#34;X&#34;: Folder name must be at least 2 characters" in html_text
    assert "Row 4: Can&#39;t create folder" in html_text and "at most 50 characters" in html_text
    assert "Row 5: Can&#39;t create folder &#34;Printer&#34;: Folder &#34;Printer&#34; already exists at this level" in html_text
    assert list_category_path(registered_user) == ["Printer"] and count_entry() == 0


def test_template_category_dropdown_only_warns(logged_in_client, registered_user, category_dict):
    """Positive: dropdown Folder di template cuma peringatan (jalur folder baru tetep bisa diketik), Type ditolak kalau ngasal."""
    make_office_folder(registered_user)
    workbook = load_workbook(io.BytesIO(logged_in_client.get("/entries/import/template").data))
    validation_dict = {str(validation.sqref)[0]: validation for validation in workbook["Data"].data_validations.dataValidation}
    assert validation_dict["C"].errorStyle == "warning"
    assert validation_dict["B"].errorStyle != "warning"
