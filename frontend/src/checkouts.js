import { ref } from 'vue'
import { api } from './api.js'

// Count of things checked out right now, shown in the top bar.
export const outCount = ref(0)

export async function refreshOutCount() {
  try {
    outCount.value = (await api('/checkouts', { params: { open: true, limit: 500 } })).length
  } catch {
    // top-bar badge only; ignore
  }
}

export function isOverdue(co) {
  return !co.checked_in_at && co.due_at && new Date(co.due_at) < new Date()
}

const dayFmt = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' })

// "today", "yesterday", "3 days ago", "Dec 2"
export function ago(iso) {
  const d = new Date(iso)
  const days = Math.floor((startOfDay(new Date()) - startOfDay(d)) / 86400000)
  if (days <= 0) return 'today'
  if (days === 1) return 'yesterday'
  if (days < 7) return `${days} days ago`
  return dayFmt.format(d)
}

// "due today", "due tomorrow", "due Dec 24", "2 days overdue"
export function dueLabel(iso) {
  const d = new Date(iso)
  const days = Math.round((startOfDay(d) - startOfDay(new Date())) / 86400000)
  if (d < new Date() && days < 0) return days === -1 ? '1 day overdue' : `${-days} days overdue`
  if (days <= 0) return d < new Date() ? 'overdue' : 'due today'
  if (days === 1) return 'due tomorrow'
  return `due ${dayFmt.format(d)}`
}

function startOfDay(d) {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate())
}
