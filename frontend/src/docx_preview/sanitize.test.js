import { describe, expect, it } from "vitest";
import { sanitizeDocxLinks } from "./sanitize.js";

describe("sanitizeDocxLinks", () => {
  it("buang link berbahaya, link web dibuka di tab baru", () => {
    document.body.innerHTML = `<div id="root">
      <a id="web" href="https://spindo.com">web</a>
      <a id="js" href="javascript:alert(1)">js</a>
      <a id="file" href="file:///C:/rahasia.txt">file</a>
      <a id="anchor" href="#bab-2">bab</a></div>`;
    sanitizeDocxLinks(document.getElementById("root"));
    expect(document.getElementById("web").getAttribute("rel")).toBe("noopener noreferrer");
    expect(document.getElementById("web").target).toBe("_blank");
    expect(document.getElementById("js").hasAttribute("href")).toBe(false);
    expect(document.getElementById("file").hasAttribute("href")).toBe(false);
    expect(document.getElementById("anchor").getAttribute("href")).toBe("#bab-2");
  });
});
