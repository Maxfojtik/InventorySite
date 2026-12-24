import { api } from './api.js'
import { toObject } from './attrs.js'

const queues = new WeakMap() // item -> promise of its last save

// Saves one field of an item and updates it in place. Attributes are stored
// as one object, so saves of the same item run one after the other: each
// starts from the result of the one before and none are lost.
function save(item, makeBody) {
  const run = async () => {
    const updated = await api(`/items/${item.id}`, { method: 'PATCH', body: makeBody() })
    // Not the quantity: +/- taps may still be on their way.
    const { category, location, attributes, updated_at } = updated
    Object.assign(item, { category, location, attributes, updated_at })
  }
  const result = (queues.get(item) ?? Promise.resolve()).then(run)
  queues.set(item, result.catch(() => {}))
  return result
}

export const saveCategory = (item, id) => save(item, () => ({ category_id: id || null }))
export const saveLocation = (item, id) => save(item, () => ({ location_id: id || null }))

// An empty value removes the attribute, like in the edit dialog.
export function saveAttribute(item, key, value) {
  return save(item, () => {
    const { [key]: _, ...others } = item.attributes
    const [parsed] = Object.values(toObject([{ key, value }], item.category?.attribute_schema))
    return { attributes: parsed === undefined ? others : { ...item.attributes, [key]: parsed } }
  })
}
