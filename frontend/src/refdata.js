import { computed, ref } from 'vue'
import { api } from './api.js'

// Locations (folders), categories and tags, shared by the views that need them.
const locations = ref([])
const categories = ref([])
const tags = ref([])

export async function reloadRefData() {
  ;[locations.value, categories.value, tags.value] = await Promise.all([
    api('/locations'),
    api('/categories'),
    api('/tags'),
  ])
}

const byId = computed(() => new Map(locations.value.map((l) => [l.id, l])))

// id -> [root, ..., the location itself]
const locationChains = computed(() => {
  const chains = new Map()
  for (const loc of locations.value) {
    const chain = []
    const seen = new Set()
    for (let cur = loc; cur && !seen.has(cur.id); cur = byId.value.get(cur.parent_id)) {
      seen.add(cur.id)
      chain.unshift(cur)
    }
    chains.set(loc.id, chain)
  }
  return chains
})

// id -> "Home / Office / Kallax"
const locationPaths = computed(() => {
  const paths = new Map()
  for (const [id, chain] of locationChains.value) paths.set(id, chain.map((l) => l.name).join(' / '))
  return paths
})

const sortedLocations = computed(() =>
  [...locations.value].sort((a, b) =>
    locationPaths.value.get(a.id).localeCompare(locationPaths.value.get(b.id), undefined, { numeric: true }),
  ),
)

// parent id (null = top level) -> child folders, sorted by name
const childrenOf = computed(() => {
  const map = new Map()
  for (const l of locations.value) {
    const key = l.parent_id ?? null
    if (!map.has(key)) map.set(key, [])
    map.get(key).push(l)
  }
  for (const list of map.values()) list.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }))
  return map
})

// The folder and every folder below it.
function subtreeIds(id) {
  const out = new Set()
  const stack = [id]
  while (stack.length) {
    const cur = stack.pop()
    if (out.has(cur)) continue
    out.add(cur)
    for (const c of childrenOf.value.get(cur) ?? []) stack.push(c.id)
  }
  return out
}

export function useRefData() {
  return {
    locations,
    categories,
    tags,
    locationPaths,
    locationChains,
    sortedLocations,
    childrenOf,
    subtreeIds,
    reloadRefData,
  }
}

// Tag colour names (stored on the tag) -> CSS colour
export const TAG_COLORS = {
  gray: '#7b8494',
  red: '#d9483b',
  orange: '#e07a1f',
  yellow: '#c9a40a',
  green: '#3a9a4d',
  teal: '#1f9a96',
  blue: '#2f6fde',
  purple: '#8a52d6',
  pink: '#d14d8f',
}
