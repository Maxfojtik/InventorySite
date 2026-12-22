import { ref } from 'vue'
import { api } from './api.js'

const PAGE = 100
const MAX = 500 // most the API returns at once

// A list of items loaded a page at a time. getParams returns the filters, or
// null for an empty list.
export function useItemList(getParams) {
  const items = ref([])
  const more = ref(false)
  const loading = ref(false)
  const error = ref('')
  let seq = 0 // ignore answers to older searches

  async function fetchPage(offset, size) {
    const params = getParams()
    const mine = ++seq
    error.value = ''
    if (!params) {
      items.value = []
      more.value = false
      loading.value = false
      return
    }
    loading.value = true
    try {
      // One extra row tells us whether there is another page.
      const limit = Math.min(size + 1, MAX)
      const rows = await api('/items', { params: { ...params, limit, offset } })
      if (mine !== seq) return
      more.value = rows.length === limit
      const page = more.value ? rows.slice(0, -1) : rows
      if (offset) {
        const have = new Set(items.value.map((i) => i.id))
        items.value.push(...page.filter((i) => !have.has(i.id)))
      } else items.value = page
    } catch (e) {
      if (mine === seq) error.value = e.message
    } finally {
      if (mine === seq) loading.value = false
    }
  }

  return {
    items,
    more,
    loading,
    error,
    load: () => fetchPage(0, PAGE),
    loadMore: () => fetchPage(items.value.length, PAGE),
    // Same items again with fresh data, keeping the length of the list.
    refresh: () => fetchPage(0, Math.max(PAGE, items.value.length)),
  }
}
