// The side column of the project: the latest reviews. What is sent is in files.js.
import { h } from "../../dom.js";
import { t } from "../../texts.js";

const STATUS_COLOUR = { approved: "support", minutes_draft: "qualify", interrupted: "rebut" };
const DECISION_COLOUR = { accepted: "support", pending: "qualify", rejected: "rebut" };
const MINUTES_READY = ["minutes_draft", "approved"];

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
