"""Template import Excel (sheet Links, Guide, Types, Folders)."""
from io import BytesIO

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from app.services.access_entry_service import get_type_rule
from app.services.category_service import build_category_label, list_usable_category
from app.services.export_service import (
    BAND_FILL,
    CELL_BORDER,
    COLOR_GRAY_TEXT,
    COLOR_RED,
    DETAIL_TEXT_ALIGNMENT,
    REPORT_SUBTITLE,
    make_font,
    setup_print,
    write_cell,
    write_letterhead,
    write_section_title,
    write_table_header,
)
from app.services.import_service import IMPORT_COLUMN_LIST
from app.utils.constants import IMPORT_MAX_ROW_COUNT, TYPE_DESCRIPTION_DICT, TYPE_LIST

HEADER_ROW = 5
FIRST_DATA_ROW = HEADER_ROW + 1
FIELD_LABEL_DICT = {"url": "URL", "address": "Address", "port": "Port"}
RULE_LIST = [
    "Fill one link per row on the Links sheet, starting right below the header.",
    f"Up to {IMPORT_MAX_ROW_COUNT} links per file. Empty rows are skipped.",
    "Every row is checked with the same rules as Add Link. If any row has an error, nothing is imported; "
    "fix the rows listed on screen and upload again.",
    "A link whose Title (upper/lower case is ignored) already exists in the same folder, or "
    "appears twice in the same folder in the file, is rejected. The same title in a different "
    "folder is allowed, and the same URL or Address may be used by several links.",
    "A folder not listed on the Folders sheet is created as your own folder only if you tick "
    "\"Create folders that don't exist yet\" when importing; otherwise the row is rejected.",
    "Links in the Public folder can be viewed by every account; only admins can import into it. Other links are only visible to you.",
    "You become the owner of every imported link.",
]


def write_sheet_note(sheet, row, last_column, text):
    """Satu baris keterangan abu-abu selebar tabel."""
    sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_column)
    write_cell(sheet, row, 1, text, font=make_font(9, is_italic=True, color=COLOR_GRAY_TEXT),
               alignment=Alignment(vertical="center"))


def build_link_sheet(sheet, category_count, column_list):
    """Sheet isian: kop, header (+ catatan di tiap judul), 500 baris bergaris, dropdown & batas angka."""
    last_column = len(column_list)
    last_row = FIRST_DATA_ROW + IMPORT_MAX_ROW_COUNT - 1
    sheet.title = "Links"
    sheet.sheet_properties.tabColor = COLOR_RED
    sheet.sheet_view.showGridLines = False
    write_letterhead(sheet, 1, last_column, "Access Link Import", f"{REPORT_SUBTITLE}  |  Import template")
    write_sheet_note(sheet, 4, last_column,
                     "Fill one link per row below. * = required. Hover a column title for help, see the Guide sheet for examples.")
    write_table_header(sheet, HEADER_ROW, 1, [column.header + (" *" if column.is_required else "") for column in column_list])

    for index, column in enumerate(column_list, start=1):
        letter = get_column_letter(index)
        sheet.column_dimensions[letter].width = column.width
        header_cell = sheet.cell(row=HEADER_ROW, column=index)
        header_cell.comment = Comment(f"{column.guide}\nExample: {column.example}", "ALR", width=260, height=90)
        if column.is_required:
            header_cell.font = make_font(10, is_bold=True, color="FFFFFF")
        # kolom teks dibikin format Text biar Excel ga ngubah isian (misal 0812... / tanggal)
        number_format = "0" if column.key == "port" else "@"
        for row in range(FIRST_DATA_ROW, last_row + 1):
            cell = sheet.cell(row=row, column=index)
            cell.border = CELL_BORDER
            cell.number_format = number_format
            cell.alignment = DETAIL_TEXT_ALIGNMENT if column.key != "port" else Alignment(horizontal="center", vertical="top")
            if (row - FIRST_DATA_ROW) % 2:
                cell.fill = BAND_FILL

    column_letter_dict = {column.key: get_column_letter(index) for index, column in enumerate(column_list, start=1)}
    if category_count:
        category_list_validation = DataValidation(
            type="list", formula1=f"=Folders!$A${FIRST_DATA_ROW}:$A${FIRST_DATA_ROW + category_count - 1}",
            # cuma peringatan (bukan tolak) biar jalur folder baru tetep bisa diketik
            allow_blank=True, showErrorMessage=True, errorStyle="warning", errorTitle="New folder?",
            error="This folder is not in the list. It is created only if you tick \"Create folders that don't exist yet\" when importing.",
        )
        add_validation(sheet, category_list_validation, column_letter_dict["category"], last_row)
    type_validation = DataValidation(
        type="list", formula1=f'"{",".join(TYPE_LIST)}"', allow_blank=True, showErrorMessage=True,
        errorTitle="Invalid type", error=f"Choose {', '.join(TYPE_LIST)}.",
    )
    add_validation(sheet, type_validation, column_letter_dict["entry_type"], last_row)
    port_validation = DataValidation(
        type="whole", operator="between", formula1="1", formula2="65535", allow_blank=True, showErrorMessage=True,
        errorTitle="Invalid port", error="Port must be a number from 1 to 65535.",
    )
    add_validation(sheet, port_validation, column_letter_dict["port"], last_row)

    sheet.freeze_panes = f"A{FIRST_DATA_ROW}"
    setup_print(sheet, last_column, last_row, "landscape", title_row=HEADER_ROW)


def add_validation(sheet, validation, column_letter, last_row):
    sheet.add_data_validation(validation)
    validation.add(f"{column_letter}{FIRST_DATA_ROW}:{column_letter}{last_row}")


def write_body_row(sheet, row, value_list, is_band):
    for offset, value in enumerate(value_list):
        write_cell(sheet, row, 1 + offset, value, font=make_font(10), border=CELL_BORDER,
                   alignment=DETAIL_TEXT_ALIGNMENT, fill=BAND_FILL if is_band else None)


def build_guide_sheet(sheet, column_list, rule_list):
    """Panduan: tabel kolom (wajib / cara isi / contoh) + aturan import."""
    sheet.title = "Guide"
    sheet.sheet_view.showGridLines = False
    for letter, width in zip("ABCD", [18, 11, 62, 26]):
        sheet.column_dimensions[letter].width = width
    write_letterhead(sheet, 1, 4, "How to Fill the Template", f"{REPORT_SUBTITLE}  |  Import guide")
    write_table_header(sheet, HEADER_ROW, 1, ["Column", "Required", "What to fill", "Example"])
    for offset, column in enumerate(column_list):
        # contoh angka (Port) ditulis sebagai angka, biar Excel ga ngasih tanda "number stored as text"
        example = int(column.example) if column.example.isdigit() else column.example
        write_body_row(sheet, FIRST_DATA_ROW + offset,
                       [column.header, "Yes" if column.is_required else "No", column.guide, example], offset % 2)
        if column.is_required:
            sheet.cell(row=FIRST_DATA_ROW + offset, column=2).font = make_font(10, is_bold=True, color=COLOR_RED)
    rule_row = FIRST_DATA_ROW + len(column_list) + 1
    write_section_title(sheet, rule_row, 1, "Import rules")
    for offset, rule_text in enumerate(rule_list, start=1):
        sheet.merge_cells(start_row=rule_row + offset, start_column=1, end_row=rule_row + offset, end_column=4)
        # sel gabungan ga bisa auto-tinggi di Excel: tinggi dihitung dari panjang teks (± 140 huruf per baris)
        sheet.row_dimensions[rule_row + offset].height = 16 * (len(rule_text) // 140 + 1)
        write_cell(sheet, rule_row + offset, 1, f"{offset}.  {rule_text}", font=make_font(10),
                   alignment=Alignment(wrap_text=True, vertical="top"))
    setup_print(sheet, 4, rule_row + len(rule_list), "portrait", title_row=HEADER_ROW)


def describe_type_rule(entry_type):
    """Field yg dipake & yg wajib buat type ini. Return (dipake, wajib)."""
    rule = get_type_rule(entry_type)
    used_list = [FIELD_LABEL_DICT[field] for field in rule["field_list"]]
    if rule["has_access_field"]:
        used_list += ["Username", "Access Note"]
    required_list = [FIELD_LABEL_DICT[field] for field in rule["required_field_list"]]
    return ", ".join(used_list) or "Title & Description only", ", ".join(required_list) or "-"


def build_type_sheet(sheet):
    """Daftar type + field yg dipake/wajib."""
    sheet.title = "Types"
    sheet.sheet_view.showGridLines = False
    for letter, width in zip("ABCD", [16, 40, 40, 18]):
        sheet.column_dimensions[letter].width = width
    write_letterhead(sheet, 1, 4, "Types", f"{REPORT_SUBTITLE}  |  Values for the Type column")
    write_table_header(sheet, HEADER_ROW, 1, ["Type", "Description", "Fields used", "Also required"])
    for offset, entry_type in enumerate(TYPE_LIST):
        used_text, required_text = describe_type_rule(entry_type)
        write_body_row(sheet, FIRST_DATA_ROW + offset, [entry_type, TYPE_DESCRIPTION_DICT[entry_type], used_text, required_text], offset % 2)
    setup_print(sheet, 4, FIRST_DATA_ROW + len(TYPE_LIST) - 1, "portrait", title_row=HEADER_ROW)


def build_folder_sheet(sheet, category_list):
    """Daftar folder aktif yg bisa user pake (sumber dropdown kolom Folder di sheet Links)."""
    sheet.title = "Folders"
    sheet.sheet_view.showGridLines = False
    sheet.column_dimensions["A"].width = 44
    write_letterhead(sheet, 1, 1, "Folders", f"{REPORT_SUBTITLE}  |  Values for the Folder column")
    write_table_header(sheet, HEADER_ROW, 1, ["Folder"])
    for offset, category in enumerate(category_list):
        write_body_row(sheet, FIRST_DATA_ROW + offset, [build_category_label(category)], offset % 2)
    sheet.freeze_panes = f"A{FIRST_DATA_ROW}"
    setup_print(sheet, 1, FIRST_DATA_ROW + max(len(category_list), 1) - 1, "portrait", title_row=HEADER_ROW)


def build_import_template(user):
    """File template siap download. Return BytesIO."""
    category_list = list_usable_category(user)
    workbook = Workbook()
    workbook.properties.title = "Access Link Import Template"
    build_link_sheet(workbook.active, len(category_list), IMPORT_COLUMN_LIST)
    build_guide_sheet(workbook.create_sheet(), IMPORT_COLUMN_LIST, RULE_LIST)
    build_type_sheet(workbook.create_sheet())
    build_folder_sheet(workbook.create_sheet(), category_list)
    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return buffer
