<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { api } from '../api.js'
import { addSchemaRows, toObject } from '../attrs.js'
import AttributeRows from '../components/AttributeRows.vue'
import CameraCapture from '../components/CameraCapture.vue'
import { cameraSupported, uploadImages } from '../images.js'
import { useRefData } from '../refdata.js'

// Photo-first item entry: take pictures, Claude drafts the fields, you fix
// anything it got wrong and save. Saved items become the style examples for
// later drafts, so edits here teach it the house style.

const { categories, locationPaths, sortedLocations, reloadRefData } = useRefData()

const status = ref({ enabled: true, max_photos: 6 })
// { file, url, extra }. Item photos are saved with the item (the first is the
// thumbnail); extra photos only go to Claude, e.g. the whole pile for counting.
const photos = ref([])
const itemPhotos = computed(() => photos.value.filter((p) => !p.extra))
const extraPhotos = computed(() => photos.value.filter((p) => p.extra))
const target = ref(false) // which group the camera / file picker adds to: true = extra
const hint = ref('')
const cameraOpen = ref(false)
const captureInput = ref(null)
const fileInput = ref(null)
const extraInput = ref(null)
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
const category = computed(() => categories.value.find((c) => c.id === form.category_id))
const fillSchemaRows = () => addSchemaRows(form.attrs, category.value)
watch(() => form.category_id, fillSchemaRows)

// --- photos ---
function addPhoto(file, extra = target.value) {
  photos.value.push({ file, url: URL.createObjectURL(file), extra })
  saved.value = null
}

function onFiles(ev, extra = target.value) {
  for (const f of ev.target.files) addPhoto(f, extra)
  ev.target.value = ''
}

function removePhoto(p) {
  URL.revokeObjectURL(p.url)
  photos.value.splice(photos.value.indexOf(p), 1)
}

function clearPhotos() {
  photos.value.forEach((p) => URL.revokeObjectURL(p.url))
  photos.value = []
}
onBeforeUnmount(clearPhotos)

function takePhoto(extra = false) {
  target.value = extra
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
    for (const p of photos.value) fd.append(p.extra ? 'extra_photos' : 'photos', await shrink(p.file))
    if (hint.value.trim()) fd.append('hint', hint.value.trim())
    const s = await api('/intake/suggest', { method: 'POST', body: fd })
    if (seq !== requestSeq) return
    form.name = s.name
    form.quantity = s.quantity
    form.description = s.description
    form.attrs = s.attributes.map((a) => ({ ...a }))
    form.category_id = s.category_id ?? ''
    fillSchemaRows()
    uncertain.value = s.uncertain
    drafted.value = true
  } catch (e) {
    if (seq === requestSeq) error.value = e.message
  } finally {
    if (seq === requestSeq) thinking.value = false
  }
}

// --- save ---

function reset() {
  requestSeq++
  thinking.value = false
  Object.assign(form, blank())
  uncertain.value = ''
  hint.value = ''
  drafted.value = false
  clearPhotos()
  if (fileInput.value) fileInput.value.value = ''
  if (extraInput.value) extraInput.value.value = ''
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
        attributes: toObject(form.attrs),
      },
    })
    const { errors } = await uploadImages(item.id, itemPhotos.value.map((p) => p.file))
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

    <h3 class="group-title">Item photos <span class="muted small">(saved with the item; the first is the thumbnail)</span></h3>
    <div class="photo-actions">
      <button type="button" @click="takePhoto(false)">Take photo</button>
      <label class="upload">
        <span class="muted small">or choose files</span>
        <input ref="fileInput" type="file" accept="image/*" multiple @change="onFiles($event, false)" />
      </label>
    </div>
    <div v-if="itemPhotos.length" class="shots">
      <div v-for="p in itemPhotos" :key="p.url" class="shot">
        <img :src="p.url" alt="" />
        <button type="button" class="link small" @click="p.extra = true">To extra</button>
        <button type="button" class="link danger small" @click="removePhoto(p)">Remove</button>
      </div>
    </div>

    <h3 class="group-title">Extra photos for Claude <span class="muted small">(not saved; e.g. the whole pile so it can count them, or the label)</span></h3>
    <div class="photo-actions">
      <button type="button" class="secondary" @click="takePhoto(true)">Take extra photo</button>
      <label class="upload">
        <span class="muted small">or choose files</span>
        <input ref="extraInput" type="file" accept="image/*" multiple @change="onFiles($event, true)" />
      </label>
    </div>
    <div v-if="extraPhotos.length" class="shots">
      <div v-for="p in extraPhotos" :key="p.url" class="shot extra">
        <img :src="p.url" alt="" />
        <button type="button" class="link small" @click="p.extra = false">To item</button>
        <button type="button" class="link danger small" @click="removePhoto(p)">Remove</button>
      </div>
    </div>
    <input ref="captureInput" type="file" accept="image/*" capture="environment" hidden @change="onFiles" />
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

      <AttributeRows class="span4" :rows="form.attrs" :schema="category?.attribute_schema" :disabled="thinking" />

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
.group-title { font-size: 0.95rem; margin: 0.75rem 0 0.4rem; font-weight: 600; }
.group-title:first-of-type { margin-top: 0; }
button.secondary { background: transparent; color: var(--accent); }
.shot.extra img { border-style: dashed; opacity: 0.85; }
.shot img { width: 88px; height: 88px; object-fit: cover; border-radius: 6px; border: 1px solid var(--border); }
.ask { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-top: 0.75rem; }
.ask input { flex: 1 1 16rem; }
.span3 { grid-column: span 3; }
textarea.prose { font-family: inherit; }
.actions { display: flex; align-items: center; gap: 1rem; }
.note { margin: 0; padding: 0.5rem 0.75rem; border: 1px solid var(--border); border-radius: 6px; font-size: 0.9rem; }
.ok { color: var(--accent); margin: 0 0 0.75rem; }
@media (max-width: 700px) {
  .span3 { grid-column: span 2; }
}
</style>
