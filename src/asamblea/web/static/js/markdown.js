// A small Markdown renderer for the minutes, safe by construction: it builds
// DOM nodes and puts every piece of text in a text node. Raw HTML in the
// Markdown is shown as text, never interpreted.
//
// Supports what the minutes use: headings (#, ##, ###), paragraphs, lists
// (- item, with one level of nesting), block quotes (>) and **bold**.
import { h } from "./dom.js";

function inline(text) {
  // **bold** -> <strong>; everything else stays text.
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts
    .filter((part) => part !== "")
    .map((part) =>
      part.startsWith("**") && part.endsWith("**") && part.length > 4
        ? h("strong", {}, part.slice(2, -2))
        : part,
    );
}

export function renderMarkdown(markdown) {
  const root = h("div", { class: "markdown" });
  const lines = markdown.replace(/\r\n/g, "\n").split("\n");
  let paragraph = [];
  let list = null; // { el, last }

  const flushParagraph = () => {
    if (paragraph.length) root.append(h("p", {}, inline(paragraph.join(" "))));
    paragraph = [];
  };
  const closeList = () => {
    list = null;
  };

  for (const raw of lines) {
    const line = raw.replace(/\s+$/, "");
    const heading = line.match(/^(#{1,3})\s+(.*)$/);
    const item = line.match(/^(\s*)-\s+(.*)$/);
    if (!line.trim()) {
      flushParagraph();
      closeList();
    } else if (heading) {
      flushParagraph();
      closeList();
      const level = heading[1].length + 1; // # is the page title: h2, ## h3...
      root.append(h(`h${level}`, {}, inline(heading[2])));
    } else if (item) {
      flushParagraph();
      const nested = item[1].length >= 2;
      if (!list) {
        list = { el: h("ul"), last: null };
        root.append(list.el);
      }
      const li = h("li", {}, inline(item[2]));
      if (nested && list.last) {
        let sub = list.last.querySelector(":scope > ul");
        if (!sub) {
          sub = h("ul");
          list.last.append(sub);
        }
        sub.append(li);
      } else {
        list.el.append(li);
        list.last = li;
      }
    } else if (line.startsWith(">")) {
      flushParagraph();
      closeList();
      root.append(h("blockquote", {}, inline(line.replace(/^>\s?/, ""))));
    } else {
      closeList();
      paragraph.push(line.trim());
    }
  }
  flushParagraph();
  return root;
}
