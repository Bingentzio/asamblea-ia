// Who supports, qualifies or rebuts whom, read from the statements.
//
// A stance names whom it answers (`target`); one that names nobody answers the
// proposal on the table, drawn in the middle. The initial reports are left out:
// they are written blind, so they answer nobody.

/** The id of the proposal's node; no speaker can have it (ids are slugs). */
export const PROPOSAL = "proposal";

/**
 * One link per speaker, target and stance, with every stance it gathers, so a
 * speaker who rebuts the same person twice gives one thicker arrow.
 * filters: { item: agenda item id or null (all), round: number or null (all) }.
 */
export function debateLinks(view, { item = null, round = null } = {}) {
  const speakers = new Set(view.speakers.map((s) => s.id));
  const links = new Map();
  for (const statement of view.statements) {
    if (statement.round === 0 || (round !== null && statement.round !== round)) continue;
    for (const stance of statement.stances) {
      if (item !== null && stance.agenda_item_id !== item) continue;
      // A target that is not a speaker (or the speaker themself) answers the proposal.
      const target =
        stance.target && speakers.has(stance.target) && stance.target !== statement.profile_id
          ? stance.target
          : PROPOSAL;
      const key = `${statement.profile_id}>${target}>${stance.stance}`;
      if (!links.has(key)) {
        links.set(key, { key, from: statement.profile_id, to: target, stance: stance.stance, said: [] });
      }
      links.get(key).said.push({ statement, stance });
    }
  }
  return [...links.values()];
}

/** The rounds with statements that can answer someone (not the initial reports). */
export function debateRounds(view) {
  return [...new Set(view.statements.map((s) => s.round).filter((r) => r > 0))].sort((a, b) => a - b);
}
