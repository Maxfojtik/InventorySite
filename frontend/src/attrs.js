// Item attributes are edited as rows of { key, value } text boxes and stored
// as an object. Values that look like numbers are saved as numbers.

export function toRows(obj) {
  return Object.entries(obj || {}).map(([key, value]) => ({ key, value: String(value) }))
}

export function toObject(rows) {
  const out = {}
  for (const { key, value } of rows) {
    const k = key.trim()
    const v = String(value).trim()
    if (!k || v === '') continue
    out[k] = !Number.isNaN(Number(v)) ? Number(v) : v
  }
  return out
}

// Adds empty rows for a category's schema fields that aren't there yet.
export function addSchemaRows(rows, category) {
  const have = new Set(rows.map((a) => a.key))
  for (const key of Object.keys(category?.attribute_schema || {})) {
    if (!have.has(key)) rows.push({ key, value: '' })
  }
}
