// Item attributes are edited as rows of { key, value } text boxes and stored
// as an object. A category's attribute_schema describes its fields:
// { resistance: { type: 'number' | 'text' | 'choice', unit, options, order } }

// Field names in the order set on the Tags & categories page.
export function fieldNames(schema) {
  return Object.keys(schema || {}).sort((a, b) => (schema[a]?.order ?? 0) - (schema[b]?.order ?? 0))
}

export function toRows(obj) {
  return Object.entries(obj || {}).map(([key, value]) => ({ key, value: String(value) }))
}

// Number fields are saved as numbers. Other values only become numbers when
// nothing is lost: "10" does, but codes like "0603" or "1e3" stay as typed.
function parseValue(v, type) {
  const n = Number(v)
  if (!Number.isFinite(n) || type === 'text' || type === 'choice') return v
  return type === 'number' || String(n) === v ? n : v
}

export function toObject(rows, schema) {
  const out = {}
  for (const { key, value } of rows) {
    const k = key.trim()
    const v = String(value).trim()
    if (!k || v === '') continue
    out[k] = parseValue(v, schema?.[k]?.type)
  }
  return out
}

// Puts the category's fields first, adding empty rows for missing ones, and
// drops empty rows left over from another category. `fixed` rows are fields
// of the category, so their name isn't editable.
export function addSchemaRows(rows, category) {
  const schema = category?.attribute_schema
  const names = fieldNames(schema)
  const fields = names.map((key) => ({
    key,
    value: rows.find((r) => r.key === key)?.value ?? '',
    fixed: true,
  }))
  const others = rows
    .filter((r) => !names.includes(r.key) && (!r.fixed || String(r.value).trim() !== ''))
    .map((r) => ({ key: r.key, value: r.value, fixed: false }))
  rows.splice(0, rows.length, ...fields, ...others)
}

// For display: [{ key, value, unit }], category fields first.
export function attrList(item) {
  const schema = item.category?.attribute_schema
  const attrs = item.attributes || {}
  const names = fieldNames(schema).filter((k) => k in attrs)
  return [...names, ...Object.keys(attrs).filter((k) => !names.includes(k))].map((key) => ({
    key,
    value: attrs[key],
    unit: schema?.[key]?.unit || '',
  }))
}
