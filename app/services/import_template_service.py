"""Template import Excel (sheet Data, Guide, Types, Folders)."""
from io import BytesIO

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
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
from app.utils.constants import (
    ACCESS_FIELD_LIST,
    CATEGORY_SPECIFIC_FIELD_LIST,
    IMPORT_MAX_ROW_COUNT,
    MAX_TITLE_LENGTH,
    TYPE_DESCRIPTION_DICT,
    TYPE_LIST,
)

HEADER_ROW = 5
FIRST_DATA_ROW = HEADER_ROW + 1
FIELD_LABEL_DICT = {"url": "URL", "address": "Address", "port": "Port", "username": "Username", "access_note": "Access Note"}
# kolom yg dipake/wajibnya ngikut Type (sisanya dipake semua type)
TYPE_FIELD_LIST = CATEGORY_SPECIFIC_FIELD_LIST + ACCESS_FIELD_LIST
# warna penanda per baris ngikut Type: abu = ga dipake, kuning = wajib & masih kosong, merah = ga dipake tapi keisi
UNUSED_COLOR = "D0D0D0"
REQUIRED_COLOR = "FFF2CC"
WRONG_COLOR = "F8D7DA"
UNUSED_FILL = PatternFill("solid", fgColor=UNUSED_COLOR, bgColor=UNUSED_COLOR)
REQUIRED_FILL = PatternFill("solid", fgColor=REQUIRED_COLOR, bgColor=REQUIRED_COLOR)
WRONG_FILL = PatternFill("solid", fgColor=WRONG_COLOR, bgColor=WRONG_COLOR)
QUICK_START_LIST = [
    "Pick the Type of each row first (dropdown in the Type column). It decides which columns you fill.",
    "Fill the white cells. Yellow cells are still empty but required for that Type; grey cells are not used by "
    "that Type, so leave them empty (Excel blocks typing there, and a red cell will be rejected).",
    "Pick a Folder from the dropdown (optional), then save the file and upload it on the Import Data screen.",
]
RULE_LIST = [
    "Fill one data per row on the Data sheet, starting right below the header.",
    f"Up to {IMPORT_MAX_ROW_COUNT} data per file. Empty rows are skipped.",
    "Every row is checked with the same rules as Add Data. If any row has an error, nothing is imported; "
    "fix the rows listed on screen and upload again.",
    "Data whose Title (upper/lower case is ignored) already exists in the same folder, or "
    "appears twice in the same folder in the file, is rejected. The same title in a different "
    "folder is allowed, and the same URL or Address may be used by several data.",
    "A folder not listed on the Folders sheet is created as your own folder only if you tick "
    "\"Create folders that don't exist yet\" when importing; otherwise the row is rejected.",
    "Data in the Public folder can be viewed by every account; only admins can import into it. Other data is only visible to you.",
    "You become the owner of every imported data.",
]


def describe_field_type(field):
    """Type yg make field ini & yg wajibin. Return (list dipake, list wajib)."""
    used_list, required_list = [], []
    for entry_type in TYPE_LIST:
        rule = get_type_rule(entry_type)
        if field in rule["field_list"] or (field in ACCESS_FIELD_LIST and rule["has_access_field"]):
            used_list.append(entry_type)
        if field in rule["required_field_list"]:
            required_list.append(entry_type)
    return used_list, required_list


def build_type_condition(type_list, type_cell):
    """Rumus Excel: Type di baris ini salah satu dari type_list (perbandingan Excel ga peduli huruf besar/kecil)."""
    return "OR(" + ",".join(f'{type_cell}="{entry_type}"' for entry_type in type_list) + ")" if type_list else "FALSE"


def add_type_rule(sheet, column, letter_dict, last_row):
    """Kolom yg ngikut Type: warna abu/kuning/merah + validasi biar ga bisa diketik kalau Type-nya ga make kolom ini."""
    letter = letter_dict[column.key]
    cell = f"{letter}{FIRST_DATA_ROW}"
    type_cell = f"${letter_dict['entry_type']}{FIRST_DATA_ROW}"
    cell_range = f"{cell}:{letter}{last_row}"
    used_list, required_list = describe_field_type(column.key)
    is_unused = f'AND({type_cell}<>"",NOT({build_type_condition(used_list, type_cell)}))'
    sheet.conditional_formatting.add(cell_range, FormulaRule(formula=[f'AND({is_unused},{cell}<>"")'], fill=WRONG_FILL,
                                                             font=Font(color=COLOR_RED, bold=True), stopIfTrue=True))
    sheet.conditional_formatting.add(cell_range, FormulaRule(formula=[is_unused], fill=UNUSED_FILL, stopIfTrue=True))
    if required_list:
        sheet.conditional_formatting.add(cell_range, FormulaRule(
            formula=[f'AND({cell}="",{build_type_condition(required_list, type_cell)})'], fill=REQUIRED_FILL))

    allowed = f'OR({type_cell}="",{build_type_condition(used_list, type_cell)})'
    used_text = ", ".join(used_list) or "no type"
    error = f"{column.header} is not used by this Type (only by {used_text}). Leave it empty or change the Type."
    formula = allowed
    if column.key == "port":
        formula = f"AND({allowed},ISNUMBER({cell}),{cell}>=1,{cell}<=65535,{cell}=INT({cell}))"
        error = f"Port must be a number from 1 to 65535, and is only used by {used_text}."
    prompt = f"Used by: {used_text}." + (f" Required for {', '.join(required_list)}." if required_list else "")
    add_validation(sheet, DataValidation(
        type="custom", formula1=formula, allow_blank=True, showErrorMessage=True, errorTitle=f"{column.header} not allowed",
        error=error, showInputMessage=True, promptTitle=column.header, prompt=prompt,
    ), letter, last_row)


def add_row_required_rule(sheet, letter, first_letter, last_letter, last_row):
    """Title/Type kosong padahal baris udah mulai diisi -> kuning."""
    cell = f"{letter}{FIRST_DATA_ROW}"
    row_range = f"${first_letter}{FIRST_DATA_ROW}:${last_letter}{FIRST_DATA_ROW}"
    sheet.conditional_formatting.add(f"{cell}:{letter}{last_row}", FormulaRule(
        formula=[f'AND({cell}="",COUNTA({row_range})>0)'], fill=REQUIRED_FILL))


def write_sheet_note(sheet, row, last_column, text):
    """Satu baris keterangan abu-abu selebar tabel."""
    sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_column)
    write_cell(sheet, row, 1, text, font=make_font(9, is_italic=True, color=COLOR_GRAY_TEXT),
               alignment=Alignment(vertical="center"))


def build_link_sheet(sheet, category_count, column_list):
    """Sheet isian: kop, header (+ catatan di tiap judul), 500 baris bergaris, dropdown & batas angka."""
    last_column = len(column_list)
    last_row = FIRST_DATA_ROW + IMPORT_MAX_ROW_COUNT - 1
    sheet.title = "Data"
    sheet.sheet_properties.tabColor = COLOR_RED
    sheet.sheet_view.showGridLines = False
    write_letterhead(sheet, 1, last_column, "Access Data Import", f"{REPORT_SUBTITLE}  |  Import template")
    write_sheet_note(sheet, 4, last_column - 2,
                     "Pick the Type first: unused columns turn grey, required ones yellow. * = always required. "
                     "Click a cell or hover a column title for help.")
    for column_index, (text, fill) in enumerate([("Grey = not used by the Type", UNUSED_FILL),
                                                 ("Yellow = required, still empty", REQUIRED_FILL)], start=last_column - 1):
        write_cell(sheet, 4, column_index, text, font=make_font(9, is_bold=True), fill=fill, border=CELL_BORDER,
                   alignment=Alignment(horizontal="center", vertical="center"))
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
    first_letter, last_letter = get_column_letter(1), get_column_letter(last_column)
    add_validation(sheet, DataValidation(
        type="textLength", operator="lessThanOrEqual", formula1=str(MAX_TITLE_LENGTH), allow_blank=True,
        showErrorMessage=True, errorTitle="Title too long", error=f"Title is at most {MAX_TITLE_LENGTH} characters.",
        showInputMessage=True, promptTitle="Title (required)", prompt=f"Name of the data, max {MAX_TITLE_LENGTH} characters.",
    ), column_letter_dict["title"], last_row)
    for key in ("title", "entry_type"):
        add_row_required_rule(sheet, column_letter_dict[key], first_letter, last_letter, last_row)
    if category_count:
        category_list_validation = DataValidation(
            type="list", formula1=f"=Folders!$A${FIRST_DATA_ROW}:$A${FIRST_DATA_ROW + category_count - 1}",
            # cuma peringatan (bukan tolak) biar jalur folder baru tetep bisa diketik
            allow_blank=True, showErrorMessage=True, errorStyle="warning", errorTitle="New folder?",
            error="This folder is not in the list. It is created only if you tick \"Create folders that don't exist yet\" when importing.",
            showInputMessage=True, promptTitle="Folder (optional)", prompt="Pick from the list. Empty = no folder.",
        )
        add_validation(sheet, category_list_validation, column_letter_dict["category"], last_row)
    type_validation = DataValidation(
        type="list", formula1=f'"{",".join(TYPE_LIST)}"', allow_blank=True, showErrorMessage=True,
        errorTitle="Invalid type", error=f"Choose {', '.join(TYPE_LIST)}.",
        showInputMessage=True, promptTitle="Type (required)", prompt="Pick this first: it decides which columns of this row you fill.",
    )
    add_validation(sheet, type_validation, column_letter_dict["entry_type"], last_row)
    for column in column_list:
        if column.key in TYPE_FIELD_LIST:
            add_type_rule(sheet, column, column_letter_dict, last_row)

    sheet.freeze_panes = f"A{FIRST_DATA_ROW}"
    # file dibuka langsung di sel isian pertama
    sheet.sheet_view.selection[0].activeCell = f"A{FIRST_DATA_ROW}"
    sheet.sheet_view.selection[0].sqref = f"A{FIRST_DATA_ROW}"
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
    for letter, width in zip("ABCDE", [16, 14, 24, 52, 24]):
        sheet.column_dimensions[letter].width = width
    write_letterhead(sheet, 1, 5, "How to Fill the Template", f"{REPORT_SUBTITLE}  |  Import guide")
    write_table_header(sheet, HEADER_ROW, 1, ["Column", "Required", "Used by Type", "What to fill", "Example"])
    for offset, column in enumerate(column_list):
        # contoh angka (Port) ditulis sebagai angka, biar Excel ga ngasih tanda "number stored as text"
        example = int(column.example) if column.example.isdigit() else column.example
        if column.key in TYPE_FIELD_LIST:
            used_list, required_list = describe_field_type(column.key)
            required_text = f"For {', '.join(required_list)}" if required_list else "No"
            used_text = ", ".join(used_list) or "-"
        else:
            required_text, used_text = "Yes" if column.is_required else "No", "All types"
        write_body_row(sheet, FIRST_DATA_ROW + offset, [column.header, required_text, used_text, column.guide, example], offset % 2)
        if required_text != "No":
            sheet.cell(row=FIRST_DATA_ROW + offset, column=2).font = make_font(10, is_bold=True, color=COLOR_RED)
    next_row = write_numbered_list(sheet, FIRST_DATA_ROW + len(column_list) + 1, "Quick start", QUICK_START_LIST)
    last_row = write_numbered_list(sheet, next_row + 1, "Import rules", rule_list)
    setup_print(sheet, 5, last_row, "portrait", title_row=HEADER_ROW)


def write_numbered_list(sheet, title_row, title, text_list):
    """Judul bagian + daftar bernomor selebar tabel Guide. Return baris terakhir."""
    write_section_title(sheet, title_row, 1, title)
    for offset, text in enumerate(text_list, start=1):
        row = title_row + offset
        sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=5)
        # sel gabungan ga bisa auto-tinggi di Excel: tinggi dihitung dari panjang teks (± 140 huruf per baris)
        sheet.row_dimensions[row].height = 16 * (len(text) // 140 + 1)
        write_cell(sheet, row, 1, f"{offset}.  {text}", font=make_font(10), alignment=Alignment(wrap_text=True, vertical="top"))
    return title_row + len(text_list)


def build_type_sheet(sheet):
    """Matriks type x kolom: Required / Optional / - (ga dipake, abu)."""
    sheet.title = "Types"
    sheet.sheet_view.showGridLines = False
    last_column = 2 + len(TYPE_FIELD_LIST)
    for index, width in enumerate([16, 40] + [14] * len(TYPE_FIELD_LIST), start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    write_letterhead(sheet, 1, last_column, "Types", f"{REPORT_SUBTITLE}  |  Which columns each Type uses")
    write_table_header(sheet, HEADER_ROW, 1, ["Type", "Description"] + [FIELD_LABEL_DICT[field] for field in TYPE_FIELD_LIST])
    for offset, entry_type in enumerate(TYPE_LIST):
        row = FIRST_DATA_ROW + offset
        write_body_row(sheet, row, [entry_type, TYPE_DESCRIPTION_DICT[entry_type]], offset % 2)
        for column_index, field in enumerate(TYPE_FIELD_LIST, start=3):
            used_list, required_list = describe_field_type(field)
            if entry_type in required_list:
                value, font, fill = "Required", make_font(10, is_bold=True, color=COLOR_RED), REQUIRED_FILL
            elif entry_type in used_list:
                value, font, fill = "Optional", make_font(10), BAND_FILL if offset % 2 else None
            else:
                value, font, fill = "-", make_font(10, color=COLOR_GRAY_TEXT), UNUSED_FILL
            write_cell(sheet, row, column_index, value, font=font, fill=fill, border=CELL_BORDER,
                       alignment=Alignment(horizontal="center", vertical="top"))
    note_row = FIRST_DATA_ROW + len(TYPE_LIST) + 1
    sheet.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=last_column)
    write_cell(sheet, note_row, 1, "Title and Type are required for every Type; Folder and Description are optional for every Type.",
               font=make_font(9, is_italic=True, color=COLOR_GRAY_TEXT))
    setup_print(sheet, last_column, note_row, "landscape", title_row=HEADER_ROW)


def build_folder_sheet(sheet, category_list):
    """Daftar folder aktif yg bisa user pake (sumber dropdown kolom Folder di sheet Data)."""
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
    workbook.properties.title = "Access Data Import Template"
    build_link_sheet(workbook.active, len(category_list), IMPORT_COLUMN_LIST)
    build_guide_sheet(workbook.create_sheet(), IMPORT_COLUMN_LIST, RULE_LIST)
    build_type_sheet(workbook.create_sheet())
    build_folder_sheet(workbook.create_sheet(), category_list)
    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return buffer
