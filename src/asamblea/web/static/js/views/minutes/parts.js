// Small pieces every part of the minutes screen is built with.
import { h } from "../../dom.js";
import { t, tn } from "../../texts.js";

/** A proposal with its amendments is one long paragraph: shown a sentence per line when long. */
export function asSentences(value) {
  const parts = value
    .split("\n")
    .flatMap((line) => line.split(/(?<=[.!?…»])\s+(?=[A-ZÁÉÍÓÚÑ¿¡«"])/))
    .map((part) => part.trim())
    .filter(Boolean);
  return parts.length < 3 ? value : h("ul", { class: "sentences" }, parts.map((part) => h("li", {}, part)));
}

/** One step of the debate, as figures: the big number first, what it counts after. */
export function step(title, figures) {
  const shown = figures.filter(([count]) => count);
  return h(
    "div",
    { class: "step" },
    h("span", { class: "step-title" }, title),
    shown.length
      ? shown.map(([count, key, tone]) => h("span", { class: tone ? `figure figure-${tone}` : "figure" }, h("strong", {}, String(count)), " ", tn(`ui.minutes.steps_${key}`, count)))
      : h("span", { class: "figure muted" }, t("ui.minutes.steps_nothing")),
  );
}

/** `kind` places the section in the two-column layout of wide screens. */
export function section(kind, title, ...children) {
  return h("section", { class: `minutes-section section-${kind}` }, h("h2", {}, title), children);
}

export function list(lines) {
  return h("ul", {}, lines.map((line) => h("li", {}, line)));
}
