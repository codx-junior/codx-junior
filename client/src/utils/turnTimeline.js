/**
 * Composition of one slice of the turn timeline (`ChatTurnTimeline.vue`).
 *
 * The bar draws a `div` per slice keyed by `segment.key`, and the writer of
 * that key must win over the FAMILY key: `describeSegment` spreads a visual of
 * `utils/toolVisuals.js`, which carries its own `key` ('run', 'read', 'think'…).
 * Composing the object as
 *
 *   { key: `${kind}-${index}`, ...describeSegment(entry) }
 *
 * made every call of the same family share one `:key` and Vue logged
 * `[Vue warn]: Duplicate keys found during update: "run"` while reusing the
 * wrong node mid-stream.
 *
 * Hence the fixed order below: the event, then its visual, then the geometry,
 * and the unique identity LAST. The family stays available as `categoryKey`.
 */

/**
 * Unique identity of a slice inside one turn.
 *
 * @param {string} kind slice kind: think | tool | phase | idle
 * @param {number} index position of the slice in the bar
 * @returns {string} key usable in `v-for`
 */
export function sliceKey(kind, index) {
  return `${String(kind || 'slice')}-${index}`
}

/**
 * Build the segment object consumed by the template.
 *
 * @param {object} entry slice of the waterfall (`kind`, `ms`, `at`, `tool`…)
 * @param {number} index position of the slice in the bar
 * @param {object} geometry `{ width, leftPct, spanPct }` in CSS units
 * @param {object} visual result of the component's `describeSegment(entry)`
 * @returns {object} segment with a UNIQUE `key` and the family in `categoryKey`
 */
export function composeSegment(entry, index, geometry, visual) {
  const { key: categoryKey, ...rest } = visual || {}
  return {
    ...entry,
    ...rest,
    ...geometry,
    // Family of the slice ('run', 'read', 'idle'…): kept for whoever groups
    categoryKey: categoryKey || 'other',
    // Unique identity of the slice — never the family
    key: sliceKey(entry?.kind, index)
  }
}

/**
 * Keys of a rendered timeline. Returns the duplicates when the bar is broken.
 *
 * @param {object[]} segments result of the component's `segments` computed
 * @returns {{ keys: string[], duplicates: string[] }}
 */
export function duplicateKeys(segments) {
  const keys = (segments || []).map(segment => segment.key)
  const seen = new Set()
  const duplicates = new Set()
  keys.forEach(key => {
    if (seen.has(key)) duplicates.add(key)
    seen.add(key)
  })
  return { keys, duplicates: [...duplicates] }
}
