import { api } from './api.js'

const queues = new WeakMap() // item -> { pending, busy }

// Changes the number on screen at once and sends the difference. Taps made
// while a request is under way are added up and sent next, so none are lost.
export async function bumpQuantity(item, delta) {
  if (item.quantity + delta < 0) return
  let q = queues.get(item)
  if (!q) queues.set(item, (q = { pending: 0, busy: false }))
  item.quantity += delta
  q.pending += delta
  if (q.busy) return
  q.busy = true
  let sending = 0
  try {
    while (q.pending) {
      sending = q.pending
      q.pending = 0
      const updated = await api(`/items/${item.id}/adjust`, { method: 'POST', body: { delta: sending } })
      sending = 0
      Object.assign(item, updated, { quantity: updated.quantity + q.pending })
    }
  } catch (e) {
    item.quantity -= sending + q.pending
    q.pending = 0
    throw e
  } finally {
    q.busy = false
  }
}
