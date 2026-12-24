// The debate map as a drawing: faces as nodes, the proposal in the middle and one
// arrow per link. Everything is SVG, so it scales with the screen; the faces are
// HTML inside it (foreignObject), the same as in the room.
//
// The person can drag the faces, move the map by dragging its background and
// zoom with the wheel or the buttons. Arrows and faces are buttons: pointer,
// Enter or Space select them. Positions and zoom live in `layout`, kept by the
// screen, so a redraw (a filter, a selection) leaves everything where it was.
import { avatar } from "../../components.js";
import { h, svg } from "../../dom.js";
import { t } from "../../texts.js";
import { PROPOSAL } from "./links.js";

// The drawing's own units; the SVG scales them to the screen. Wide on a computer,
// tall on a phone, so the faces keep a readable size on both.
const WIDE = { width: 900, height: 600, rx: 350, ry: 215 };
const TALL = { width: 520, height: 680, rx: 190, ry: 260 };
const FACE = 76; // A face's size.
const NODE_RADIUS = 52; // Where an arrow stops: the face plus a little room.
const NODE_WIDTH = 140; // Room for the name under the face.
const SPREAD = 30; // Between arrows joining the same two nodes.
const STANCES = ["support", "qualify", "rebut"];

/**
 * Speakers around an ellipse, from the top; the proposal in the middle.
 * narrow: draw it tall, for a phone.
 */
export function initialLayout(speakers, { narrow = false } = {}) {
  const size = narrow ? TALL : WIDE;
  const nodes = new Map([[PROPOSAL, { x: size.width / 2, y: size.height / 2 }]]);
  speakers.forEach((speaker, i) => {
    const angle = -Math.PI / 2 + (2 * Math.PI * i) / speakers.length;
    nodes.set(speaker.id, { x: size.width / 2 + size.rx * Math.cos(angle), y: size.height / 2 + size.ry * Math.sin(angle) });
  });
  return { size, nodes, view: { x: 0, y: 0, width: size.width, height: size.height } };
}

/** Zoom by `factor` around the middle: below 1 closer, above 1 farther. */
export function zoom(layout, factor) {
  const { size } = layout;
  const v = layout.view;
  const width = clamp(v.width * factor, size.width / 4, size.width * 2);
  const height = (width * size.height) / size.width;
  layout.view = { x: v.x + (v.width - width) / 2, y: v.y + (v.height - height) / 2, width, height };
}

export function fit(layout) {
  layout.view = { x: 0, y: 0, width: layout.size.width, height: layout.size.height };
}

/**
 * links: from debateLinks(). selected: { kind: "link" | "node", key } or null.
 * onSelect(selection) is called with the new choice (null to clear it).
 */
export function debateGraph({ view, links, layout, selected, onSelect }) {
  const names = new Map(view.speakers.map((s) => [s.id, s.name]));
  names.set(PROPOSAL, t("ui.map.proposal"));
  const arrows = svg("g", { class: "map-links" });
  const nodes = svg("g", { class: "map-nodes" });
  const drawing = svg(
    "svg",
    {
      class: "map-drawing",
      viewBox: viewBox(layout.view),
      style: `aspect-ratio: ${layout.size.width} / ${layout.size.height}`,
      role: "group",
      "aria-label": t("ui.map.title"),
    },
    markers(),
    arrows,
    nodes,
  );

  const drawArrows = () => arrows.replaceChildren(...arrowsFor(links, layout, selected, names, onSelect));
  drawArrows();
  nodes.append(
    nodeFor(PROPOSAL, null, layout, selected, names, onSelect, drawArrows, drawing),
    ...view.speakers.map((speaker) => nodeFor(speaker.id, speaker, layout, selected, names, onSelect, drawArrows, drawing)),
  );
  panAndZoom(drawing, layout, () => onSelect(null));
  return drawing;
}

// --- arrows -----------------------------------------------------------------------------------

function arrowsFor(links, layout, selected, names, onSelect) {
  // Arrows joining the same two nodes (either way) bend apart, so none hides another.
  const byPair = new Map();
  for (const link of links) {
    const pair = [link.from, link.to].sort().join("|");
    if (!byPair.has(pair)) byPair.set(pair, []);
    byPair.get(pair).push(link);
  }
  const focus = focusOf(selected, links);
  return links.map((link) => {
    const together = byPair.get([link.from, link.to].sort().join("|"));
    const index = together.indexOf(link);
    const bend = (index - (together.length - 1) / 2) * SPREAD;
    return arrow(link, layout, bend, focus, selected?.key === link.key, names, onSelect);
  });
}

function arrow(link, layout, bend, focus, isSelected, names, onSelect) {
  const from = layout.nodes.get(link.from);
  const to = layout.nodes.get(link.to);
  if (!from || !to) return svg("g");
  // Always bend to the same side of the pair, whichever way the arrow goes.
  const [a, b] = link.from < link.to ? [from, to] : [to, from];
  const length = Math.hypot(b.x - a.x, b.y - a.y) || 1;
  const normal = { x: -(b.y - a.y) / length, y: (b.x - a.x) / length };
  const control = { x: (from.x + to.x) / 2 + normal.x * bend, y: (from.y + to.y) / 2 + normal.y * bend };
  const start = towards(from, control, NODE_RADIUS);
  const end = towards(to, control, NODE_RADIUS + 6);
  const d = `M${start.x},${start.y} Q${control.x},${control.y} ${end.x},${end.y}`;
  const count = link.said.length;
  const label = t(count === 1 ? "ui.map.link_label_one" : "ui.map.link_label_many", {
    from: names.get(link.from),
    stance: t(`ui.map.verb_${link.stance}`),
    to: names.get(link.to),
    n: count,
  });
  const select = () => onSelect({ kind: "link", key: link.key });
  const dimmed = focus && !focus.has(link.key);
  // The midpoint of the curve, for the count.
  const mid = { x: (start.x + 2 * control.x + end.x) / 4, y: (start.y + 2 * control.y + end.y) / 4 };
  return svg(
    "g",
    {
      class: `map-link stance-${link.stance}${isSelected ? " selected" : ""}${dimmed ? " dimmed" : ""}`,
      tabindex: "0",
      role: "button",
      "aria-label": label,
      "aria-pressed": String(isSelected),
      onClick: (event) => {
        event.stopPropagation();
        select();
      },
      onKeyDown: (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          select();
        }
      },
    },
    svg("title", {}, label),
    // A wide invisible line, easier to hit than the arrow itself.
    svg("path", { d, class: "map-hit" }),
    svg("path", {
      d,
      class: "map-line",
      "stroke-width": Math.min(2.5 + (count - 1) * 1.5, 8),
      "marker-end": `url(#map-arrow-${link.stance})`,
    }),
    count > 1
      ? svg(
          "g",
          { class: "map-count" },
          svg("circle", { cx: mid.x, cy: mid.y, r: 11 }),
          svg("text", { x: mid.x, y: mid.y, "dominant-baseline": "central", "text-anchor": "middle" }, String(count)),
        )
      : null,
  );
}

/** One arrowhead per stance, in its colour. */
function markers() {
  return svg(
    "defs",
    {},
    STANCES.map((stance) =>
      svg(
        "marker",
        {
          id: `map-arrow-${stance}`,
          class: `stance-${stance}`,
          viewBox: "0 0 10 10",
          refX: 8,
          refY: 5,
          markerWidth: 5,
          markerHeight: 5,
          orient: "auto-start-reverse",
        },
        svg("path", { d: "M0,0 L10,5 L0,10 z", fill: "currentColor" }),
      ),
    ),
  );
}

// --- nodes ------------------------------------------------------------------------------------

function nodeFor(id, speaker, layout, selected, names, onSelect, drawArrows, drawing) {
  const place = layout.nodes.get(id);
  const isSelected = selected?.kind === "node" && selected.key === id;
  const box = svg("foreignObject", {
    x: place.x - NODE_WIDTH / 2,
    y: place.y - FACE / 2 - 4,
    width: NODE_WIDTH,
    height: NODE_WIDTH,
    class: "map-node-box",
  });
  const button = h(
    "button",
    {
      type: "button",
      class: `map-node${id === PROPOSAL ? " proposal" : ""}${isSelected ? " selected" : ""}`,
      "aria-pressed": String(isSelected),
      "aria-label": t("ui.map.node_label", { name: names.get(id) }),
      onClick: (event) => {
        event.stopPropagation();
        if (!moved) onSelect(isSelected ? null : { kind: "node", key: id });
      },
    },
    speaker ? avatar(speaker, { size: FACE }) : h("span", { class: "map-table", "aria-hidden": "true" }),
    h("span", { class: "map-node-name" }, names.get(id)),
    speaker?.title ? h("span", { class: "map-node-title" }, speaker.title) : null,
  );
  box.append(button);

  // Dragging the face moves it; a short press is still a click.
  let moved = false;
  button.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    event.stopPropagation();
    const start = toDrawing(drawing, event);
    const origin = { ...place };
    moved = false;
    button.setPointerCapture(event.pointerId);
    const move = (e) => {
      const now = toDrawing(drawing, e);
      const dx = now.x - start.x;
      const dy = now.y - start.y;
      if (!moved && Math.hypot(dx, dy) < 4) return;
      moved = true;
      place.x = clamp(origin.x + dx, 40, layout.size.width - 40);
      place.y = clamp(origin.y + dy, 40, layout.size.height - 40);
      box.setAttribute("x", place.x - NODE_WIDTH / 2);
      box.setAttribute("y", place.y - FACE / 2 - 4);
      drawArrows();
    };
    const up = () => {
      button.removeEventListener("pointermove", move);
      button.removeEventListener("pointerup", up);
      button.removeEventListener("pointercancel", up);
    };
    button.addEventListener("pointermove", move);
    button.addEventListener("pointerup", up);
    button.addEventListener("pointercancel", up);
  });
  return box;
}

// --- moving and zooming the whole map ---------------------------------------------------------

function panAndZoom(drawing, layout, onBackgroundClick) {
  const apply = () => drawing.setAttribute("viewBox", viewBox(layout.view));
  drawing.addEventListener(
    "wheel",
    (event) => {
      // With Ctrl (or a pinch on a touchpad), so the wheel alone still scrolls the page.
      if (!event.ctrlKey && !event.metaKey) return;
      event.preventDefault();
      // Zoom around the pointer: what is under it stays under it.
      const at = toDrawing(drawing, event);
      const factor = event.deltaY > 0 ? 1.12 : 1 / 1.12;
      const v = layout.view;
      const width = clamp(v.width * factor, layout.size.width / 4, layout.size.width * 2);
      const scale = width / v.width;
      layout.view = {
        x: at.x - (at.x - v.x) * scale,
        y: at.y - (at.y - v.y) * scale,
        width,
        height: v.height * scale,
      };
      apply();
    },
    { passive: false },
  );
  drawing.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || event.target.closest(".map-link, .map-node")) return;
    const start = { x: event.clientX, y: event.clientY };
    const origin = { ...layout.view };
    let moved = false;
    drawing.setPointerCapture(event.pointerId);
    const move = (e) => {
      const ratio = layout.view.width / drawing.getBoundingClientRect().width;
      const dx = (e.clientX - start.x) * ratio;
      const dy = (e.clientY - start.y) * ratio;
      if (Math.hypot(dx, dy) > 3) moved = true;
      layout.view = { ...origin, x: origin.x - dx, y: origin.y - dy };
      apply();
      drawing.classList.add("panning");
    };
    const up = () => {
      drawing.removeEventListener("pointermove", move);
      drawing.removeEventListener("pointerup", done);
      drawing.removeEventListener("pointercancel", cancel);
      drawing.classList.remove("panning");
    };
    const done = () => {
      up();
      if (!moved) onBackgroundClick();
    };
    // A touch the browser takes over (to scroll, say) ends the drag without a click.
    const cancel = () => up();
    drawing.addEventListener("pointermove", move);
    drawing.addEventListener("pointerup", done);
    drawing.addEventListener("pointercancel", cancel);
  });
}

// --- geometry ---------------------------------------------------------------------------------

/** The links to keep bright: the selected one, or every link of the selected node. */
function focusOf(selected, links) {
  if (!selected) return null;
  if (selected.kind === "link") return new Set([selected.key]);
  return new Set(links.filter((l) => l.from === selected.key || l.to === selected.key).map((l) => l.key));
}

/** A point `distance` away from `point`, towards `target`. */
function towards(point, target, distance) {
  const length = Math.hypot(target.x - point.x, target.y - point.y) || 1;
  return {
    x: point.x + ((target.x - point.x) / length) * distance,
    y: point.y + ((target.y - point.y) / length) * distance,
  };
}

function toDrawing(drawing, event) {
  const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(drawing.getScreenCTM().inverse());
  return { x: point.x, y: point.y };
}

const viewBox = (v) => `${v.x} ${v.y} ${v.width} ${v.height}`;
const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
