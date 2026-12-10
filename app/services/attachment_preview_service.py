"""Isi preview lampiran (ala Google Drive): gambar/PDF dibuka browser, txt/xlsx/docx dibaca server jadi teks/tabel."""
import zipfile

from defusedxml import ElementTree
from flask import current_app
from openpyxl import load_workbook

from app.security.file_validator import get_file_extension, read_zip_part

# batas biar file gede tetep cepet dibuka; sisanya cukup di-download
MAX_TEXT_BYTES = 200 * 1024
MAX_SHEET_COUNT = 10
MAX_SHEET_ROW_COUNT = 200
MAX_SHEET_COLUMN_COUNT = 30
# berhenti nyari baris berisi setelah ini, biar sheet jutaan baris kosong ga bikin lama
MAX_SCAN_ROW_COUNT = 5000
MAX_DOCUMENT_BLOCK_COUNT = 1000
INLINE_EXTENSION_SET = {"jpg", "jpeg", "png", "pdf"}
WORD_NAMESPACE = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def read_text_preview(file_path):
    """Isi txt (UTF-8 / UTF-16 Notepad / ANSI Windows). Return (teks, kepotong?)."""
    with open(file_path, "rb") as text_file:
        content_bytes = text_file.read(MAX_TEXT_BYTES + 1)
    is_cut = len(content_bytes) > MAX_TEXT_BYTES
    content_bytes = content_bytes[:MAX_TEXT_BYTES]
    if content_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
        return content_bytes.decode("utf-16", errors="replace"), is_cut
    try:
        return content_bytes.decode("utf-8"), is_cut
    except UnicodeDecodeError:
        # potongan 200 KB bisa motong di tengah huruf UTF-8; cp1252 buat file ANSI Windows
        return content_bytes.decode("utf-8" if is_cut else "cp1252", errors="replace"), is_cut


def format_cell(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def read_sheet_preview(file_path):
    """Sheet xlsx jadi tabel teks (nilai hasil rumus, bukan rumusnya). Return [{name, row_list, is_cut}]."""
    workbook = load_workbook(file_path, read_only=True, data_only=True)
    try:
        sheet_list = []
        for sheet in workbook.worksheets[:MAX_SHEET_COUNT]:
            row_list = []
            is_cut = False
            for row_number, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                text_list = [format_cell(value) for value in row[:MAX_SHEET_COLUMN_COUNT]]
                if row_number <= MAX_SHEET_ROW_COUNT:
                    row_list.append(text_list)
                # baris kosong (misal cuma rumus hasilnya "") setelah batas ga dihitung kepotong
                elif any(text_list):
                    is_cut = True
                    break
                if row_number >= MAX_SCAN_ROW_COUNT:
                    break
            # buang baris & kolom kosong di ujung biar tabelnya ga melebar percuma
            while row_list and not any(row_list[-1]):
                row_list.pop()
            width = max((max((index + 1 for index, text in enumerate(row) if text), default=0) for row in row_list), default=0)
            sheet_list.append({"name": sheet.title, "row_list": [(row + [""] * width)[:width] for row in row_list], "is_cut": is_cut})
        return sheet_list
    finally:
        workbook.close()


def read_word_text(node):
    return "".join(text_node.text or "" for text_node in node.iter(f"{WORD_NAMESPACE}t"))


def read_document_preview(file_path):
    """Isi docx berurutan: paragraf (judul ditandai) & tabel. Return ([{kind, ...}], kepotong?)."""
    with zipfile.ZipFile(file_path) as zip_file:
        # read_zip_part: ukuran dicek beneran pas dibaca; defusedxml: tolak DTD/entity (anti XXE)
        root = ElementTree.fromstring(read_zip_part(zip_file, "word/document.xml"))
    body = root.find(f"{WORD_NAMESPACE}body")
    block_list = []
    for node in list(body) if body is not None else []:
        if len(block_list) >= MAX_DOCUMENT_BLOCK_COUNT:
            return block_list, True
        if node.tag == f"{WORD_NAMESPACE}p":
            style = node.find(f"{WORD_NAMESPACE}pPr/{WORD_NAMESPACE}pStyle")
            style_name = (style.get(f"{WORD_NAMESPACE}val") or "").lower() if style is not None else ""
            is_heading = style_name.startswith(("heading", "title"))
            block_list.append({"kind": "heading" if is_heading else "paragraph", "text": read_word_text(node)})
        elif node.tag == f"{WORD_NAMESPACE}tbl":
            row_list = [[read_word_text(cell) for cell in row.findall(f"{WORD_NAMESPACE}tc")]
                        for row in node.findall(f"{WORD_NAMESPACE}tr")]
            block_list.append({"kind": "table", "row_list": row_list})
    return block_list, False


def build_attachment_preview(attachment, file_path):
    """Data buat template preview. kind: image / pdf / text / sheet / document / none."""
    extension = get_file_extension(attachment.original_filename)
    try:
        if extension in ("jpg", "jpeg", "png"):
            return {"kind": "image"}
        if extension == "pdf":
            return {"kind": "pdf"}
        if extension == "txt":
            text, is_cut = read_text_preview(file_path)
            return {"kind": "text", "text": text, "is_cut": is_cut}
        if extension == "xlsx":
            return {"kind": "sheet", "sheet_list": read_sheet_preview(file_path)}
        if extension == "docx":
            block_list, is_cut = read_document_preview(file_path)
            return {"kind": "document", "block_list": block_list, "is_cut": is_cut}
    except Exception:  # noqa: BLE001 - file rusak cukup ga bisa di-preview, download tetep jalan
        current_app.logger.warning("Preview lampiran %s gagal dibaca", attachment.id, exc_info=True)
        return {"kind": "none", "reason": "This file could not be read for preview."}
    return {"kind": "none", "reason": "Preview is not available for this file type."}
