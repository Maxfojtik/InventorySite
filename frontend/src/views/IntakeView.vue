<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { api } from '../api.js'
import { addSchemaRows, toObject } from '../attrs.js'
import AttributeRows from '../components/AttributeRows.vue'
import CameraCapture from '../components/CameraCapture.vue'
import LocationPicker from '../components/LocationPicker.vue'
import TagPicker from '../components/TagPicker.vue'
import { useRoute } from 'vue-router'
import { cameraSupported, uploadImages } from '../images.js'
import { useRefData } from '../refdata.js'

// Photo-first item entry: take pictures, Claude drafts the fields, you fix
// anything it got wrong and save. Saved items become the style examples for
// later drafts, so edits here teach it the house style.

const { categories, locationPaths, reloadRefData } = useRefData()
const route = useRoute()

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

const LOCATION_KEY = 'intake-location'
const blank = () => ({
  name: '',
  quantity: 1,
  category_id: '',
  location_id: localStorage.getItem(LOCATION_KEY) ? Number(localStorage.getItem(LOCATION_KEY)) : '',
  description: '',
  tag_ids: [],
  attrs: [], // { key, value }
})
const form = reactive(blank())
const uncertain = ref('')
let suggestedTags = [] // tags Claude picked, replaced on the next draft
const drafted = ref(false)

const thinking = ref(false)
const saving = ref(false)
const error = ref('')
const saved = ref(null) // { item, text } for the confirmation line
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
    cameraOpen.value = true
  } else captureInput.value?.click()
}

// Claude only runs when "Fill in with Claude" is pressed.
function onCameraClose() {
  cameraOpen.value = false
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
    form.tag_ids = [...new Set([...form.tag_ids.filter((id) => !suggestedTags.includes(id)), ...s.tag_ids])]
    suggestedTags = s.tag_ids
    fillSchemaRows()
    uncertain.value = s.uncertain
    drafted.value = true
  } catch (e) {
    if (seq === requestSeq) error.value = e.message
  } finally {
    if (seq === requestSeq) thinking.value = false
  }
}

// --- items that look like this one ---
const similar = ref([])
const addPhotos = ref(false)
let similarSeq = 0
let similarTimer

async function findSimilar() {
  const seq = ++similarSeq
  const name = form.name.trim()
  if (name.length < 3) {
    similar.value = []
    return
  }
  try {
    const found = await api('/items/similar', {
      method: 'POST',
      body: {
        name,
        category_id: form.category_id || null,
        attributes: toObject(form.attrs, category.value?.attribute_schema),
      },
    })
    if (seq === similarSeq) similar.value = found
  } catch {
    if (seq === similarSeq) similar.value = [] // only a hint; saving still works
  }
}
watch([() => form.name, () => form.category_id, () => form.attrs], () => {
  clearTimeout(similarTimer)
  similarTimer = setTimeout(findSimilar, 400)
}, { deep: true })
onBeforeUnmount(() => clearTimeout(similarTimer))

const addable = computed(() => Number.isInteger(Number(form.quantity)) && Number(form.quantity) >= 1)

// Raise the quantity of an existing item instead of saving a new one.
async function addTo(item) {
  error.value = ''
  saving.value = true
  try {
    const delta = Number(form.quantity)
    const updated = await api(`/items/${item.id}/adjust`, { method: 'POST', body: { delta } })
    const files = addPhotos.value ? itemPhotos.value.map((p) => p.file) : []
    const { errors } = await uploadImages(item.id, files)
    finish(updated, `Added ${delta}, now ${updated.quantity}:`, errors)
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

// --- save ---
function finish(item, text, photoErrors) {
  reset()
  saved.value = { item, text }
  window.scrollTo({ top: 0, behavior: 'smooth' })
  if (photoErrors.length) error.value = `Saved, but some pictures failed: ${photoErrors.join('; ')}`
}

function reset() {
  requestSeq++
  thinking.value = false
  Object.assign(form, blank())
  uncertain.value = ''
  suggestedTags = []
  similarSeq++
  similar.value = []
  addPhotos.value = false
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
        tag_ids: form.tag_ids,
        attributes: toObject(form.attrs, category.value?.attribute_schema),
      },
    })
    const { errors } = await uploadImages(item.id, itemPhotos.value.map((p) => p.file))
    finish(item, 'Saved', errors)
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
  // "+ Item here" on the Browse page opens /intake?location=<id>
  const fromBrowse = Number(route.query.location)
  if (fromBrowse) form.location_id = fromBrowse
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
    <p v-if="saved" class="ok">
      {{ saved.text }} <RouterLink :to="`/items/${saved.item.id}`">{{ saved.item.name }}</RouterLink>. Ready for the next one.
    </p>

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
      <div v-if="similar.length && !thinking" class="span4 note">
        <strong>You may already have this:</strong>
        <ul class="similar">
          <li v-for="s in similar" :key="s.id">
            <img v-if="s.images.length" :src="s.images[0].thumb_url" alt="" />
            <span class="similar-name">
              <RouterLink :to="`/items/${s.id}`" target="_blank">{{ s.name }}</RouterLink>
              <span class="muted small"> ×{{ s.quantity }}{{ s.location ? ` · ${locationPaths.get(s.location.id)}` : '' }}</span>
            </span>
            <button type="button" :disabled="saving || !addable" @click="addTo(s)">Add {{ addable ? form.quantity : '' }} to this</button>
          </li>
        </ul>
        <label v-if="itemPhotos.length" class="check"><input v-model="addPhotos" type="checkbox" /> Add my item photos to it too</label>
      </div>
      <label class="span3">Name <input v-model="form.name" required maxlength="255" :disabled="thinking" /></label>
      <label>Qty <input v-model="form.quantity" type="number" min="0" required :disabled="thinking" /></label>
      <label class="span2">
        Category
        <select v-model="form.category_id" :disabled="thinking">
          <option value="">—</option>
          <option v-for="c in categories" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
      </label>
      <div class="span2 field">
        <span class="field-label">Location</span>
        <LocationPicker v-model="form.location_id" creatable />
      </div>
      <div class="span4 field">
        <span class="field-label">Tags</span>
        <TagPicker v-model="form.tag_ids" />
      </div>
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
.similar { list-style: none; margin: 0.4rem 0 0; padding: 0; }
.similar li { display: flex; align-items: center; gap: 0.6rem; padding: 0.35rem 0; }
.similar img { flex: none; width: 40px; height: 40px; object-fit: cover; border-radius: 6px; }
.similar-name { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.similar a { color: inherit; }
.similar button { flex: none; }
.check { display: flex; align-items: center; gap: 0.4rem; }
.check input { padding: 0; }
.ok a { color: inherit; }
.ok { color: var(--accent); margin: 0 0 0.75rem; }
@media (max-width: 700px) {
  .span3 { grid-column: span 2; }
}
</style>
