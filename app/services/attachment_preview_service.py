"""Isi preview lampiran (ala Google Drive): gambar/PDF dibuka browser, Word diubah ke PDF (LibreOffice) biar apa adanya,
txt/xlsx dibaca server jadi teks/tabel."""
import io
import os
import re
import shutil
import struct
import subprocess
import tempfile
import uuid
import zipfile
from pathlib import Path
from xml.etree import ElementTree as XmlWriter

from defusedxml import ElementTree
from flask import current_app
from openpyxl import load_workbook

from app.security.file_validator import get_file_extension, read_zip_part
from app.services.attachment_service import get_preview_pdf_path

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
RELATIONSHIP_NAMESPACE = "http://schemas.openxmlformats.org/package/2006/relationships"
# tempat LibreOffice biasa dipasang; service systemd di server PATH-nya cuma .venv/bin
SOFFICE_FALLBACK_DIR_LIST = ["/usr/bin", "/usr/local/bin", "/opt/libreoffice/program", r"C:\Program Files\LibreOffice\program"]
CONVERT_TIMEOUT_SECONDS = 90


def find_soffice():
    """Lokasi LibreOffice: SOFFICE_PATH kalau diisi, selain itu PATH + folder standar. None = belum dipasang."""
    if current_app.config["SOFFICE_PATH"]:
        return current_app.config["SOFFICE_PATH"] if Path(current_app.config["SOFFICE_PATH"]).is_file() else None
    search_path = os.pathsep.join([os.environ.get("PATH", ""), *SOFFICE_FALLBACK_DIR_LIST])
    return shutil.which("soffice", path=search_path) or shutil.which("libreoffice", path=search_path)


# EMF (gambar khusus Windows, sering dipake logo header Word) ga bisa ditampilin browser
EMF_STRETCH_DIB_RECORD = 81
# record EMF yg ngegambar garis/bentuk/teks: kalau ada, EMF-nya bukan sekadar bungkus bitmap
EMF_VECTOR_RECORD_SET = {2, 3, 4, 5, 6, 7, 8, 27, 29, 42, 43, 44, 45, 46, 47, 54, 55, 56, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 96}
CONTENT_TYPE_NAMESPACE = "http://schemas.openxmlformats.org/package/2006/content-types"


def convert_emf_to_bmp(emf_bytes):
    """EMF yg isinya cuma 1 bitmap -> file BMP (bisa dibaca browser). None kalau EMF-nya gambar vektor beneran."""
    offset, bitmap_record = 0, None
    while offset + 8 <= len(emf_bytes):
        record_type, record_size = struct.unpack_from("<II", emf_bytes, offset)
        if record_size < 8 or offset + record_size > len(emf_bytes) or record_type in EMF_VECTOR_RECORD_SET:
            return None
        if record_type == EMF_STRETCH_DIB_RECORD:
            if bitmap_record is not None:
                return None
            bitmap_record = emf_bytes[offset:offset + record_size]
        offset += record_size
    if bitmap_record is None or len(bitmap_record) < 80:
        return None
    # EMR_STRETCHDIBITS: offBmiSrc, cbBmiSrc, offBitsSrc, cbBitsSrc ada di byte 48-63 (dihitung dari awal record)
    info_offset, info_size, bits_offset, bits_size = struct.unpack_from("<IIII", bitmap_record, 48)
    if not info_size or not bits_size or max(info_offset + info_size, bits_offset + bits_size) > len(bitmap_record):
        return None
    info = bitmap_record[info_offset:info_offset + info_size]
    bits = bitmap_record[bits_offset:bits_offset + bits_size]
    file_header = b"BM" + struct.pack("<IHHI", 14 + len(info) + len(bits), 0, 0, 14 + len(info))
    return file_header + info + bits


def build_browser_docx(file_path):
    """Salinan docx buat dirender di browser: logo/gambar EMF bitmap diganti BMP biar muncul. Return bytes."""
    with zipfile.ZipFile(file_path) as source_zip:
        part_dict = {info.filename: read_zip_part(source_zip, info.filename) for info in source_zip.infolist()}
    renamed_dict = {}
    for name in [name for name in part_dict if name.lower().endswith(".emf")]:
        bmp_bytes = convert_emf_to_bmp(part_dict[name])
        if bmp_bytes:
            new_name = name[:-4] + ".bmp"
            part_dict[new_name] = bmp_bytes
            del part_dict[name]
            renamed_dict[name.rsplit("/", 1)[-1]] = new_name.rsplit("/", 1)[-1]
    if renamed_dict:
        pattern = re.compile(r'(Target="[^"]*?)(' + "|".join(re.escape(old) for old in renamed_dict) + r')"')
        for name in [name for name in part_dict if name.endswith(".rels")]:
            text = part_dict[name].decode("utf-8")
            part_dict[name] = pattern.sub(lambda match: f'{match.group(1)}{renamed_dict[match.group(2)]}"', text).encode("utf-8")
        type_text = part_dict["[Content_Types].xml"].decode("utf-8")
        if 'Extension="bmp"' not in type_text:
            type_text = type_text.replace("</Types>", '<Default Extension="bmp" ContentType="image/bmp"/></Types>')
            part_dict["[Content_Types].xml"] = type_text.encode("utf-8")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target_zip:
        for name, content_bytes in part_dict.items():
            target_zip.writestr(name, content_bytes)
    return buffer.getvalue()


def copy_without_external_link(source_path, target_path):
    """Salinan docx tanpa relasi External (gambar/template dari URL/jaringan) selain hyperlink,
    biar LibreOffice ga ngambil apa-apa dari luar pas konversi (anti SSRF). Gambar yg ditanam di file tetep utuh."""
    # shortcut: field INCLUDEPICTURE berisi URL ga dibuang; kalau app ini dibuka buat pengguna luar, jalanin soffice tanpa jaringan
    XmlWriter.register_namespace("", RELATIONSHIP_NAMESPACE)
    with zipfile.ZipFile(source_path) as source_zip, zipfile.ZipFile(target_path, "w", zipfile.ZIP_DEFLATED) as target_zip:
        for info in source_zip.infolist():
            content_bytes = read_zip_part(source_zip, info.filename)
            if info.filename.endswith(".rels"):
                root = ElementTree.fromstring(content_bytes)
                for relationship in list(root):
                    if relationship.get("TargetMode") == "External" and not relationship.get("Type", "").endswith("/hyperlink"):
                        root.remove(relationship)
                content_bytes = XmlWriter.tostring(root, encoding="UTF-8", xml_declaration=True)
            target_zip.writestr(info.filename, content_bytes)


def build_word_pdf(attachment, file_path):
    """Word -> PDF lewat LibreOffice, hasilnya di-cache (file lampiran ga pernah berubah). None = LibreOffice ga ada."""
    pdf_path = get_preview_pdf_path(attachment.stored_filename)
    if pdf_path.is_file():
        return pdf_path
    soffice = find_soffice()
    if soffice is None:
        return None
    with tempfile.TemporaryDirectory(prefix="alr-preview-") as work_text:
        work_folder = Path(work_text)
        source_path = work_folder / "document.docx"
        copy_without_external_link(file_path, source_path)
        # profil LibreOffice sendiri tiap konversi: 2 konversi barengan ga rebutan kunci profil
        subprocess.run(
            [soffice, f"-env:UserInstallation={(work_folder / 'profile').as_uri()}", "--headless", "--norestore",
             "--nolockcheck", "--nodefault", "--nologo", "--convert-to", "pdf", "--outdir", str(work_folder), str(source_path)],
            check=True, capture_output=True, timeout=CONVERT_TIMEOUT_SECONDS,
        )
        result_path = work_folder / "document.pdf"
        if not result_path.is_file():
            raise RuntimeError("LibreOffice ga ngasilin PDF")
        # ditulis ke nama sementara dulu biar request lain ga pernah baca PDF setengah jadi
        temporary_path = pdf_path.with_name(f"{pdf_path.name}.{uuid.uuid4().hex}.tmp")
        shutil.move(result_path, temporary_path)
        os.replace(temporary_path, pdf_path)
    return pdf_path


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


def find_matching_pdf(attachment):
    """PDF yg dilampirin bareng dgn nama sama (SOP.docx + SOP.pdf): hasil Save as PDF dari Word = tampilannya persis."""
    stem = Path(attachment.original_filename).stem.lower()
    for other in attachment.access_entry.attachment_list:
        if (other.id != attachment.id and get_file_extension(other.original_filename) == "pdf"
                and Path(other.original_filename).stem.lower() == stem):
            return other
    return None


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
            matching_pdf = find_matching_pdf(attachment)
            if matching_pdf:
                return {"kind": "matching_pdf", "pdf_attachment": matching_pdf}
            try:
                if build_word_pdf(attachment, file_path):
                    return {"kind": "word_pdf"}
            except Exception:  # noqa: BLE001 - konversi gagal/kelamaan: turun ke tampilan Word di browser
                current_app.logger.warning("Konversi Word lampiran %s ke PDF gagal", attachment.id, exc_info=True)
            block_list, is_cut = read_document_preview(file_path)
            return {"kind": "document", "block_list": block_list, "is_cut": is_cut}
    except Exception:  # noqa: BLE001 - file rusak cukup ga bisa di-preview, download tetep jalan
        current_app.logger.warning("Preview lampiran %s gagal dibaca", attachment.id, exc_info=True)
        return {"kind": "none", "reason": "This file could not be read for preview."}
    return {"kind": "none", "reason": "Preview is not available for this file type."}
