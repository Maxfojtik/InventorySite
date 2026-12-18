<script setup>
import { onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { api } from '../api.js'
import CameraCapture from '../components/CameraCapture.vue'
import ItemPhotos from '../components/ItemPhotos.vue'
import { cameraSupported, uploadImages } from '../images.js'
import { useRefData } from '../refdata.js'

const { categories, locationPaths, sortedLocations, reloadRefData } = useRefData()

const items = ref([])
const error = ref('')
const filters = reactive({ q: '', location_id: '', category_id: '' })

const blank = () => ({ name: '', description: '', quantity: 1, category_id: '', location_id: '', attrs: '' })
const form = reactive(blank())
const newFiles = ref([]) // chosen with the file picker
const fileInput = ref(null)
const shots = ref([]) // { file, url } taken with the camera, uploaded on Add
const cameraOpen = ref(false)
const captureInput = ref(null)
const saving = ref(false)
const photosFor = ref(null) // item whose picture dialog is open

function takePhoto() {
  if (cameraSupported()) cameraOpen.value = true
  else captureInput.value?.click() // phone's own camera app
}

function addShot(file) {
  shots.value.push({ file, url: URL.createObjectURL(file) })
}

function onCaptureInput(ev) {
  for (const f of ev.target.files) addShot(f)
  ev.target.value = ''
}

function removeShot(i) {
  URL.revokeObjectURL(shots.value[i].url)
  shots.value.splice(i, 1)
}

function clearShots() {
  shots.value.forEach((s) => URL.revokeObjectURL(s.url))
  shots.value = []
}
onBeforeUnmount(clearShots)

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
  saving.value = true
  try {
    const item = await api('/items', {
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
    const { errors } = await uploadImages(item.id, [...newFiles.value, ...shots.value.map((s) => s.file)])
    Object.assign(form, blank())
    newFiles.value = []
    clearShots()
    if (fileInput.value) fileInput.value.value = ''
    await load()
    if (errors.length) error.value = `Item added, but some pictures failed: ${errors.join('; ')}`
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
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
      <div class="span4 pics-field">
        <span class="pics-label">Pictures <span class="muted">(optional)</span></span>
        <div class="pics-row">
          <button type="button" @click="takePhoto">Take photo</button>
          <input ref="fileInput" type="file" accept="image/*" multiple aria-label="Choose picture files" @change="newFiles = [...$event.target.files]" />
          <input ref="captureInput" type="file" accept="image/*" capture="environment" hidden @change="onCaptureInput" />
        </div>
        <div v-if="shots.length" class="shots">
          <div v-for="(s, i) in shots" :key="s.url" class="shot">
            <img :src="s.url" alt="" />
            <button type="button" class="link danger small" @click="removeShot(i)">Remove</button>
          </div>
        </div>
      </div>
      <div class="span4"><button type="submit" :disabled="saving">{{ saving ? 'Saving…' : 'Add' }}</button></div>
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
        <tr><th /><th>Name</th><th>Qty</th><th>Category</th><th>Location</th><th>Attributes</th><th /></tr>
      </thead>
      <tbody>
        <tr v-for="item in items" :key="item.id">
          <td class="pic">
            <button class="pic-btn" :title="item.images.length ? 'Pictures' : 'Add a picture'" @click="photosFor = item">
              <img v-if="item.images.length" :src="item.images[0].thumb_url" alt="" loading="lazy" />
              <span v-else class="muted">+</span>
              <span v-if="item.images.length > 1" class="pic-count">{{ item.images.length }}</span>
            </button>
          </td>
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

  <ItemPhotos v-if="photosFor" :item="photosFor" @close="photosFor = null" />
  <CameraCapture v-if="cameraOpen" @capture="addShot" @close="cameraOpen = false" />
</template>

<style scoped>
.pics-field { display: grid; gap: 0.25rem; font-size: 0.9rem; }
.pics-row { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; }
.pics-row input[type='file'] { flex: 1; min-width: 12rem; }
.shots { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-top: 0.25rem; }
.shot { display: grid; gap: 0.15rem; justify-items: center; }
.shot img { width: 72px; height: 72px; object-fit: cover; border-radius: 6px; border: 1px solid var(--border); }
</style>
