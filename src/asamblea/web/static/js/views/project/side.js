// The side column of the project: what will be sent, and the latest reviews.
import { errorBox } from "../../components.js";
import { h } from "../../dom.js";
import { t } from "../../texts.js";

const STATUS_COLOUR = { approved: "support", minutes_draft: "qualify", interrupted: "rebut" };
const DECISION_COLOUR = { accepted: "support", pending: "qualify", rejected: "rebut" };
const MINUTES_READY = ["minutes_draft", "approved"];

/**
 * What the participants will read: the files of the project's folders. Each has a
 * box to leave it out of this review only; the files themselves are never touched.
 */
export function contextBlock({ state, form, changed }) {
  const { included, left_out: leftOut, budget, error } = state.context;
  const sizes = new Map(included.map((f) => [f.path, f.size]));
  // Unticked files are not in `included`, but stay listed so they can be ticked again.
  const files = [...sizes.keys(), ...form.excluded].sort();
  const used = included.reduce((sum, f) => sum + f.size, 0);

  const fileRow = (path) =>
    h(
      "li",
      {},
      h(
        "label",
        { class: "check" },
        h("input", {
          type: "checkbox",
          checked: !form.excluded.has(path),
          onChange: (event) => {
            if (event.target.checked) form.excluded.delete(path);
            else form.excluded.add(path);
            changed({ context: true });
          },
        }),
        h("span", { class: "mono grow-text" }, path),
        sizes.has(path) ? h("span", { class: "small muted" }, kb(sizes.get(path))) : null,
      ),
    );

  return h(
    "section",
    { class: "side-block" },
    h("h2", {}, t("ui.project.send_title")),
    h("p", { class: "small muted" }, t("ui.project.send_explained")),
    error ? errorBox(error) : null,
    state.project.folders.length ? null : h("p", { class: "muted" }, t("ui.project.no_folders")),
    h("ul", { class: "files" }, files.map(fileRow)),
    budget
      ? h(
          "div",
          { class: "budget" },
          h("span", { class: "bar", "aria-hidden": "true" }, h("span", { class: "segment", style: `width:${Math.min(100, (100 * used) / budget)}%` })),
          h("span", { class: "small muted" }, t("ui.project.budget", { used: kb(used), budget: kb(budget) })),
        )
      : null,
    leftOut.length ? h("p", { class: "small notice warning" }, t("ui.project.left_out", { files: leftOut.join(", ") })) : null,
    h("p", { class: "small muted" }, t("ui.project.read_only")),
  );
}

const kb = (chars) => `${Math.max(1, Math.round(chars / 1000))} KB`;

export function recentReviews(reviews) {
  return h(
    "section",
    { class: "side-block" },
    h("h2", {}, t("ui.project.recent")),
    reviews.length
      ? h("ul", { class: "review-list" }, reviews.map(reviewLink))
      : h("p", { class: "muted" }, t("ui.project.no_reviews")),
  );
}

/** A review with its state; finished ones open on their minutes. */
function reviewLink(review) {
  const approved = review.status === "approved";
  const label =
    approved && review.decision
      ? `${t("review_status.approved")} · ${t(`decisions.${review.decision}`)}`
      : t(`review_status.${review.status}`);
  const colour = (approved ? DECISION_COLOUR[review.decision] : STATUS_COLOUR[review.status]) ?? "muted";
  const href = `#/revision/${review.id}${MINUTES_READY.includes(review.status) ? "/acta" : ""}`;
  return h(
    "li",
    {},
    h("a", { href }, h("strong", {}, review.question), h("span", { class: `small text-${colour}` }, label)),
  );
}
