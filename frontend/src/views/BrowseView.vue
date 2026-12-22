<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api.js'
import CheckoutStatus from '../components/CheckoutStatus.vue'
import ItemPhotos from '../components/ItemPhotos.vue'
import LocationPicker from '../components/LocationPicker.vue'
import TagChips from '../components/TagChips.vue'
import { editMode } from '../editmode.js'
import { useItemList } from '../itemlist.js'
import { useRefData } from '../refdata.js'

// Folder browser: Home / Office / Kallax / Connectors. Sub-folders first,
// then the items filed directly in this folder (or everything below it).
// /browse = top level, /browse/none = items with no folder.
const route = useRoute()
const router = useRouter()
const { locations, locationPaths, locationChains, childrenOf, subtreeIds, reloadRefData } = useRefData()

const counts = ref(new Map()) // location id (or null) -> items directly in it
const error = ref('')
const deep = ref(localStorage.getItem('browse-deep') === '1')
const photosFor = ref(null)
const moving = ref(null) // { loc, to }

const param = computed(() => route.params.id)
const unsorted = computed(() => param.value === 'none')
const currentId = computed(() => (param.value && !unsorted.value ? Number(param.value) : null))
const current = computed(() => locations.value.find((l) => l.id === currentId.value) ?? null)
const chain = computed(() => (currentId.value ? locationChains.value.get(currentId.value) ?? [] : []))
const folders = computed(() => (unsorted.value ? [] : childrenOf.value.get(currentId.value) ?? []))
const unsortedCount = computed(() => counts.value.get(null) ?? 0)

function total(id) {
  let n = 0
  for (const x of subtreeIds(id)) n += counts.value.get(x) ?? 0
  return n
}

async function loadCounts() {
  const rows = await api('/locations/counts')
  counts.value = new Map(rows.map((r) => [r.location_id, r.count]))
}

const { items, more, loading: loadingItems, error: itemsError, load: loadItems, loadMore } = useItemList(() => {
  if (unsorted.value) return { unassigned: true }
  if (!currentId.value) return null // top level: folders only
  return { location_id: currentId.value, recursive: deep.value || '' }
})

async function refresh() {
  error.value = ''
  try {
    await Promise.all([reloadRefData(), loadCounts()])
  } catch (e) {
    error.value = e.message
  }
}

watch(param, () => route.name === 'browse' && loadItems())
watch(deep, (v) => {
  localStorage.setItem('browse-deep', v ? '1' : '0')
  loadItems()
})

function onUpdated(updated) {
  const i = items.value.findIndex((x) => x.id === updated.id)
  if (i >= 0) items.value[i] = updated
}

// --- folder actions (Edit mode) ---
async function run(fn) {
  if (!editMode.value) return
  error.value = ''
  try {
    await fn()
    await refresh()
  } catch (e) {
    error.value = e.message
  }
}

const addFolder = () => {
  const name = prompt(current.value ? `New folder in ${current.value.name}:` : 'New top-level folder:')
  if (!name?.trim()) return
  run(() => api('/locations', { method: 'POST', body: { name: name.trim(), parent_id: currentId.value } }))
}

const renameFolder = (loc) => {
  const name = prompt('Rename folder:', loc.name)
  if (!name?.trim() || name.trim() === loc.name) return
  run(() => api(`/locations/${loc.id}`, { method: 'PATCH', body: { name: name.trim() } }))
}

const startMove = (loc) => (moving.value = { loc, to: loc.parent_id ?? '' })

const doMove = () => {
  const { loc, to } = moving.value
  run(async () => {
    await api(`/locations/${loc.id}`, { method: 'PATCH', body: { parent_id: to || null } })
    moving.value = null
  })
}

const deleteFolder = (loc) => {
  if (!confirm(`Delete the empty folder "${locationPaths.value.get(loc.id)}"?`)) return
  run(async () => {
    await api(`/locations/${loc.id}`, { method: 'DELETE' })
    if (loc.id === currentId.value) router.push(loc.parent_id ? `/browse/${loc.parent_id}` : '/browse')
  })
}

onMounted(async () => {
  await refresh()
  await loadItems()
})
</script>

<template>
  <section class="card">
    <nav class="crumbs" aria-label="Folder path">
      <RouterLink to="/browse">All</RouterLink>
      <template v-for="c in chain" :key="c.id">
        <span class="sep">/</span>
        <RouterLink :to="`/browse/${c.id}`">{{ c.name }}</RouterLink>
      </template>
      <template v-if="unsorted">
        <span class="sep">/</span>
        <span>No folder</span>
      </template>
    </nav>

    <div v-if="current" class="folder-actions">
      <label class="check"><input v-model="deep" type="checkbox" /> Include sub-folders</label>
      <span class="spacer" />
      <RouterLink :to="{ path: '/intake', query: { location: current.id } }" class="add-link">+ Item here</RouterLink>
      <RouterLink :to="{ path: '/labels', query: { folder: current.id } }" class="add-link">QR label</RouterLink>
      <template v-if="editMode">
        <button class="link" @click="renameFolder(current)">Rename</button>
        <button class="link" @click="startMove(current)">Move</button>
        <button class="link danger" @click="deleteFolder(current)">Delete</button>
      </template>
    </div>

    <p v-if="error || itemsError" class="error">{{ error || itemsError }}</p>

    <ul class="rows">
      <li v-for="f in folders" :key="f.id">
        <RouterLink :to="`/browse/${f.id}`" class="row folder">
          <span class="icon" aria-hidden="true">📁</span>
          <span class="name">{{ f.name }}</span>
          <span class="muted count">{{ total(f.id) }}</span>
          <span class="muted chev" aria-hidden="true">›</span>
        </RouterLink>
      </li>
      <li v-if="!currentId && !unsorted && unsortedCount">
        <RouterLink to="/browse/none" class="row folder">
          <span class="icon" aria-hidden="true">📥</span>
          <span class="name muted">No folder</span>
          <span class="muted count">{{ unsortedCount }}</span>
          <span class="muted chev" aria-hidden="true">›</span>
        </RouterLink>
      </li>
    </ul>

    <button v-if="editMode && !unsorted" type="button" class="add-folder" @click="addFolder">+ Folder</button>
    <p v-if="!editMode && !unsorted && !folders.length && !items.length && !loadingItems" class="muted small">
      Empty. Switch on Edit mode to add folders.
    </p>

    <ul v-if="items.length" class="rows items">
      <li v-for="item in items" :key="item.id" class="row">
        <button
          class="pic-btn"
          :title="item.images.length ? 'Pictures' : 'No pictures'"
          :disabled="!item.images.length && !editMode"
          @click="photosFor = item"
        >
          <img v-if="item.images.length" :src="item.images[0].thumb_url" alt="" loading="lazy" />
          <span v-else class="muted">{{ editMode ? '+' : '' }}</span>
        </button>
        <div class="name">
          <RouterLink :to="`/items/${item.id}`" class="item-link">{{ item.name }}</RouterLink>
          <span class="muted small"> ×{{ item.quantity }}</span>
          <div v-if="item.tags.length"><TagChips :tags="item.tags" /></div>
          <div v-if="deep && item.location && item.location.id !== currentId" class="muted small">
            {{ locationPaths.get(item.location.id) }}
          </div>
          <CheckoutStatus :item="item" @updated="onUpdated" />
        </div>
      </li>
    </ul>
    <button v-if="more" type="button" class="load-more" :disabled="loadingItems" @click="loadMore">
      {{ loadingItems ? 'Loading…' : 'Load more' }}
    </button>
    <p v-if="!currentId && !unsorted && folders.length" class="labels-link">
      <RouterLink to="/labels" class="add-link">Print QR labels</RouterLink>
    </p>
  </section>

  <div v-if="moving" class="overlay" @click.self="moving = null">
    <form class="card sheet" role="dialog" aria-label="Move folder" @submit.prevent="doMove">
      <div class="sheet-head">
        <h2>Move “{{ moving.loc.name }}”</h2>
        <button type="button" class="link" @click="moving = null">Cancel</button>
      </div>
      <p class="muted small">Everything inside moves with it.</p>
      <LocationPicker v-model="moving.to" none-label="Top level" />
      <button type="submit">Move here</button>
    </form>
  </div>

  <ItemPhotos v-if="photosFor" :item="photosFor" :editable="editMode" @close="photosFor = null" />
</template>

<style scoped>
.crumbs { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.3rem; font-size: 1.05rem; margin-bottom: 0.6rem; }
.crumbs a { color: var(--accent); text-decoration: none; }
.crumbs a:last-of-type:not(:first-child) { color: var(--text); font-weight: 600; }
.sep { color: var(--muted); }
.folder-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem 1rem; margin-bottom: 0.5rem; }
.check { display: flex; align-items: center; gap: 0.4rem; }
.check input { padding: 0; }
.add-link { color: var(--accent); text-decoration: none; white-space: nowrap; }
.rows { list-style: none; margin: 0; padding: 0; }
.rows > li { border-bottom: 1px solid var(--border); }
.row { display: flex; align-items: center; gap: 0.75rem; padding: 0.55rem 0.2rem; }
a.row { color: inherit; text-decoration: none; }
a.row:hover { background: var(--bg); }
.row .name { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.icon { font-size: 1.2rem; }
.count { font-variant-numeric: tabular-nums; }
.chev { font-size: 1.3rem; line-height: 1; }
.items { margin-top: 0.75rem; border-top: 1px solid var(--border); }
.items .row { align-items: flex-start; }
.labels-link { margin: 0.75rem 0 0; }
.add-folder { margin-top: 0.6rem; background: transparent; color: var(--accent); border-style: dashed; }
</style>
