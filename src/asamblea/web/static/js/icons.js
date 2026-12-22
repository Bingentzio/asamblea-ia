// Icons, always shown next to a text (never on their own).
import { svg } from "./dom.js";

const PATHS = {
  support: "M7 11v9H3v-9zM7 11l4-8c2 0 3 1.5 2.5 3.5L13 9h6c1.5 0 2.3 1 2 2.5l-1.5 7c-.3 1-1 1.5-2 1.5H7",
  qualify: "M12 21v-8M12 13L5 6M12 13l7-7M5 11V6h5M14 6h5v5",
  rebut: "M6 6l12 12M18 6L6 18",
  project: "M4 6h6l2 2h8v11H4z",
  participants:
    "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM3 20c0-4 3-6 6-6s6 2 6 6M16 4.5a3.5 3.5 0 0 1 0 6.5M18 14.5c2 .8 3 2.8 3 5.5",
  libraries: "M5 4h4v16H5zM9 4h4v16H9zM14.5 5l3.8-1 3.7 15-3.9 1z",
  minutes_book: "M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3zM9 9h6M9 13h6",
  connections: "M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4",
  check: "M4 12l5 5L20 6",
  cross: "M6 6l12 12M18 6L6 18",
  question: "M9 9a3 3 0 1 1 4 2.8c-.7.3-1 .9-1 1.7V15M12 18.5v.5",
  pause: "M8 5v14M16 5v14",
  sun: "M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  moon: "M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z",
  auto: "M12 3a9 9 0 1 0 0 18zM12 3a9 9 0 0 1 0 18",
  // A raised hand, to vote: four fingers, the thumb and the palm.
  hand: "M8 12V5a1.5 1.5 0 0 1 3 0v6M11 10V3.5a1.5 1.5 0 0 1 3 0V10M14 10V5a1.5 1.5 0 0 1 3 0v7M8 12l-1.6-2a1.5 1.5 0 0 0-2.3 1.9L7.5 17c1.3 2.4 3 4 6 4 3.5 0 5.5-2.5 5.5-6V8.5a1.5 1.5 0 0 0-3 0",
};
PATHS.folder = PATHS.project; // the same drawing

export function icon(name, size = 18) {
  return svg(
    "svg",
    {
      width: size,
      height: size,
      viewBox: "0 0 24 24",
      fill: "none",
      stroke: "currentColor",
      "stroke-width": 2.3,
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
      "aria-hidden": "true",
      class: "icon",
    },
    svg("path", { d: PATHS[name] || PATHS.question }),
  );
}
