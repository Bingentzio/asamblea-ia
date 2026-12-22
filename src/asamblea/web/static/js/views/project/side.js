// The side column of the project: what will be sent, and the latest reviews.
import { errorBox } from "../../components.js";
import { h } from "../../dom.js";
import { t } from "../../texts.js";

const STATUS_COLOUR = { approved: "support", minutes_draft: "qualify", interrupted: "rebut" };
const DECISION_COLOUR = { accepted: "support", pending: "qualify", rejected: "rebut" };
const MINUTES_READY = ["minutes_draft", "approved"];

/** The files that will be sent, each with a box to leave it out. */
export function contextBlock({ state, form, changed }) {
  const { included, left_out: leftOut, error } = state.context;
  // Unticked files are not in `included`, but stay listed so they can be ticked again.
  const files = [...included.map((f) => f.path), ...form.excluded].sort();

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
        h("span", { class: "mono" }, path),
      ),
    );

  return h(
    "section",
    { class: "side-block" },
    h("h2", {}, t("ui.project.send_title")),
    error ? errorBox(error) : null,
    state.project.folders.length ? null : h("p", { class: "muted" }, t("ui.project.no_folders")),
    h("ul", { class: "files" }, files.map(fileRow)),
    leftOut.length ? h("p", { class: "small muted" }, t("ui.project.left_out", { files: leftOut.join(", ") })) : null,
  );
}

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
