// shell aplikasi ala SAP GUI: dialog Bantuan dari toolbar + status bar bawah (pesan terakhir & riwayatnya).
// komponen lain bisa ngirim pesan ke status bar lewat window.AlrStatusBar.show(teks, jenis, isKept)
(function () {
  "use strict";

  const HISTORY_KEY = "alr_status_history";
  const MAX_HISTORY_COUNT = 20;
  // jenis pesan -> ikon yg dipake (danger pake ikon peringatan, warnanya merah dari CSS)
  const ICON_BY_TYPE_DICT = { success: "success", info: "info", warning: "warning", danger: "warning" };

  // dialog bisa ditutup pake tombol, Esc (bawaan <dialog>), atau klik area gelap
  function setupDialog(dialogEl, closeSelector) {
    if (!dialogEl || typeof dialogEl.showModal !== "function") return null;
    dialogEl.querySelector(closeSelector).addEventListener("click", function () { dialogEl.close(); });
    dialogEl.addEventListener("click", function (event) {
      if (event.target === dialogEl) dialogEl.close();
    });
    return dialogEl;
  }

  // JAM DI STATUS BAR (jam komputer user, diperbarui tiap 30 detik)
  const clockEl = document.querySelector("[data-status-clock]");
  function updateClock() {
    clockEl.textContent = new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  }
  if (clockEl) {
    updateClock();
    window.setInterval(updateClock, 30000);
  }

  // BANTUAN
  const helpDialogEl = setupDialog(document.getElementById("help_dialog"), "[data-help-close]");
  document.querySelectorAll("[data-help-open]").forEach(function (buttonEl) {
    buttonEl.addEventListener("click", function () {
      if (helpDialogEl) helpDialogEl.showModal();
    });
  });

  // STATUS BAR
  // Simpan folder sidebar yg dibuka di tab ini. Cabang halaman aktif selalu dibuka saat pindah halaman.
  const sidebarBranchList = document.querySelectorAll("#app_sidebar details[data-sidebar-branch]");
  let sidebarState = {};
  try {
    const stored = JSON.parse(sessionStorage.getItem("alr_sidebar_branches") || "{}");
    if (stored && typeof stored === "object" && !Array.isArray(stored)) sidebarState = stored;
  } catch (error) {
    // Sidebar tetap bisa dibuka tanpa penyimpanan browser.
  }
  sidebarBranchList.forEach(function (branchEl) {
    const key = branchEl.dataset.sidebarBranch;
    if (branchEl.dataset.sidebarActive !== "true" && typeof sidebarState[key] === "boolean") {
      branchEl.open = sidebarState[key];
    }
    branchEl.addEventListener("toggle", function () {
      sidebarState[key] = branchEl.open;
      try { sessionStorage.setItem("alr_sidebar_branches", JSON.stringify(sidebarState)); } catch (error) {}
    });
    branchEl.querySelector("summary").addEventListener("keydown", function (event) {
      if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
        event.preventDefault();
        branchEl.open = event.key === "ArrowRight";
      }
    });
  });

  // BACK = layar yg beneran dibuka sebelumnya di tab ini. Alamat dari server cuma cadangan (tab baru / riwayat kosong)
  const SCREEN_KEY = "alr_screen_stack";
  const MAX_SCREEN_COUNT = 50;
  function readScreenStack() {
    try {
      const stack = JSON.parse(sessionStorage.getItem(SCREEN_KEY) || "[]");
      return Array.isArray(stack) ? stack.filter(function (href) { return typeof href === "string"; }) : [];
    } catch (error) {
      return [];
    }
  }
  function writeScreenStack(stack) {
    try { sessionStorage.setItem(SCREEN_KEY, JSON.stringify(stack.slice(-MAX_SCREEN_COUNT))); } catch (error) {}
  }
  // layar dibedain dari path + query; hash (#daftar_link) ga bikin layar baru
  function toScreenKey(href) {
    const url = new URL(href, window.location.href);
    return url.origin === window.location.origin ? url.pathname + url.search : "";
  }
  let ownScreenHref = null;
  // pageshow juga jalan pas halaman dibalikin dari cache browser (tombol back browser)
  window.addEventListener("pageshow", function () {
    const backLinkList = document.querySelectorAll("a[data-screen-back]");
    const hereKey = toScreenKey(window.location.href);
    // Home (Back mati) = layar paling atas, riwayat mulai dari sini lagi
    const stack = backLinkList.length ? readScreenStack() : [];
    const topKey = stack.length ? toScreenKey(stack[stack.length - 1]) : null;
    if (topKey === hereKey) {
      stack[stack.length - 1] = window.location.href; // refresh / simpan yg balik ke layar yg sama
    } else if (stack.length > 1 && toScreenKey(stack[stack.length - 2]) === hereKey) {
      stack.pop(); // balik ke layar sebelumnya
      stack[stack.length - 1] = window.location.href;
    } else {
      stack.push(window.location.href);
    }
    writeScreenStack(stack);
    ownScreenHref = stack[stack.length - 1];
    if (stack.length > 1) {
      const previousHref = stack[stack.length - 2];
      // alamat server udah ke layar yg sama -> pake punya server (bawa #anchor tabel)
      backLinkList.forEach(function (linkEl) {
        if (toScreenKey(linkEl.href) !== toScreenKey(previousHref)) linkEl.href = previousHref;
      });
    }
  });
  // filter/halaman tabel ganti URL tanpa pindah halaman (pushState): alamat terakhirnya yg diinget
  window.addEventListener("pagehide", function () {
    const stack = readScreenStack();
    if (stack.length && stack[stack.length - 1] === ownScreenHref) {
      stack[stack.length - 1] = window.location.href;
      writeScreenStack(stack);
    }
  });

  const barEl = document.querySelector("[data-status-bar]");
  if (!barEl) return;
  const textEl = barEl.querySelector("[data-status-text]");
  const statusDialogEl = setupDialog(document.getElementById("status_dialog"), "[data-status-close]");

  // riwayat disimpen di sessionStorage (ilang pas tab ditutup). Diblok browser -> cuma pesan terakhir
  function readHistory() {
    try {
      const historyList = JSON.parse(sessionStorage.getItem(HISTORY_KEY) || "[]");
      return Array.isArray(historyList) ? historyList : [];
    } catch (error) {
      return [];
    }
  }

  function writeHistory(historyList) {
    try {
      sessionStorage.setItem(HISTORY_KEY, JSON.stringify(historyList.slice(-MAX_HISTORY_COUNT)));
    } catch (error) {
      // sessionStorage diblok, cuekin aja
    }
  }

  function render(entryDict) {
    const iconKey = ICON_BY_TYPE_DICT[entryDict.type] || "info";
    textEl.textContent = entryDict.text;
    barEl.dataset.statusType = entryDict.type;
    barEl.querySelectorAll("[data-status-icon]").forEach(function (iconEl) {
      iconEl.hidden = iconEl.dataset.statusIcon !== iconKey;
    });
  }

  // tampilin pesan di status bar + catat ke riwayat. isKept false = cuma tampil (buat pesan yg sering, misal simpan layout)
  function show(text, type, isKept) {
    const entryDict = { text: String(text), type: type || "info", time: new Date().toISOString() };
    render(entryDict);
    if (isKept !== false) writeHistory(readHistory().concat([entryDict]));
  }

  function formatTime(isoText) {
    const date = new Date(isoText);
    return isNaN(date) ? "" : date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  }

  // riwayat pesan, terbaru di atas. Pake textContent biar aman dari XSS
  function openHistory() {
    if (!statusDialogEl) return;
    const historyList = readHistory().slice().reverse();
    const listEl = statusDialogEl.querySelector("[data-status-list]");
    listEl.replaceChildren();
    historyList.forEach(function (entryDict) {
      const itemEl = document.createElement("li");
      itemEl.className = "status-history-item is-" + entryDict.type;
      const timeEl = document.createElement("span");
      timeEl.className = "status-history-time";
      timeEl.textContent = formatTime(entryDict.time);
      const messageEl = document.createElement("span");
      messageEl.textContent = entryDict.text;
      itemEl.append(timeEl, messageEl);
      listEl.append(itemEl);
    });
    statusDialogEl.querySelector("[data-status-empty]").hidden = historyList.length > 0;
    statusDialogEl.showModal();
  }

  // tombol di status bar + menu System > Message history
  document.querySelectorAll("[data-status-open]").forEach(function (buttonEl) {
    buttonEl.addEventListener("click", openHistory);
  });

  // pesan flash dari server (yg sukses ilang sendiri 5 detik) tetep nempel di status bar.
  // ga ada pesan baru -> tampilin pesan terakhir dari riwayat
  const flashList = document.querySelectorAll("[data-flash]");
  if (flashList.length) {
    flashList.forEach(function (flashEl) {
      show(flashEl.querySelector(".flash-text").textContent.trim(), flashEl.dataset.flashCategory);
    });
  } else {
    const lastEntryDict = readHistory().slice(-1)[0];
    if (lastEntryDict) render(lastEntryDict);
  }

  // pesan flash yg dibikin dari JS juga ikut ke status bar
  if (window.AlrFlash) {
    const showFlash = window.AlrFlash.show;
    window.AlrFlash.show = function (message, category) {
      showFlash(message, category);
      show(message, category);
    };
  }

  window.AlrStatusBar = { show: show };
})();
