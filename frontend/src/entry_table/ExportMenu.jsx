// tombol Export di toolbar ALV: Data only (Excel) / With attachments (Excel + ZIP lampiran).
// With attachments: Excel diambil dulu lewat fetch (biar ketahuan berhasil & nama ZIP ikut nomor Excel-nya), baru ZIP di-download.
import { useState } from "react";
import { createPortal } from "react-dom";
import Icon from "../shared/Icon.jsx";
import { navigateTo } from "../shared/navigation.js";
import { showStatus } from "../shared/statusBar.js";
import RowContextMenu from "./RowContextMenu.jsx";

const XLSX_TYPE = "spreadsheetml";
const SESSION_EXPIRED_MESSAGE = "Your login session expired, reload the page and log in again";
const EXPORT_FAILED_MESSAGE = "Export failed, try again";

// nama file dari header Content-Disposition (send_file Flask), kosong -> nama cadangan
function readFilename(response, fallbackName) {
  const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(response.headers.get("Content-Disposition") || "");
  return match ? decodeURIComponent(match[1]) : fallbackName;
}

function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const linkEl = document.createElement("a");
  linkEl.href = url;
  linkEl.download = filename;
  document.body.append(linkEl);
  linkEl.click();
  linkEl.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function ExportMenu({ exportUrl, attachmentUrl }) {
  // menu yg lagi kebuka: { x, y }
  const [menu, setMenu] = useState(null);
  const [isBusy, setIsBusy] = useState(false);

  function openMenu(event) {
    const rect = event.currentTarget.getBoundingClientRect();
    setMenu({ x: rect.left, y: rect.bottom + 2 });
  }

  async function exportWithAttachments() {
    setIsBusy(true);
    showStatus("Preparing the Excel file...", "info", false);
    try {
      const response = await fetch(exportUrl, { credentials: "same-origin" });
      // @login_required ngelempar ke halaman login kalau sesi habis
      if (response.redirected) throw new Error(SESSION_EXPIRED_MESSAGE);
      if (!response.ok || !(response.headers.get("Content-Type") || "").includes(XLSX_TYPE)) throw new Error(EXPORT_FAILED_MESSAGE);
      saveBlob(await response.blob(), readFilename(response, "ALR_export.xlsx"));
      showStatus("Excel downloaded; downloading the attachments (ZIP)...", "success");
      navigateTo(attachmentUrl);
    } catch (error) {
      showStatus(error.message === SESSION_EXPIRED_MESSAGE ? error.message : EXPORT_FAILED_MESSAGE, "danger");
    } finally {
      setIsBusy(false);
    }
  }

  const itemList = [
    { label: "Data only (Excel)", icon: "file_spreadsheet", onSelect: () => navigateTo(exportUrl) },
    { label: "With attachments (Excel + ZIP)", icon: "paperclip", onSelect: exportWithAttachments },
  ];

  return (
    <>
      <button
        type="button"
        className="btn alv-tool"
        title="Export the list: data only (Excel) or with attachments (Excel + ZIP)"
        aria-haspopup="menu"
        aria-expanded={Boolean(menu)}
        disabled={isBusy}
        onClick={openMenu}
      >
        <Icon name="download" />
        <span>Export</span>
      </button>
      {menu && createPortal(
        <RowContextMenu x={menu.x} y={menu.y} label="Export menu" itemList={itemList} onClose={() => setMenu(null)} />,
        document.body,
      )}
    </>
  );
}
