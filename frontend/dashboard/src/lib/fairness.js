// Fair dispatch: the parts of a driver's score, as saved with the decision.
export const QUESTION_TOPICS = {
  I_WAS_CLOSER: "I was closer", LOCATION_WRONG: "My location was wrong",
  FEW_ORDERS: "I get too few orders", OTHER: "Something else",
};
export const PART_LABELS = {
  travel: "Travel time", urgency: "Distance, more if it may be late", workload: "Orders in hand", position: "Busy areas",
};
/** The parts that add to a score. Decisions saved before parts were kept show one bar. */
export const scoreParts = ({ parts, score }) => (parts
  ? Object.keys(PART_LABELS).map((name) => ({ name, value: Math.max(0, parts[name] ?? 0) })).filter((p) => p.value > 0)
  : [{ name: "travel", value: Math.max(0, score) }]);
