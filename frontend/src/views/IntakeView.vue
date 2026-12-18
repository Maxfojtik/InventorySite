<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { api } from '../api.js'
import CameraCapture from '../components/CameraCapture.vue'
import { cameraSupported, uploadImages } from '../images.js'
import { useRefData } from '../refdata.js'

// Photo-first item entry: take pictures, Claude drafts the fields, you fix
// anything it got wrong and save. Saved items become the style examples for
// later drafts, so edits here teach it the house style.

const { categories, locationPaths, sortedLocations, reloadRefData } = useRefData()

const status = ref({ enabled: true, max_photos: 6 })
const photos = ref([]) // { file, url }
const hint = ref('')
const cameraOpen = ref(false)
const captureInput = ref(null)
const fileInput = ref(null)
const shotsAtOpen = ref(0)

const LOCATION_KEY = 'intake-location'
const blank = () => ({
  name: '',
  quantity: 1,
  category_id: '',
  location_id: localStorage.getItem(LOCATION_KEY) ? Number(localStorage.getItem(LOCATION_KEY)) : '',
  description: '',
  attrs: [], // { key, value }
})
const form = reactive(blank())
const uncertain = ref('')
const drafted = ref(false)

const thinking = ref(false)
const saving = ref(false)
const error = ref('')
const saved = ref(null) // last saved item, for the confirmation line
let requestSeq = 0

const tooMany = computed(() => photos.value.length > status.value.max_photos)
const canAsk = computed(() => photos.value.length > 0 && !tooMany.value && status.value.enabled && !thinking.value)

watch(
  () => form.location_id,
  (v) => (v ? localStorage.setItem(LOCATION_KEY, String(v)) : localStorage.removeItem(LOCATION_KEY)),
)

// When a category is picked, add empty rows for its schema fields that are missing.
function addSchemaRows() {
  const cat = categories.value.find((c) => c.id === form.category_id)
  if (!cat) return
  const have = new Set(form.attrs.map((a) => a.key))
  for (const key of Object.keys(cat.attribute_schema || {})) {
    if (!have.has(key)) form.attrs.push({ key, value: '' })
  }
}
watch(() => form.category_id, addSchemaRows)

function schemaHint(key) {
  const cat = categories.value.find((c) => c.id === form.category_id)
  const f = cat?.attribute_schema?.[key]
  return f?.unit ? f.unit : ''
}

// --- photos ---
function addPhoto(file) {
  photos.value.push({ file, url: URL.createObjectURL(file) })
  saved.value = null
}

function onFiles(ev) {
  for (const f of ev.target.files) addPhoto(f)
  ev.target.value = ''
}

function removePhoto(i) {
  URL.revokeObjectURL(photos.value[i].url)
  photos.value.splice(i, 1)
}

function clearPhotos() {
  photos.value.forEach((p) => URL.revokeObjectURL(p.url))
  photos.value = []
}
onBeforeUnmount(clearPhotos)

function takePhoto() {
  if (cameraSupported()) {
    shotsAtOpen.value = photos.value.length
    cameraOpen.value = true
  } else captureInput.value?.click()
}

// Closing the camera after taking pictures starts the draft right away,
// unless one has already been filled in (then you might be adding views).
function onCameraClose() {
  cameraOpen.value = false
  if (photos.value.length > shotsAtOpen.value && !drafted.value && canAsk.value) suggest()
}

// Claude only needs ~1568 px; shrinking on the phone makes the upload fast.
async function shrink(file, maxPx = 1568) {
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' })
    const scale = Math.min(1, maxPx / Math.max(bmp.width, bmp.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(bmp.width * scale)
    canvas.height = Math.round(bmp.height * scale)
    canvas.getContext('2d').drawImage(bmp, 0, 0, canvas.width, canvas.height)
    bmp.close?.()
    const blob = await new Promise((r) => canvas.toBlob(r, 'image/jpeg', 0.85))
    return blob ? new File([blob], 'photo.jpg', { type: 'image/jpeg' }) : file
  } catch {
    return file // server decodes it either way
  }
}

// --- Claude draft ---
async function suggest() {
  error.value = ''
  thinking.value = true
  const seq = ++requestSeq
  try {
    const fd = new FormData()
    for (const p of photos.value) fd.append('photos', await shrink(p.file))
    if (hint.value.trim()) fd.append('hint', hint.value.trim())
    const s = await api('/intake/suggest', { method: 'POST', body: fd })
    if (seq !== requestSeq) return
    form.name = s.name
    form.quantity = s.quantity
    form.description = s.description
    form.attrs = s.attributes.map((a) => ({ ...a }))
    form.category_id = s.category_id ?? ''
    addSchemaRows()
    uncertain.value = s.uncertain
    drafted.value = true
  } catch (e) {
    if (seq === requestSeq) error.value = e.message
  } finally {
    if (seq === requestSeq) thinking.value = false
  }
}

// --- save ---
function attrsObject() {
  const out = {}
  for (const { key, value } of form.attrs) {
    const k = key.trim()
    const v = String(value).trim()
    if (!k || v === '') continue
    out[k] = !Number.isNaN(Number(v)) ? Number(v) : v
  }
  return out
}

function reset() {
  requestSeq++
  thinking.value = false
  Object.assign(form, blank())
  uncertain.value = ''
  hint.value = ''
  drafted.value = false
  clearPhotos()
  if (fileInput.value) fileInput.value.value = ''
}

async function save() {
  error.value = ''
  saving.value = true
  try {
    const item = await api('/items', {
      method: 'POST',
      body: {
        name: form.name.trim(),
        description: form.description.trim() || null,
        quantity: Number(form.quantity),
        category_id: form.category_id || null,
        location_id: form.location_id || null,
        attributes: attrsObject(),
      },
    })
    const { errors } = await uploadImages(item.id, photos.value.map((p) => p.file))
    reset()
    saved.value = item
    window.scrollTo({ top: 0, behavior: 'smooth' })
    if (errors.length) error.value = `Saved, but some pictures failed: ${errors.join('; ')}`
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  try {
    ;[status.value] = await Promise.all([api('/intake/status'), reloadRefData()])
  } catch (e) {
    error.value = e.message
  }
  // Drop a remembered location that no longer exists
  if (form.location_id && !locationPaths.value.has(form.location_id)) form.location_id = ''
})
</script>

<template>
  <section class="card">
    <h2>Intake</h2>
    <p v-if="!status.enabled" class="error">
      Claude isn't set up on the server yet, so fields won't fill in automatically. You can still type them and save.
    </p>
    <p v-if="saved" class="ok">Saved “{{ saved.name }}”. Ready for the next one.</p>

    <div class="photo-actions">
      <button type="button" @click="takePhoto">Take photo</button>
      <label class="upload">
        <span class="muted small">or choose files</span>
        <input ref="fileInput" type="file" accept="image/*" multiple @change="onFiles" />
      </label>
      <input ref="captureInput" type="file" accept="image/*" capture="environment" hidden @change="onFiles" />
    </div>

    <div v-if="photos.length" class="shots">
      <div v-for="(p, i) in photos" :key="p.url" class="shot">
        <img :src="p.url" alt="" />
        <button type="button" class="link danger small" @click="removePhoto(i)">Remove</button>
      </div>
    </div>
    <p v-if="tooMany" class="error">Claude takes at most {{ status.max_photos }} photos at a time.</p>

    <div class="ask">
      <input v-model="hint" maxlength="500" placeholder="Optional note for Claude, e.g. “came from the 3D printer bin”" />
      <button type="button" :disabled="!canAsk" @click="suggest">
        {{ thinking ? 'Claude is looking…' : drafted ? 'Ask again' : 'Fill in with Claude' }}
      </button>
    </div>
  </section>

  <section class="card">
    <form class="grid" @submit.prevent="save">
      <p v-if="uncertain" class="span4 note"><strong>Claude wasn't sure:</strong> {{ uncertain }}</p>
      <label class="span3">Name <input v-model="form.name" required maxlength="255" :disabled="thinking" /></label>
      <label>Qty <input v-model="form.quantity" type="number" min="0" required :disabled="thinking" /></label>
      <label class="span2">
        Category
        <select v-model="form.category_id" :disabled="thinking">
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
      <label class="span4">
        Description
        <textarea v-model="form.description" class="prose" rows="3" :disabled="thinking" />
      </label>

      <div class="span4 attrs">
        <span class="attrs-label">Attributes</span>
        <div v-for="(a, i) in form.attrs" :key="i" class="attr-row">
          <input v-model="a.key" placeholder="key" aria-label="Attribute name" :disabled="thinking" />
          <input v-model="a.value" :placeholder="schemaHint(a.key) || 'value'" aria-label="Attribute value" :disabled="thinking" />
          <button type="button" class="link danger small" @click="form.attrs.splice(i, 1)">Remove</button>
        </div>
        <button type="button" class="link small add-attr" @click="form.attrs.push({ key: '', value: '' })">+ Add attribute</button>
      </div>

      <p v-if="error" class="span4 error">{{ error }}</p>
      <div class="span4 actions">
        <button type="submit" :disabled="saving || thinking">{{ saving ? 'Saving…' : 'Save item' }}</button>
        <button type="button" class="link" :disabled="saving" @click="reset">Start over</button>
      </div>
    </form>
  </section>

  <CameraCapture v-if="cameraOpen" @capture="addPhoto" @close="onCameraClose" />
</template>

<style scoped>
.photo-actions { display: flex; flex-wrap: wrap; align-items: end; gap: 0.75rem; }
.photo-actions .upload { flex: 1; min-width: 12rem; }
.shots { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-top: 0.75rem; }
.shot { display: grid; gap: 0.15rem; justify-items: center; }
.shot img { width: 88px; height: 88px; object-fit: cover; border-radius: 6px; border: 1px solid var(--border); }
.ask { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-top: 0.75rem; }
.ask input { flex: 1 1 16rem; }
.span3 { grid-column: span 3; }
textarea.prose { font-family: inherit; }
.attrs { display: grid; gap: 0.4rem; font-size: 0.9rem; }
.attr-row { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.4fr) auto; gap: 0.5rem; align-items: center; }
.add-attr { justify-self: start; }
.actions { display: flex; align-items: center; gap: 1rem; }
.note { margin: 0; padding: 0.5rem 0.75rem; border: 1px solid var(--border); border-radius: 6px; font-size: 0.9rem; }
.ok { color: var(--accent); margin: 0 0 0.75rem; }
@media (max-width: 700px) {
  .span3 { grid-column: span 2; }
}
</style>
