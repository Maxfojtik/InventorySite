<script setup>
import { onMounted, reactive, ref, watch } from 'vue'
import { api } from '../api.js'
import { useRefData } from '../refdata.js'

const { categories, locationPaths, sortedLocations, reloadRefData } = useRefData()

const items = ref([])
const error = ref('')
const filters = reactive({ q: '', location_id: '', category_id: '' })

const blank = () => ({ name: '', description: '', quantity: 1, category_id: '', location_id: '', attrs: '' })
const form = reactive(blank())

// "diameter: 1.25" per line → { diameter: 1.25 }
function parseAttrs(text) {
  const out = {}
  for (const line of text.split('\n')) {
    const i = line.indexOf(':')
    if (i < 1) continue
    const key = line.slice(0, i).trim()
    const raw = line.slice(i + 1).trim()
    out[key] = raw !== '' && !Number.isNaN(Number(raw)) ? Number(raw) : raw
  }
  return out
}

async function load() {
  error.value = ''
  try {
    items.value = await api('/items', { params: filters })
  } catch (e) {
    error.value = e.message
  }
}

let t
watch(filters, () => {
  clearTimeout(t)
  t = setTimeout(load, 200)
})

async function create() {
  error.value = ''
  try {
    await api('/items', {
      method: 'POST',
      body: {
        name: form.name,
        description: form.description || null,
        quantity: Number(form.quantity),
        category_id: form.category_id || null,
        location_id: form.location_id || null,
        attributes: parseAttrs(form.attrs),
      },
    })
    Object.assign(form, blank())
    await load()
  } catch (e) {
    error.value = e.message
  }
}

async function adjust(item, delta) {
  const quantity = Math.max(0, item.quantity + delta)
  const updated = await api(`/items/${item.id}`, { method: 'PATCH', body: { quantity } })
  Object.assign(item, updated)
}

async function remove(item) {
  if (!confirm(`Delete "${item.name}"?`)) return
  await api(`/items/${item.id}`, { method: 'DELETE' })
  items.value = items.value.filter((i) => i.id !== item.id)
}

onMounted(async () => {
  await reloadRefData()
  await load()
})
</script>

<template>
  <section class="card">
    <h2>Add item</h2>
    <form class="grid" @submit.prevent="create">
      <label class="span2">Name <input v-model="form.name" required maxlength="255" /></label>
      <label>Qty <input v-model="form.quantity" type="number" min="0" required /></label>
      <label>
        Category
        <select v-model="form.category_id">
          <option value="">—</option>
          <option v-for="c in categories" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
      </label>
      <label class="span2">
        Location
        <select v-model="form.location_id">
          <option value="">—</option>
          <option v-for="l in sortedLocations" :key="l.id" :value="l.id">{{ locationPaths.get(l.id) }}</option>
        </select>
      </label>
      <label class="span2">Description <input v-model="form.description" /></label>
      <label class="span4">
        Attributes <span class="muted">(one per line, <code>key: value</code>)</span>
        <textarea v-model="form.attrs" rows="2" placeholder="diameter: 1.25&#10;arbor: 7/16 hex" />
      </label>
      <div class="span4"><button type="submit">Add</button></div>
    </form>
  </section>

  <section class="card">
    <div class="filters">
      <input v-model="filters.q" type="search" placeholder="Search name or description…" />
      <select v-model="filters.location_id">
        <option value="">All locations</option>
        <option v-for="l in sortedLocations" :key="l.id" :value="l.id">{{ locationPaths.get(l.id) }}</option>
      </select>
      <select v-model="filters.category_id">
        <option value="">All categories</option>
        <option v-for="c in categories" :key="c.id" :value="c.id">{{ c.name }}</option>
      </select>
    </div>
    <p v-if="error" class="error">{{ error }}</p>
    <table v-if="items.length">
      <thead>
        <tr><th>Name</th><th>Qty</th><th>Category</th><th>Location</th><th>Attributes</th><th /></tr>
      </thead>
      <tbody>
        <tr v-for="item in items" :key="item.id">
          <td>
            {{ item.name }}
            <div v-if="item.description" class="muted small">{{ item.description }}</div>
          </td>
          <td class="qty">
            <button class="small" @click="adjust(item, -1)">−</button>
            {{ item.quantity }}
            <button class="small" @click="adjust(item, 1)">+</button>
          </td>
          <td>{{ item.category?.name ?? '—' }}</td>
          <td>{{ item.location ? locationPaths.get(item.location.id) ?? item.location.name : '—' }}</td>
          <td class="small">
            <span v-for="(v, k) in item.attributes" :key="k" class="tag">{{ k }}: {{ v }}</span>
          </td>
          <td><button class="link danger" @click="remove(item)">Delete</button></td>
        </tr>
      </tbody>
    </table>
    <p v-else class="muted">No items.</p>
  </section>
</template>
