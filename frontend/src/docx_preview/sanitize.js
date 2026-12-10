// link di dokumen Word: cuma http(s)/mailto yg dibiarin (dibuka di tab baru), sisanya (javascript:, file:, dll) dibuang
const SAFE_LINK = /^(https?:|mailto:)/i;

export function sanitizeDocxLinks(rootEl) {
  rootEl.querySelectorAll("a[href]").forEach((linkEl) => {
    const href = linkEl.getAttribute("href");
    if (href.startsWith("#")) return;
    if (SAFE_LINK.test(href)) {
      linkEl.target = "_blank";
      linkEl.rel = "noopener noreferrer";
    } else {
      linkEl.removeAttribute("href");
    }
  });
}
