<script setup>
import { onActivated, reactive, ref, watch } from 'vue'
import { api } from '../api.js'
import { attrList } from '../attrs.js'
import CheckoutStatus from '../components/CheckoutStatus.vue'
import EditableField from '../components/EditableField.vue'
import ItemEditor from '../components/ItemEditor.vue'
import ItemPhotos from '../components/ItemPhotos.vue'
import LocationPicker from '../components/LocationPicker.vue'
import TagChips from '../components/TagChips.vue'
import { editMode } from '../editmode.js'
import { useItemList } from '../itemlist.js'
import { bumpQuantity } from '../quantity.js'
import { useRefData } from '../refdata.js'

// New items are added on the Intake page. Changing or deleting items here
// needs Edit mode (top bar); in View mode the list is read-only. In Edit mode
// a click on a category, location or attribute changes it in place.
const { categories, tags, locationPaths, reloadRefData } = useRefData()

const SORT_KEY = 'items-sort'
const filters = reactive({
  q: '',
  location_id: '',
  category_id: '',
  tag_id: '',
  checked_out: '',
  sort: localStorage.getItem(SORT_KEY) || 'name',
})
const photosFor = ref(null) // item whose picture dialog is open
const editing = ref(null) // item in the edit dialog

const { items, more, loading, error, load, loadMore, refresh } = useItemList(() => ({
  ...filters,
  // A folder filter also matches everything in its sub-folders.
  recursive: filters.location_id ? true : '',
}))

let t
watch(filters, () => {
  localStorage.setItem(SORT_KEY, filters.sort)
  clearTimeout(t)
  t = setTimeout(load, 200)
})

// Leaving Edit mode closes the edit dialog.
watch(editMode, (on) => {
  if (!on) editing.value = null
})

async function adjust(item, delta) {
  if (!editMode.value) return
  error.value = ''
  try {
    await bumpQuantity(item, delta)
  } catch (e) {
    error.value = e.message
  }
}

function onSaved(updated) {
  const item = items.value.find((i) => i.id === updated.id)
  if (item) Object.assign(item, updated)
  if (editing.value?.id === updated.id) editing.value = null
}

async function remove(item) {
  if (!editMode.value || !confirm(`Delete "${item.name}"?`)) return
  error.value = ''
  try {
    await api(`/items/${item.id}`, { method: 'DELETE' })
    items.value = items.value.filter((i) => i.id !== item.id)
  } catch (e) {
    error.value = e.message
  }
}

// Runs on the first visit and on every return to this page (see App.vue).
onActivated(async () => {
  try {
    await reloadRefData()
  } catch (e) {
    error.value = e.message
    return
  }
  await refresh()
})
</script>

<template>
  <section class="card">
    <div class="filters">
      <input v-model="filters.q" type="search" placeholder="Search name, attributes, tags, folders…" />
      <LocationPicker v-model="filters.location_id" class="loc-filter" none-label="All locations" />
      <select v-model="filters.category_id">
        <option value="">All categories</option>
        <option v-for="c in categories" :key="c.id" :value="c.id">{{ c.name }}</option>
      </select>
      <select v-model="filters.tag_id" aria-label="Tag">
        <option value="">All tags</option>
        <option v-for="t in tags" :key="t.id" :value="t.id">{{ t.name }}</option>
      </select>
      <select v-model="filters.checked_out" aria-label="Checked out">
        <option value="">In or out</option>
        <option value="true">Checked out</option>
        <option value="false">Not checked out</option>
      </select>
      <select v-model="filters.sort" aria-label="Sort">
        <option value="name">Name A–Z</option>
        <option value="newest">Newest added</option>
        <option value="oldest">Oldest added</option>
        <option value="updated">Recently changed</option>
        <option value="qty_low">Quantity, low first</option>
        <option value="qty_high">Quantity, high first</option>
      </select>
      <RouterLink to="/intake" class="add-link">+ Add item</RouterLink>
    </div>
    <p v-if="error" class="error">{{ error }}</p>
    <table v-if="items.length">
      <thead>
        <tr><th /><th>Name</th><th>Qty</th><th>Category</th><th>Location</th><th>Attributes</th><th v-if="editMode" /></tr>
      </thead>
      <tbody>
        <tr v-for="item in items" :key="item.id">
          <td class="pic">
            <button
              class="pic-btn"
              :title="item.images.length ? 'Pictures' : 'No pictures'"
              :disabled="!item.images.length && !editMode"
              @click="photosFor = item"
            >
              <img v-if="item.images.length" :src="item.images[0].thumb_url" alt="" loading="lazy" />
              <span v-else class="muted">{{ editMode ? '+' : '' }}</span>
              <span v-if="item.images.length > 1" class="pic-count">{{ item.images.length }}</span>
            </button>
          </td>
          <td>
            <RouterLink :to="`/items/${item.id}`" class="item-link">{{ item.name }}</RouterLink>
            <div v-if="item.tags.length"><TagChips :tags="item.tags" /></div>
            <div v-if="item.description" class="muted small">{{ item.description }}</div>
            <CheckoutStatus :item="item" @updated="onSaved" />
          </td>
          <td class="qty">
            <button v-if="editMode" class="small" aria-label="One less" @click="adjust(item, -1)">−</button>
            {{ item.quantity }}
            <button v-if="editMode" class="small" aria-label="One more" @click="adjust(item, 1)">+</button>
          </td>
          <td>
            <EditableField v-if="editMode" :item="item" field="category" />
            <template v-else>{{ item.category?.name ?? '—' }}</template>
          </td>
          <td>
            <EditableField v-if="editMode" :item="item" field="location" />
            <RouterLink v-else-if="item.location" :to="`/browse/${item.location.id}`" class="loc-link">
              {{ locationPaths.get(item.location.id) ?? item.location.name }}
            </RouterLink>
            <template v-else>—</template>
          </td>
          <td class="small">
            <template v-for="a in attrList(item)" :key="a.key">
              <EditableField v-if="editMode" :item="item" field="attribute" :attr="a" />
              <span v-else class="tag">{{ a.key }}: {{ a.value }} {{ a.unit }}</span>
            </template>
          </td>
          <td v-if="editMode" class="row-actions">
            <button class="link" @click="editing = item">Edit</button>
            <button class="link danger" @click="remove(item)">Delete</button>
          </td>
        </tr>
      </tbody>
    </table>
    <p v-else-if="!loading" class="muted">No items.</p>
    <button v-if="more" type="button" class="load-more" :disabled="loading" @click="loadMore">
      {{ loading ? 'Loading…' : 'Load more' }}
    </button>
  </section>

  <ItemPhotos v-if="photosFor" :item="photosFor" :editable="editMode" @close="photosFor = null" />
  <ItemEditor v-if="editing" :item="editing" @saved="onSaved" @close="editing = null" />
</template>

<style scoped>
.add-link { align-self: center; white-space: nowrap; color: var(--accent); text-decoration: none; }
.row-actions { white-space: nowrap; }
.loc-filter { flex: 1 1 200px; }
.loc-link { color: inherit; text-decoration: none; border-bottom: 1px dotted var(--muted); }
.row-actions .link + .link { margin-left: 0.75rem; }
</style>
