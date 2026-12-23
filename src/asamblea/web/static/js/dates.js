// Dates as the person reads them, in the language of the interface. A day ("2026-12-22") is
// that day wherever they are; a moment in UTC ("2026-12-22T23:30:00+00:00") is shown on
// their own day.
import { t } from "./texts.js";

function parse(iso) {
  return iso.length > 10 ? new Date(iso) : new Date(`${iso}T00:00:00`);
}

function format(iso, options) {
  return iso ? parse(iso).toLocaleDateString(t("ui.common.locale"), options) : "";
}

/** "22 de diciembre de 2026". */
export const longDate = (iso) => format(iso, { day: "numeric", month: "long", year: "numeric" });

/** "22 dic 2026", or "22 dic" without the year. */
export const shortDate = (iso, { year = true } = {}) =>
  format(iso, year ? { day: "numeric", month: "short", year: "numeric" } : { day: "numeric", month: "short" });

/** "Diciembre de 2026": a heading over a month. */
export function monthOf(iso) {
  const text = format(iso, { month: "long", year: "numeric" });
  return text.charAt(0).toUpperCase() + text.slice(1);
}
