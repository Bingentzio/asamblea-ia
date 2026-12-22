// The side column of the project: the latest reviews. What is sent is in files.js.
//
// However many reviews a project has, the column keeps its size: the latest few,
// one line each, and the rest one click away in a box with its own scroll and a
// filter.
import { h } from "../../dom.js";
import { t } from "../../texts.js";

const STATUS_COLOUR = { approved: "support", minutes_draft: "qualify", interrupted: "rebut" };
const DECISION_COLOUR = { accepted: "support", pending: "qualify", rejected: "rebut" };
const MINUTES_READY = ["minutes_draft", "approved"];
// Reviews shown before "see all".
const LATEST = 5;
// With more than this many, the full list gets a filter.
const FILTER_FROM = 8;

/**
 * ctx: { state, redraw }. state.reviewList is what is listed: "latest", "all" or
 * "archived"; state.reviewQuery, the filter typed over a full list.
 */
export function recentReviews({ state, redraw }) {
  const archived = state.reviews.filter((r) => r.archived);
  const showingArchived = state.reviewList === "archived" && archived.length > 0;
  const reviews = showingArchived ? archived : state.reviews.filter((r) => !r.archived);
  const all = showingArchived || state.reviewList === "all" || reviews.length <= LATEST;
  const show = (list) => {
    state.reviewList = list;
    state.reviewQuery = "";
    redraw();
  };
  const shown = all ? reviews : reviews.slice(0, LATEST);
  const list = h("ul", { class: all && reviews.length > LATEST ? "review-list scroll" : "review-list" }, shown.map(reviewLink));
  return h(
    "section",
    { class: "side-block" },
    h(
      "div",
      { class: "row-between" },
      h("h2", {}, showingArchived ? t("ui.project.archived_reviews") : t("ui.project.recent")),
      !showingArchived && reviews.length > LATEST
        ? h(
            "button",
            {
              type: "button",
              class: "link",
              onClick: () => show(state.reviewList === "all" ? "latest" : "all"),
            },
            state.reviewList === "all" ? t("ui.project.fewer_reviews") : t("ui.project.all_reviews", { count: reviews.length }),
          )
        : null,
    ),
    reviews.length ? null : h("p", { class: "muted" }, t("ui.project.no_reviews")),
    all && reviews.length > FILTER_FROM ? filter(list, state) : null,
    reviews.length ? list : null,
    archived.length
      ? h(
          "button",
          {
            type: "button",
            class: "link small",
            onClick: () => show(showingArchived ? "latest" : "archived"),
          },
          showingArchived ? t("ui.project.back_to_reviews") : t("ui.project.show_archived", { count: archived.length }),
        )
      : null,
  );
}

/**
 * Hides the rows that do not have the text. It works on the rows already drawn,
 * without a redraw, so the box keeps its focus while typing; the text is kept in
 * state.reviewQuery, so another redraw (a file ticked) does not lose it.
 */
function filter(list, state) {
  const apply = () => {
    const wanted = state.reviewQuery.trim().toLowerCase();
    for (const row of list.children) row.hidden = wanted !== "" && !row.textContent.toLowerCase().includes(wanted);
  };
  apply();
  return h("input", {
    type: "search",
    value: state.reviewQuery,
    placeholder: t("ui.project.review_search"),
    "aria-label": t("ui.project.review_search"),
    onInput: (event) => {
      state.reviewQuery = event.target.value;
      apply();
    },
  });
}

/** A review in one line, with its state and date; finished ones open on their minutes. */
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
    h(
      "a",
      { href, title: review.question },
      h("span", { class: "question" }, review.question),
      h("span", { class: "small" }, h("span", { class: `text-${colour}` }, label), h("span", { class: "muted" }, ` · ${shortDate(review.created_at)}`)),
    ),
  );
}

function shortDate(iso) {
  return new Intl.DateTimeFormat(t("ui.common.locale"), { day: "numeric", month: "short" }).format(new Date(iso));
}
