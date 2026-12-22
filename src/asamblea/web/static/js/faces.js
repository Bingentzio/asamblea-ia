// Comic faces: bold black outline, flat colours and exaggerated expressions.
// Drawn in SVG from the profile's seed, with no AI and no network. Each feature
// is picked at random from the seed, never from the role. The face is never
// sent to a model.
import { svg } from "./dom.js";

const INK = "#16181D";

const BACKGROUNDS = ["#8FB8FF", "#FFD23F", "#F7A8C4", "#9BE0C4", "#D5C9FF", "#FF9A7B", "#BFD9E8", "#CDE59A", "#FFE08A", "#BFE3F2"];
const SKINS = ["#F6D3B5", "#F2C39B", "#EBB98E", "#D9A47C", "#C98B5E", "#A9693F", "#8F5A35", "#7A4B2C"];
const HAIR = ["#1F1A1A", "#3A2418", "#6B4226", "#8A3B12", "#D9582B", "#E8C15A", "#9A9A9A", "#2B2F3A"];
const CLOTHES = ["#E4572E", "#2447D8", "#1B7F4B", "#7A5BD0", "#FFFFFF", "#2B2F3A", "#FFD23F", "#16181D"];

// Hair over the forehead, drawn on top of the head.
const FRONT = {
  short: "M26 47 C20 20 42 10 56 15 C76 14 82 32 74 47 C71 38 66 34 58 35 C46 37 34 34 26 47 Z",
  curly: "M25 47 C14 41 18 28 27 28 C25 16 38 11 44 17 C48 7 62 9 63 17 C74 13 82 24 75 30 C84 36 81 45 74 47 C70 38 60 36 50 37 C40 36 30 38 25 47 Z",
  parted: "M27 47 C27 25 47 20 53 27 C61 22 73 29 73 47 C67 41 58 39 53 33 C46 40 35 41 27 47 Z",
  crest: "M26 47 L20 28 L33 30 L35 11 L47 23 L57 7 L62 23 L77 15 L74 31 L82 34 L74 47 C66 36 40 36 26 47 Z",
  cap: "M24 42 C24 12 76 12 76 42 L84 42 L84 47 L20 47 L20 42 Z",
  bald: null,
};
// Hair behind the head: long, a bob or a bun.
const BACK = {
  long: "M20 46 C14 10 86 10 80 46 L84 80 C72 86 28 86 16 80 Z",
  bob: "M22 46 C16 12 84 12 78 46 L78 70 C70 76 30 76 22 70 Z",
  bun: "M50 1 C63 1 64 19 50 20 C36 19 37 1 50 1 Z",
  none: null,
};
const BEARD = "M29 57 C29 80 42 90 50 90 C58 90 71 80 71 57 C66 67 60 64 50 64 C40 64 34 67 29 57 Z";
const MOUSTACHE = "M38 66 C42 61 48 62 50 64 C52 62 58 61 62 66 C56 67 52 66 50 65 C48 66 44 67 38 66 Z";
const GLASSES = "M31 51 a9 9 0 1 0 18 0 a9 9 0 1 0 -18 0 M51 51 a9 9 0 1 0 18 0 a9 9 0 1 0 -18 0 M49 50 L51 50";

// Comic marks that exaggerate a mood: blushing cheeks, a drop of sweat, an anger vein.
const CHEEKS = [
  { tag: "ellipse", cx: 34, cy: 63, rx: 5, ry: 3, fill: "#FF7A7A", stroke: "none", opacity: 0.7 },
  { tag: "ellipse", cx: 66, cy: 63, rx: 5, ry: 3, fill: "#FF7A7A", stroke: "none", opacity: 0.7 },
];
const SWEAT = [{ tag: "path", d: "M77 36 C74 42 73 45 77 46 C81 45 80 42 77 36 Z", fill: "#8FD3FF", "stroke-width": 2 }];
const VEIN = [{ tag: "path", d: "M70 22 Q74 26 78 22 M70 30 Q74 26 78 30", fill: "none", stroke: "#D42A20", "stroke-width": 3 }];

// Brows, mouth, inside of the mouth, where the eyes look and a comic mark, for each mood.
const MOODS = {
  neutral: { brows: "M33 39 L46 38 M54 38 L67 39", mouth: "M43 71 L58 71", inside: "none", look: 0, marks: [] },
  support: {
    brows: "M33 37 Q40 31 46 37 M54 37 Q60 31 67 37",
    mouth: "M38 66 Q50 71 62 66 Q60 80 50 80 Q40 80 38 66 Z",
    inside: "#FFFFFF",
    look: 0,
    marks: CHEEKS,
  },
  qualify: {
    brows: "M33 40 L46 40 M54 34 Q61 28 68 35",
    mouth: "M42 73 Q50 74 60 66",
    inside: "none",
    look: 1.5,
    marks: SWEAT,
  },
  rebut: {
    brows: "M32 34 L46 42 M54 42 L68 34",
    mouth: "M40 77 Q50 62 60 77 Z",
    inside: "#7A1F1F",
    look: -1,
    marks: VEIN,
  },
};

// Which hair and facial hair each style of face can get. Everything else (colours,
// glasses, the exact haircut) still comes from the seed. "" leaves it all to chance.
const STYLES = {
  "": { front: Object.keys(FRONT), back: Object.keys(BACK), facial: [null, null, null, BEARD, MOUSTACHE] },
  feminine: { front: ["short", "curly", "parted"], back: ["long", "bob"], facial: [null] },
  masculine: { front: Object.keys(FRONT), back: ["none"], facial: [null, null, BEARD, MOUSTACHE] },
};

/** The same seed (and style) always gives the same face. */
export function faceSvg(seed, mood = null, style = "") {
  const pick = picker(seed);
  const allowed = STYLES[style] ?? STYLES[""];
  const background = pick(BACKGROUNDS);
  const skin = pick(SKINS);
  const hair = pick(HAIR);
  const clothes = pick(CLOTHES);
  const front = FRONT[pick(allowed.front)];
  const back = BACK[pick(allowed.back)];
  const facialHair = pick(allowed.facial);
  const glasses = pick([false, false, true]);
  const m = MOODS[mood] ?? MOODS.neutral;

  const shape = (d, fill, extra = {}) => (d ? svg("path", { d, fill, ...extra }) : null);
  return svg(
    "svg",
    {
      // Slightly closer than the drawing, so the face reads at small sizes.
      viewBox: "6 6 88 88",
      width: "100%",
      height: "100%",
      "aria-hidden": "true",
      stroke: INK,
      "stroke-width": 3,
      "stroke-linejoin": "round",
      "stroke-linecap": "round",
    },
    svg("rect", { width: 100, height: 100, fill: background, stroke: "none" }),
    shape(back, hair),
    shape("M10 104 C12 84 34 82 42 78 L58 78 C66 82 88 84 90 104 Z", clothes),
    shape("M28 42 C28 22 72 22 72 42 L71 60 C70 74 58 82 50 82 C42 82 30 74 29 60 Z", skin),
    shape(facialHair, hair),
    shape(front, hair),
    eye(40, m.look),
    eye(60, m.look),
    shape(m.brows, "none", { "stroke-width": 3.6 }),
    shape("M50 54 L47 62 L51 62", "none", { "stroke-width": 2.2 }),
    shape(m.mouth, m.inside, { "stroke-width": 2.8 }),
    glasses ? shape(GLASSES, "none", { "stroke-width": 2.6 }) : null,
    m.marks.map(({ tag, ...attrs }) => svg(tag, attrs)),
  );
}

function eye(cx, look) {
  return [
    svg("ellipse", { cx, cy: 51, rx: 6.5, ry: 7.5, fill: "#FFFFFF", "stroke-width": 2.4 }),
    svg("circle", { cx: cx + (cx < 50 ? 1.5 : -1.5) + look, cy: 52, r: 2.6, fill: INK, stroke: "none" }),
  ];
}

/** Picks items one after another from a pseudo-random sequence fixed by the seed. */
function picker(seed) {
  let state = 0;
  for (const char of String(seed)) state = (Math.imul(state, 31) + char.codePointAt(0)) >>> 0;
  return (items) => {
    // mulberry32
    state = (state + 0x6d2b79f5) >>> 0;
    let x = state;
    x = Math.imul(x ^ (x >>> 15), x | 1);
    x ^= x + Math.imul(x ^ (x >>> 7), x | 61);
    const random = ((x ^ (x >>> 14)) >>> 0) / 4294967296;
    return items[Math.floor(random * items.length)];
  };
}
