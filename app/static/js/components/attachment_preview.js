// preview lampiran ala Google Drive: tombol [data-attachment-preview] buka <dialog id="attachment_viewer">,
// isinya potongan HTML dari server (/attachments/<id>/preview). Esc = tutup, panah kiri/kanan = ganti lampiran.
(function () {
  "use strict";

  const viewerEl = document.getElementById("attachment_viewer");
  if (!viewerEl || typeof viewerEl.showModal !== "function") return;

  const buttonList = Array.from(document.querySelectorAll("[data-attachment-preview]"));
  const titleEl = viewerEl.querySelector("[data-viewer-title]");
  const metaEl = viewerEl.querySelector("[data-viewer-meta]");
  const bodyEl = viewerEl.querySelector("[data-viewer-body]");
  let currentIndex = 0;
  let requestNumber = 0;

  function showMessage(text) {
    const messageEl = document.createElement("div");
    messageEl.className = "attachment-viewer-empty";
    messageEl.textContent = text;
    bodyEl.replaceChildren(messageEl);
  }

  async function open(index) {
    currentIndex = (index + buttonList.length) % buttonList.length;
    const buttonEl = buttonList[currentIndex];
    titleEl.textContent = buttonEl.dataset.name;
    metaEl.textContent = buttonEl.dataset.meta + (buttonList.length > 1 ? " · " + (currentIndex + 1) + " of " + buttonList.length : "");
    viewerEl.classList.toggle("is-single", buttonList.length < 2);
    if (!viewerEl.open) viewerEl.showModal();
    showMessage("Loading preview…");
    // ganti lampiran cepet-cepet: jawaban lama yg telat dateng dibuang
    const number = ++requestNumber;
    try {
      const response = await fetch(buttonEl.dataset.attachmentPreview, { credentials: "same-origin" });
      if (!response.ok) throw new Error("preview failed");
      const html = await response.text();
      // HTML dari template server kita sendiri (isi file udah di-escape Jinja)
      if (number !== requestNumber) return;
      bodyEl.innerHTML = html;
      // kabarin script lain (render Word di docx_preview) kalau isi preview baru kepasang
      bodyEl.dispatchEvent(new CustomEvent("alr:preview-loaded", { bubbles: true }));
    } catch (error) {
      if (number === requestNumber) showMessage("The preview could not be loaded. Try again, or use Download.");
    }
  }

  function close() {
    requestNumber++;
    viewerEl.close();
  }

  buttonList.forEach(function (buttonEl, index) {
    buttonEl.addEventListener("click", function () { open(index); });
  });

  viewerEl.querySelector("[data-viewer-close]").addEventListener("click", close);
  viewerEl.addEventListener("close", function () {
    // iframe PDF dll dibuang biar ga jalan terus di belakang + fokus balik ke tombol Preview
    bodyEl.replaceChildren();
    if (buttonList[currentIndex]) buttonList[currentIndex].focus();
  });
  viewerEl.querySelectorAll("[data-viewer-step]").forEach(function (stepEl) {
    stepEl.addEventListener("click", function () { open(currentIndex + Number(stepEl.dataset.viewerStep)); });
  });
  // Download di jendela preview = klik tombol Download aslinya (biar ikut aturan folder download)
  viewerEl.querySelector("[data-viewer-download]").addEventListener("click", function () {
    const downloadEl = buttonList[currentIndex].parentElement.querySelector("[data-download-kind]");
    if (downloadEl) downloadEl.click();
  });

  viewerEl.addEventListener("keydown", function (event) {
    if (buttonList.length < 2 || event.target.closest("input, textarea, select")) return;
    if (event.key === "ArrowLeft") open(currentIndex - 1);
    if (event.key === "ArrowRight") open(currentIndex + 1);
  });
  // klik area gelap di luar isi = tutup (kayak Drive)
  viewerEl.addEventListener("click", function (event) {
    if (event.target === viewerEl || event.target === bodyEl) close();
  });

  // tab sheet Excel
  bodyEl.addEventListener("click", function (event) {
    const tabEl = event.target.closest("[data-sheet-tab]");
    if (!tabEl) return;
    const groupEl = tabEl.closest("[data-sheet-group]");
    groupEl.querySelectorAll("[data-sheet-page]").forEach(function (pageEl, index) {
      pageEl.hidden = index !== Number(tabEl.dataset.sheetTab);
    });
    groupEl.querySelectorAll("[data-sheet-tab]").forEach(function (otherEl) {
      otherEl.setAttribute("aria-selected", String(otherEl === tabEl));
    });
  });
})();
