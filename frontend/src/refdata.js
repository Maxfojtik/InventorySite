import { computed, ref } from 'vue'
import { api } from './api.js'

// Locations + categories, shared by the views that need them.
const locations = ref([])
const categories = ref([])

export async function reloadRefData() {
  ;[locations.value, categories.value] = await Promise.all([api('/locations'), api('/categories')])
}

// id -> "Shop › Shelf 2 › Bin A1"
const locationPaths = computed(() => {
  const byId = new Map(locations.value.map((l) => [l.id, l]))
  const paths = new Map()
  for (const loc of locations.value) {
    const parts = []
    const seen = new Set()
    for (let cur = loc; cur && !seen.has(cur.id); cur = byId.get(cur.parent_id)) {
      seen.add(cur.id)
      parts.unshift(cur.name)
    }
    paths.set(loc.id, parts.join(' › '))
  }
  return paths
})

const sortedLocations = computed(() =>
  [...locations.value].sort((a, b) =>
    locationPaths.value.get(a.id).localeCompare(locationPaths.value.get(b.id)),
  ),
)

export function useRefData() {
  return { locations, categories, locationPaths, sortedLocations, reloadRefData }
}
