// preview Word mirip aslinya (lembar A4, font, warna, bullet, gambar, header/footer) pake docx-preview.
// attachment_preview.js masang [data-docx-src] di jendela preview; di sini file-nya diambil & dirender.
// Gagal (file aneh / jaringan) = isi cadangan dari server (teks + tabel) tetep tampil.
import { sanitizeDocxLinks } from "./sanitize.js";

async function renderDocx(hostEl) {
  if (hostEl.dataset.docxState) return;
  hostEl.dataset.docxState = "loading";
  try {
    // library-nya (± 200 KB) baru diunduh pas ada Word yg dibuka
    const [{ renderAsync }, response] = await Promise.all([
      import("docx-preview"),
      fetch(hostEl.dataset.docxSrc, { credentials: "same-origin" }),
    ]);
    if (!response.ok) throw new Error("download failed");
    const pageEl = hostEl.querySelector("[data-docx-pages]");
    await renderAsync(await response.blob(), pageEl, pageEl, {
      className: "docx",
      inWrapper: true,
      breakPages: true,
      ignoreLastRenderedPageBreak: false,
      renderHeaders: true,
      renderFooters: true,
      renderFootnotes: true,
      useBase64URL: true,
    });
    sanitizeDocxLinks(pageEl);
    // jendela preview udah ditutup / ganti file selagi nunggu: ga usah ditampilin
    if (!hostEl.isConnected) return;
    hostEl.dataset.docxState = "done";
  } catch (error) {
    hostEl.dataset.docxState = "failed";
  }
}

function renderAll(rootEl) {
  rootEl.querySelectorAll("[data-docx-src]").forEach(renderDocx);
}

// tanda buat CSS: isi cadangan disembunyiin selama render, karena script ini pasti jalan
document.documentElement.dataset.docxPreview = "ready";
document.addEventListener("alr:preview-loaded", (event) => renderAll(event.target));
renderAll(document);
