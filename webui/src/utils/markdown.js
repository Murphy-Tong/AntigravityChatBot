import { marked } from "marked";
import DOMPurify from "dompurify";

marked.setOptions({ breaks: true, gfm: true });

/**
 * Render markdown to sanitized HTML, decorating code blocks and links.
 * Code blocks receive a copy button that the message container delegates on.
 */
export function renderMarkdown(text) {
  if (!text) return "";
  const html = marked.parse(String(text));
  const clean = DOMPurify.sanitize(html, {
    ADD_ATTR: ["target", "rel"],
  });
  if (typeof DOMParser === "undefined") return clean;

  const doc = new DOMParser().parseFromString(`<div id="root">${clean}</div>`, "text/html");
  const root = doc.getElementById("root");
  if (!root) return clean;

  root.querySelectorAll("pre").forEach((pre) => {
    const button = doc.createElement("button");
    button.className = "code-copy";
    button.type = "button";
    button.textContent = "复制";
    pre.appendChild(button);
  });

  root.querySelectorAll("a").forEach((link) => {
    link.setAttribute("target", "_blank");
    link.setAttribute("rel", "noreferrer noopener");
  });

  return root.innerHTML;
}
