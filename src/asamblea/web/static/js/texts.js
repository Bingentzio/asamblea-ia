// Interface texts, loaded once from the server (src/asamblea/texts/es.yaml).

let texts = {};

/** The limits the engine enforces (agenda items, speakers...), read from it: no copies here. */
export const limits = {};

export async function loadTexts() {
  const [textsResponse, limitsResponse] = await Promise.all([fetch("/api/texts"), fetch("/api/limits")]);
  texts = await textsResponse.json();
  Object.assign(limits, await limitsResponse.json());
}

/** t("ui.room.round", { n: 2 }) -> "Ronda 2". Missing keys show up as the key itself. */
export function t(key, values = {}) {
  let node = texts;
  for (const part of key.split(".")) {
    node = node && typeof node === "object" ? node[part] : undefined;
  }
  if (typeof node !== "string") return key;
  return node.replace(/\{(\w+)\}/g, (match, name) => (name in values ? String(values[name]) : match));
}

/** Like t(), with "<key>_one" when the count is 1 and that text exists: "1 ronda", "2 rondas". */
export function tn(key, count, values = {}) {
  const one = `${key}_one`;
  return t(count === 1 && t(one) !== one ? one : key, values);
}
