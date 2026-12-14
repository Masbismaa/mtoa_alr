"""Template import Excel (sheet Data, Guide, Types, Folders), tampilannya senada dgn web (navy + merah Spindo)."""
from io import BytesIO

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from app.services.access_entry_service import get_type_rule
from app.services.category_service import build_category_label, list_usable_category
from app.services.export_service import (
    COLOR_RED,
    CONFIDENTIAL_TEXT,
    REPORT_SUBTITLE,
    make_font,
    setup_print,
    write_cell,
    write_logo,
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

# header tetap di baris 5 (import nyari header di 10 baris pertama, file lama tetep kebaca)
HEADER_ROW = 5
FIRST_DATA_ROW = HEADER_ROW + 1
FIELD_LABEL_DICT = {"url": "URL", "address": "Address", "port": "Port", "username": "Username", "access_note": "Access Note"}
# kolom yg dipake/wajibnya ngikut Type (sisanya dipake semua type)
TYPE_FIELD_LIST = CATEGORY_SPECIFIC_FIELD_LIST + ACCESS_FIELD_LIST

# warna Spindo, sama dgn tema web (themes/spindo.css)
COLOR_NAVY = "14284B"
COLOR_ACCENT = "1F4B8F"
COLOR_SOFT = "EAF0F8"
COLOR_LINE = "C9D3E0"
COLOR_TEXT = "1D2D3E"
COLOR_MUTED = "5B6B7F"
COLOR_GREEN = "1E7B34"
NAVY_FILL = PatternFill("solid", fgColor=COLOR_NAVY)
SOFT_FILL = PatternFill("solid", fgColor=COLOR_SOFT)
LINE_SIDE = Side(style="thin", color=COLOR_LINE)
BODY_BORDER = Border(left=LINE_SIDE, right=LINE_SIDE, top=LINE_SIDE, bottom=LINE_SIDE)
HEADER_SIDE = Side(style="thin", color="3A5078")
HEADER_BORDER = Border(left=HEADER_SIDE, right=HEADER_SIDE, top=HEADER_SIDE, bottom=HEADER_SIDE)
BODY_ALIGNMENT = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
CENTER_ALIGNMENT = Alignment(horizontal="center", vertical="center", wrap_text=True)
DATA_ROW_HEIGHT = 20

# penanda per baris ngikut Type: arsir abu = ga dipake, kuning = wajib & masih kosong, merah = ga dipake tapi keisi
UNUSED_FILL = PatternFill("lightUp", fgColor="B8C2CF", bgColor="EEF1F5")
REQUIRED_FILL = PatternFill("solid", fgColor="FFF2CC", bgColor="FFF2CC")
WRONG_FILL = PatternFill("solid", fgColor="F8D7DA", bgColor="F8D7DA")
READY_FILL = PatternFill("solid", fgColor="E3F4E8", bgColor="E3F4E8")
READY_TEXT = "✓ Ready"
ROW_CHECK_HEADER = "Row check"
# sheet Example: satu baris contoh per type, urutannya sama dgn IMPORT_COLUMN_LIST
EXAMPLE_ROW_LIST = [
    ["HR Portal", "Web", "", "https://hr.spindo.com", "", "", "hr.admin", "Login via SSO", "Payroll & leave portal"],
    ["SAP GUI Production", "Application", "", "https://sap.spindo.com", "10.10.1.20", "", "sap.user", "Use SAP Logon pad", "ERP production"],
    ["Core Switch Lt. 2", "Network", "", "", "10.0.0.1", 22, "netadmin", "SSH from the ICT VLAN", "Core switch, 2nd floor"],
    ["Vendor Support Hotline", "General", "", "", "", "", "", "", "Call 1500-123, ask for the ICT account"],
]
QUICK_START_LIST = [
    "Choose the Type of each row first (dropdown in the Type column). It decides which columns you fill.",
    "Fill the white cells. Yellow cells are required for that Type and still empty; hatched grey cells are not "
    "used by that Type, so leave them empty (Excel blocks typing there, and a red cell will be rejected).",
    "Look at the Row check column: every filled row should show ✓ Ready. The numbers at the top count the rows "
    "that are ready and the rows that still need attention. The Example sheet shows a filled template.",
    "Choose a Folder from the dropdown (optional), save the file, and upload it on the Import Data screen.",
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


# GAYA BERSAMA SEMUA SHEET
def start_sheet(sheet, title, tab_color, width_list):
    """Sheet bersih: tanpa garis grid, zoom 100%, lebar kolom."""
    sheet.title = title
    sheet.sheet_properties.tabColor = tab_color
    sheet.sheet_view.showGridLines = False
    sheet.sheet_view.zoomScale = 100
    for index, width in enumerate(width_list, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width


def write_letterhead(sheet, last_column, title, subtitle):
    """Kop: logo + label rahasia (baris 1), judul navy (baris 2), keterangan + garis merah Spindo (baris 3)."""
    sheet.row_dimensions[1].height = 34
    sheet.row_dimensions[2].height = 28
    sheet.row_dimensions[3].height = 20
    write_logo(sheet, "A1")
    write_cell(sheet, 1, last_column, CONFIDENTIAL_TEXT, font=make_font(8, is_bold=True, color=COLOR_RED),
               alignment=Alignment(horizontal="right", vertical="center"))
    write_cell(sheet, 2, 1, title, font=make_font(18, is_bold=True, color=COLOR_NAVY), alignment=Alignment(vertical="bottom"))
    write_cell(sheet, 3, 1, subtitle, font=make_font(10, color=COLOR_MUTED), alignment=Alignment(vertical="center"))
    for column in range(1, last_column + 1):
        sheet.cell(row=3, column=column).border = Border(bottom=Side(style="medium", color=COLOR_RED))


def write_header(sheet, row, title_list):
    """Header tabel navy, huruf putih tebal."""
    sheet.row_dimensions[row].height = 30
    for column, title in enumerate(title_list, start=1):
        write_cell(sheet, row, column, title, font=make_font(10, is_bold=True, color="FFFFFF"), fill=NAVY_FILL,
                   border=HEADER_BORDER, alignment=CENTER_ALIGNMENT)


def write_body_row(sheet, row, value_list, height=None):
    """Satu baris isi bergaris tipis."""
    if height:
        sheet.row_dimensions[row].height = height
    for column, value in enumerate(value_list, start=1):
        write_cell(sheet, row, column, value, font=make_font(10, color=COLOR_TEXT), border=BODY_BORDER, alignment=BODY_ALIGNMENT)


def write_wide_text(sheet, row, last_column, text, font, fill=None, chars_per_line=140):
    """Teks selebar tabel (sel digabung). Excel ga bisa auto-tinggi sel gabungan, jadi tinggi dihitung dari panjang teks."""
    sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_column)
    sheet.row_dimensions[row].height = 18 * (len(text) // chars_per_line + 1) + 4
    write_cell(sheet, row, 1, text, font=font, fill=fill, alignment=Alignment(wrap_text=True, vertical="center", indent=1))


def write_section(sheet, row, last_column, title, text_list, fill=None):
    """Judul bagian navy + daftar bernomor. Return baris terakhir."""
    sheet.row_dimensions[row].height = 24
    write_cell(sheet, row, 1, title, font=make_font(12, is_bold=True, color=COLOR_NAVY), alignment=Alignment(vertical="bottom"))
    for offset, text in enumerate(text_list, start=1):
        write_wide_text(sheet, row + offset, last_column, f"{offset}.  {text}", make_font(10, color=COLOR_TEXT), fill)
    return row + len(text_list)


# ATURAN PER TYPE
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


def add_validation(sheet, validation, column_letter, last_row):
    sheet.add_data_validation(validation)
    validation.add(f"{column_letter}{FIRST_DATA_ROW}:{column_letter}{last_row}")


def add_type_rule(sheet, column, letter_dict, last_row):
    """Kolom yg ngikut Type: warna arsir/kuning/merah + validasi biar ga bisa diketik kalau Type-nya ga make kolom ini."""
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


# SHEET
def build_row_check_formula(letter_dict, row):
    """Rumus kolom Row check: masalah pertama di baris ini (aturan sama dgn import), atau ✓ Ready."""
    cell = {key: f"{letter}{row}" for key, letter in letter_dict.items()}
    type_cell = cell["entry_type"]
    check_list = [
        (f'{cell["title"]}=""', '"Title is required"'),
        (f'{type_cell}=""', '"Choose a Type"'),
        (f"NOT({build_type_condition(TYPE_LIST, type_cell)})", '"Unknown Type, choose from the list"'),
        (f'LEN({cell["title"]})>{MAX_TITLE_LENGTH}', f'"Title is longer than {MAX_TITLE_LENGTH} characters"'),
    ]
    for field in TYPE_FIELD_LIST:
        used_list, _ = describe_field_type(field)
        check_list.append((f'AND({cell[field]}<>"",NOT({build_type_condition(used_list, type_cell)}))',
                           f'"Remove {FIELD_LABEL_DICT[field]} (not used by "&{type_cell}&")"'))
    for field in TYPE_FIELD_LIST:
        _, required_list = describe_field_type(field)
        if required_list:
            check_list.append((f'AND({cell[field]}="",{build_type_condition(required_list, type_cell)})',
                               f'"{FIELD_LABEL_DICT[field]} is required for "&{type_cell}'))
    url, port = cell["url"], cell["port"]
    check_list += [
        (f'AND({url}<>"",LEFT(LOWER({url}),7)<>"http://",LEFT(LOWER({url}),8)<>"https://")', '"URL must start with http:// or https://"'),
        (f'AND({port}<>"",OR(NOT(ISNUMBER({port})),{port}<1,{port}>65535))', '"Port must be a number from 1 to 65535"'),
    ]
    formula = f'"{READY_TEXT}"'
    for condition, message in reversed(check_list):
        formula = f"IF({condition},{message},{formula})"
    first, last = cell["title"], cell["description"]
    return f'=IF(COUNTA({first}:{last})=0,"",{formula})'


def write_formula(sheet, row, column, formula, font, alignment, fill=None, border=None):
    """Sel rumus buatan template sendiri (write_cell sengaja ngubah teks berawalan = jadi teks biasa, anti formula injection)."""
    cell = sheet.cell(row=row, column=column, value=formula)
    cell.font, cell.alignment = font, alignment
    if fill:
        cell.fill = fill
    if border:
        cell.border = border
    return cell


def write_kpi(sheet, column, label, formula, color):
    """Angka ringkasan di kop (baris 2) + labelnya (baris 3), ikut berubah pas user ngisi."""
    write_formula(sheet, 2, column, formula, make_font(16, is_bold=True, color=color), CENTER_ALIGNMENT, fill=SOFT_FILL)
    write_cell(sheet, 3, column, label, font=make_font(8, is_bold=True, color=COLOR_MUTED), fill=SOFT_FILL, alignment=CENTER_ALIGNMENT)
    sheet.cell(row=3, column=column).border = Border(bottom=Side(style="medium", color=COLOR_RED))


def hide_outside(sheet, last_column, last_row):
    """Kanvas bersih: kolom & baris di luar tabel disembunyiin, jadi kerasa kayak form."""
    sheet.column_dimensions.group(get_column_letter(last_column + 1), "XFD", hidden=True)
    sheet.sheet_format.zeroHeight = True
    for row in range(1, last_row + 1):
        if sheet.row_dimensions[row].height is None:
            sheet.row_dimensions[row].height = 15


def build_data_sheet(sheet, category_count, column_list, title="Data", row_count=IMPORT_MAX_ROW_COUNT, example_row_list=()):
    """Sheet isian: kop + ringkasan, langkah + legenda, header navy, baris bersih, dropdown, aturan per Type, kolom Row check.
    example_row_list diisi = sheet contoh (ga ikut ke-import, import cuma baca sheet pertama)."""
    is_example = bool(example_row_list)
    data_column = len(column_list)
    check_column = data_column + 1
    last_row = FIRST_DATA_ROW + row_count - 1
    start_sheet(sheet, title, COLOR_GREEN if is_example else COLOR_RED, [column.width for column in column_list] + [34])
    subtitle = "Example: how a filled template looks (this sheet is not imported)" if is_example else "Import template"
    write_letterhead(sheet, check_column, "Access Data Import", f"{REPORT_SUBTITLE}  ·  {subtitle}")

    check_letter = get_column_letter(check_column)
    check_range = f"{check_letter}{FIRST_DATA_ROW}:{check_letter}{last_row}"
    filled = f'SUMPRODUCT(--({check_range}<>""))'
    ready = f'COUNTIF({check_range},"{READY_TEXT}")'
    for column, label, formula, color in [(check_column - 2, "ROWS FILLED", f"={filled}", COLOR_NAVY),
                                          (check_column - 1, "READY", f"={ready}", COLOR_GREEN),
                                          (check_column, "NEED ATTENTION", f"={filled}-{ready}", COLOR_RED)]:
        write_kpi(sheet, column, label, formula, color)

    # baris 4: langkah singkat (kiri) + legenda warna + keterangan kolom Row check
    sheet.row_dimensions[4].height = 30
    sheet.merge_cells(start_row=4, start_column=1, end_row=4, end_column=data_column - 3)
    step_text = ("Example only. Fill your own data on the Data sheet." if is_example
                 else "①  Choose the Type     ②  Fill the white cells     ③  Check Row check shows ✓ Ready, then upload")
    write_cell(sheet, 4, 1, step_text, font=make_font(10, is_bold=True, color=COLOR_NAVY), fill=SOFT_FILL,
               alignment=Alignment(vertical="center", indent=1))
    legend_list = [("Not used by the Type", UNUSED_FILL, COLOR_MUTED), ("Required, still empty", REQUIRED_FILL, COLOR_TEXT),
                   ("Will be rejected", WRONG_FILL, COLOR_RED)]
    for column, (text, fill, color) in enumerate(legend_list, start=data_column - 2):
        write_cell(sheet, 4, column, text, font=make_font(9, is_bold=True, color=color), fill=fill, border=BODY_BORDER,
                   alignment=CENTER_ALIGNMENT)
    write_cell(sheet, 4, check_column, "Filled in automatically", font=make_font(9, is_italic=True, color=COLOR_MUTED),
               alignment=CENTER_ALIGNMENT)

    write_header(sheet, HEADER_ROW, [column.header + (" *" if column.is_required else "") for column in column_list] + [ROW_CHECK_HEADER])
    sheet.cell(row=HEADER_ROW, column=check_column).fill = PatternFill("solid", fgColor=COLOR_ACCENT)
    column_letter_dict = {column.key: get_column_letter(index) for index, column in enumerate(column_list, start=1)}
    for index, column in enumerate(column_list, start=1):
        # kolom teks dibikin format Text biar Excel ga ngubah isian (misal 0812... / tanggal)
        number_format = "0" if column.key == "port" else "@"
        alignment = CENTER_ALIGNMENT if column.key == "port" else BODY_ALIGNMENT
        for row in range(FIRST_DATA_ROW, last_row + 1):
            cell = sheet.cell(row=row, column=index)
            cell.border = BODY_BORDER
            cell.number_format = number_format
            cell.alignment = alignment
            cell.font = make_font(10, color=COLOR_TEXT)
    for row in range(FIRST_DATA_ROW, last_row + 1):
        sheet.row_dimensions[row].height = DATA_ROW_HEIGHT
        write_formula(sheet, row, check_column, build_row_check_formula(column_letter_dict, row),
                      make_font(9, is_bold=True, color=COLOR_RED), BODY_ALIGNMENT, border=BODY_BORDER)
    for offset, value_list in enumerate(example_row_list):
        for column, value in enumerate(value_list, start=1):
            if value != "":
                sheet.cell(row=FIRST_DATA_ROW + offset, column=column, value=value)
    sheet.conditional_formatting.add(check_range, FormulaRule(
        formula=[f'{check_letter}{FIRST_DATA_ROW}="{READY_TEXT}"'], fill=READY_FILL, font=Font(color=COLOR_GREEN, bold=True)))
    sheet.conditional_formatting.add(check_range, FormulaRule(formula=[f'{check_letter}{FIRST_DATA_ROW}<>""'], fill=WRONG_FILL))

    first_letter, last_letter = get_column_letter(1), get_column_letter(data_column)
    add_validation(sheet, DataValidation(
        type="textLength", operator="lessThanOrEqual", formula1=str(MAX_TITLE_LENGTH), allow_blank=True,
        showErrorMessage=True, errorTitle="Title too long", error=f"Title is at most {MAX_TITLE_LENGTH} characters.",
        showInputMessage=True, promptTitle="Title (required)", prompt=f"Name of the data, max {MAX_TITLE_LENGTH} characters.",
    ), column_letter_dict["title"], last_row)
    for key in ("title", "entry_type"):
        add_row_required_rule(sheet, column_letter_dict[key], first_letter, last_letter, last_row)
    if category_count:
        add_validation(sheet, DataValidation(
            type="list", formula1=f"=Folders!$A${FIRST_DATA_ROW}:$A${FIRST_DATA_ROW + category_count - 1}",
            # cuma peringatan (bukan tolak) biar jalur folder baru tetep bisa diketik
            allow_blank=True, showErrorMessage=True, errorStyle="warning", errorTitle="New folder?",
            error="This folder is not in the list. It is created only if you tick \"Create folders that don't exist yet\" when importing.",
            showInputMessage=True, promptTitle="Folder (optional)", prompt="Choose from the list. Empty = no folder.",
        ), column_letter_dict["category"], last_row)
    add_validation(sheet, DataValidation(
        type="list", formula1=f'"{",".join(TYPE_LIST)}"', allow_blank=True, showErrorMessage=True,
        errorTitle="Invalid type", error=f"Choose {', '.join(TYPE_LIST)}.",
        showInputMessage=True, promptTitle="Type (required)", prompt="Choose this first: it decides which columns of this row you fill.",
    ), column_letter_dict["entry_type"], last_row)
    add_validation(sheet, DataValidation(
        showInputMessage=True, promptTitle="Description (optional)", prompt="Short note about the data.",
    ), column_letter_dict["description"], last_row)
    # Row check diisi rumus: ga bisa diketik
    add_validation(sheet, DataValidation(
        type="custom", formula1="FALSE", showErrorMessage=True, errorTitle="Filled in automatically",
        error="Row check is filled in automatically. Fix the cells of this row instead.",
        showInputMessage=True, promptTitle=ROW_CHECK_HEADER, prompt="Shows whether this row is ready to import, or what to fix.",
    ), check_letter, last_row)
    for column in column_list:
        if column.key in TYPE_FIELD_LIST:
            add_type_rule(sheet, column, column_letter_dict, last_row)

    # judul tetep keliatan pas digulir ke bawah/kanan, file kebuka di sel isian pertama
    sheet.freeze_panes = f"B{FIRST_DATA_ROW}"
    sheet.sheet_view.selection[0].activeCell = f"A{FIRST_DATA_ROW}"
    sheet.sheet_view.selection[0].sqref = f"A{FIRST_DATA_ROW}"
    hide_outside(sheet, check_column, last_row)
    setup_print(sheet, check_column, last_row, "landscape", title_row=HEADER_ROW)


def build_guide_sheet(sheet, column_list, rule_list):
    """Panduan: tabel kolom (wajib / dipake type apa / cara isi / contoh) + langkah singkat + aturan import."""
    last_column = 5
    start_sheet(sheet, "Guide", COLOR_NAVY, [16, 14, 24, 54, 24])
    write_letterhead(sheet, last_column, "How to Fill the Template", f"{REPORT_SUBTITLE}  ·  Import guide")
    write_header(sheet, HEADER_ROW, ["Column", "Required", "Used by Type", "What to fill", "Example"])
    for offset, column in enumerate(column_list):
        row = FIRST_DATA_ROW + offset
        # contoh angka (Port) ditulis sebagai angka, biar Excel ga ngasih tanda "number stored as text"
        example = int(column.example) if column.example.isdigit() else column.example
        if column.key in TYPE_FIELD_LIST:
            used_list, required_list = describe_field_type(column.key)
            required_text = f"For {', '.join(required_list)}" if required_list else "No"
            used_text = ", ".join(used_list) or "-"
        else:
            required_text, used_text = "Yes" if column.is_required else "No", "All types"
        # kolom "What to fill" (lebar 54) muat ± 58 huruf per baris; tinggi baris ngikut jumlah barisnya
        line_count = -(-len(column.guide) // 58)
        write_body_row(sheet, row, [column.header, required_text, used_text, column.guide, example], height=max(26, 15 * line_count + 8))
        sheet.cell(row=row, column=1).font = make_font(10, is_bold=True, color=COLOR_NAVY)
        if required_text != "No":
            sheet.cell(row=row, column=2).font = make_font(10, is_bold=True, color=COLOR_RED)
    next_row = write_section(sheet, FIRST_DATA_ROW + len(column_list) + 1, last_column, "Quick start", QUICK_START_LIST, SOFT_FILL)
    last_row = write_section(sheet, next_row + 2, last_column, "Import rules", rule_list)
    setup_print(sheet, last_column, last_row, "portrait", title_row=HEADER_ROW)


def build_type_sheet(sheet):
    """Matriks type x kolom: Required (kuning) / Optional / - (arsir abu, ga dipake)."""
    last_column = 2 + len(TYPE_FIELD_LIST)
    start_sheet(sheet, "Types", COLOR_ACCENT, [16, 40] + [15] * len(TYPE_FIELD_LIST))
    write_letterhead(sheet, last_column, "Types", f"{REPORT_SUBTITLE}  ·  Which columns each Type uses")
    write_header(sheet, HEADER_ROW, ["Type", "Description"] + [FIELD_LABEL_DICT[field] for field in TYPE_FIELD_LIST])
    for offset, entry_type in enumerate(TYPE_LIST):
        row = FIRST_DATA_ROW + offset
        write_body_row(sheet, row, [entry_type, TYPE_DESCRIPTION_DICT[entry_type]], height=24)
        sheet.cell(row=row, column=1).font = make_font(10, is_bold=True, color=COLOR_NAVY)
        for column, field in enumerate(TYPE_FIELD_LIST, start=3):
            used_list, required_list = describe_field_type(field)
            if entry_type in required_list:
                value, font, fill = "Required", make_font(10, is_bold=True, color=COLOR_RED), REQUIRED_FILL
            elif entry_type in used_list:
                value, font, fill = "Optional", make_font(10, color=COLOR_GREEN), None
            else:
                value, font, fill = "-", make_font(10, color=COLOR_MUTED), UNUSED_FILL
            write_cell(sheet, row, column, value, font=font, fill=fill, border=BODY_BORDER, alignment=CENTER_ALIGNMENT)
    note_row = FIRST_DATA_ROW + len(TYPE_LIST) + 1
    write_wide_text(sheet, note_row, last_column, "Title and Type are required for every Type. Folder and Description are optional for every Type.",
                    make_font(9, is_italic=True, color=COLOR_MUTED))
    setup_print(sheet, last_column, note_row, "landscape", title_row=HEADER_ROW)


def build_folder_sheet(sheet, category_list):
    """Daftar folder aktif yg bisa user pake (sumber dropdown kolom Folder di sheet Data)."""
    start_sheet(sheet, "Folders", "8496B0", [48])
    write_letterhead(sheet, 1, "Folders", f"{REPORT_SUBTITLE}  ·  Values for the Folder column")
    write_header(sheet, HEADER_ROW, ["Folder"])
    for offset, category in enumerate(category_list):
        write_body_row(sheet, FIRST_DATA_ROW + offset, [build_category_label(category)], height=DATA_ROW_HEIGHT)
    if not category_list:
        write_cell(sheet, FIRST_DATA_ROW + 1, 1, "No folders yet. Leave Folder empty, or type a new path and tick \"Create folders\".",
                   font=make_font(9, is_italic=True, color=COLOR_MUTED), alignment=Alignment(wrap_text=True))
    sheet.freeze_panes = f"A{FIRST_DATA_ROW}"
    setup_print(sheet, 1, FIRST_DATA_ROW + max(len(category_list), 1) - 1, "portrait", title_row=HEADER_ROW)


def build_import_template(user):
    """File template siap download. Return BytesIO."""
    category_list = list_usable_category(user)
    workbook = Workbook()
    workbook.properties.title = "Access Data Import Template"
    workbook.properties.creator = "ALR · ICT Spindo"
    build_data_sheet(workbook.active, len(category_list), IMPORT_COLUMN_LIST)
    build_data_sheet(workbook.create_sheet(), len(category_list), IMPORT_COLUMN_LIST, "Example", len(EXAMPLE_ROW_LIST), EXAMPLE_ROW_LIST)
    build_guide_sheet(workbook.create_sheet(), IMPORT_COLUMN_LIST, RULE_LIST)
    build_type_sheet(workbook.create_sheet())
    build_folder_sheet(workbook.create_sheet(), category_list)
    # rumus Row check & ringkasan dihitung pas file dibuka
    workbook.calculation.fullCalcOnLoad = True
    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return buffer
