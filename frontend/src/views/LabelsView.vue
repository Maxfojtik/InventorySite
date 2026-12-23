<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { DEFAULTS, OPTIONS, heights, labelParts, labelShape, svgPath } from '../label3d.js'
import QrCode from '../components/QrCode.vue'
import { useRefData } from '../refdata.js'
import { toStep } from '../step.js'

// QR labels for folders, to print on paper or on a 3D printer (STEP files). Scanning one opens that folder on the
// Browse page. The code holds the folder's id, so renaming or moving the
// folder doesn't break its label.
// /labels = all folders, /labels?folder=3 = that folder and its sub-folders.
const route = useRoute()
const { sortedLocations, locationChains, subtreeIds, reloadRefData } = useRefData()

const SIZES = { small: 'Small (20 mm code)', medium: 'Medium (30 mm code)', large: 'Large (45 mm code)' }
const MODE_KEY = 'label-mode'
const mode = ref(localStorage.getItem(MODE_KEY) === '3d' ? '3d' : 'paper')
watch(mode, (v) => localStorage.setItem(MODE_KEY, v))
const SIZE_KEY = 'label-size'
const size = ref(localStorage.getItem(SIZE_KEY) in SIZES ? localStorage.getItem(SIZE_KEY) : 'medium')
watch(size, (v) => localStorage.setItem(SIZE_KEY, v))

const chosen = ref(new Set())
const error = ref('')
const origin = window.location.origin
const print = () => window.print()

const folderId = computed(() => Number(route.query.folder) || null)
const folders = computed(() => {
  if (!folderId.value) return sortedLocations.value
  const ids = subtreeIds(folderId.value)
  return sortedLocations.value.filter((l) => ids.has(l.id))
})
const labels = computed(() => folders.value.filter((l) => chosen.value.has(l.id)))

// --- 3D printing ---
const OPTION_LABELS = {
  surface: 'Code',
  layout: 'Layout',
  text: 'Text',
  size: 'Label size',
  textSize: 'Text size',
  thickness: 'Plate thickness',
  hole: 'Hanging hole',
}
const OPTIONS_KEY = 'label-3d'

// Remembered choices, ignoring any that no longer exist.
function savedOptions() {
  let saved = {}
  try {
    saved = JSON.parse(localStorage.getItem(OPTIONS_KEY)) ?? {}
  } catch {
    // not readable; start from the defaults
  }
  return Object.fromEntries(
    Object.entries(DEFAULTS).map(([k, v]) => [k, Object.hasOwn(OPTIONS[k], saved[k]) ? saved[k] : v]),
  )
}
const options = reactive(savedOptions())
watch(options, (v) => localStorage.setItem(OPTIONS_KEY, JSON.stringify(v)))
const zs = computed(() => heights(options))

const chainOf = (l) => locationChains.value.get(l.id).map((p) => p.name)
const linkTo = (l) => `${origin}/browse/${l.id}`
const shapes = computed(() =>
  mode.value === '3d'
    ? labels.value.map((l) => ({ folder: l, shape: labelShape(linkTo(l), chainOf(l), options) }))
    : [],
)
const making = ref(false)

function download(data, type, name) {
  const url = URL.createObjectURL(new Blob([data], { type }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 60000)
}

// Several labels go in one zip.
async function downloadStep() {
  error.value = ''
  making.value = true
  try {
    const files = {}
    for (const { folder, shape } of shapes.value) {
      await new Promise((r) => setTimeout(r)) // let the page redraw
      const base = folder.name.replace(/[\\/:*?"<>|\x00-\x1f]/g, '-').replace(/^\.+|[. ]+$/g, '') || 'label'
      const taken = Object.keys(files).some((f) => f.toLowerCase() === `${base}.step`.toLowerCase())
      files[taken ? `${base} (${folder.id}).step` : `${base}.step`] = toStep(folder.name, labelParts(shape, options))
    }
    const names = Object.keys(files)
    if (names.length === 1) {
      download(files[names[0]], 'model/step', names[0])
      return
    }
    // zipSync: the async version needs blob workers, which the site's CSP blocks.
    const { strToU8, zipSync } = await import('fflate')
    download(zipSync(Object.fromEntries(names.map((n) => [n, strToU8(files[n])]))), 'application/zip', 'qr-labels.zip')
  } catch (e) {
    error.value = `Couldn't make the files: ${e.message}`
  } finally {
    making.value = false
  }
}

const parents = (l) => locationChains.value.get(l.id).slice(0, -1).map((p) => p.name).join(' / ')
const setAll = (on) => (chosen.value = new Set(on ? folders.value.map((l) => l.id) : []))

function toggle(id) {
  const next = new Set(chosen.value)
  if (!next.delete(id)) next.add(id)
  chosen.value = next
}

onMounted(async () => {
  try {
    await reloadRefData()
  } catch (e) {
    error.value = e.message
  }
  if (folderId.value) chosen.value = new Set([folderId.value])
})
</script>

<template>
  <section class="card controls">
    <h2>QR labels</h2>
    <p class="muted small">
      Stick a label on a bin or shelf. Scan it with your phone's camera to see what's inside. Labels open {{ origin }}.
    </p>
    <p v-if="error" class="error">{{ error }}</p>
    <div class="seg mode">
      <button type="button" :class="{ on: mode === 'paper' }" @click="mode = 'paper'">Paper</button>
      <button type="button" :class="{ on: mode === '3d' }" @click="mode = '3d'">3D print</button>
    </div>
    <p v-if="mode === '3d'" class="muted small">
      Each file has two parts, Plate and Code. In your slicer, give Plate a light filament and Code a dark one, or
      it won't scan.
      <template v-if="options.surface === 'flat'">The code is level with the surface and {{ (zs.total - zs.codeFrom).toFixed(1) }} mm deep.</template>
      <template v-else>The code stands on the plate, starting at {{ zs.codeFrom.toFixed(1) }} mm.</template>
    </p>
    <div v-if="mode === '3d'" class="options">
      <label v-for="(label, key) in OPTION_LABELS" :key="key">
        {{ label }}
        <select v-model="options[key]" :disabled="key === 'textSize' && options.text === 'none'">
          <option v-for="(text, value) in OPTIONS[key]" :key="value" :value="value">{{ text }}</option>
        </select>
      </label>
    </div>
    <div class="bar">
      <select v-if="mode === 'paper'" v-model="size" aria-label="Label size">
        <option v-for="(text, key) in SIZES" :key="key" :value="key">{{ text }}</option>
      </select>
      <button type="button" class="link" @click="setAll(true)">Select all</button>
      <button type="button" class="link" @click="setAll(false)">Select none</button>
      <button v-if="mode === '3d'" type="button" :disabled="!labels.length || making" @click="downloadStep">
        {{ making ? 'Making files…' : `Download ${labels.length} STEP file${labels.length === 1 ? '' : 's'}` }}
      </button>
      <button v-else type="button" :disabled="!labels.length" @click="print">
        Print {{ labels.length }} label{{ labels.length === 1 ? '' : 's' }}
      </button>
    </div>
    <ul class="pick">
      <li v-for="l in folders" :key="l.id">
        <label>
          <input type="checkbox" :checked="chosen.has(l.id)" @change="toggle(l.id)" />
          <span>{{ l.name }} <span class="muted small">{{ parents(l) }}</span></span>
        </label>
      </li>
    </ul>
    <p v-if="!folders.length" class="muted">No folders yet. Add some on the <RouterLink to="/browse">Browse</RouterLink> page.</p>
  </section>

  <div v-if="mode === '3d'" class="plates">
    <figure v-for="{ folder, shape } in shapes" :key="folder.id">
      <svg :viewBox="`0 0 ${shape.width} ${shape.height}`" role="img" :aria-label="`3D label for ${folder.name}`">
        <path :d="svgPath(shape.plate, shape.height)" fill="#fff" fill-rule="evenodd" />
        <path :d="svgPath(shape.code, shape.height)" fill="#000" fill-rule="evenodd" />
      </svg>
      <figcaption class="muted small">
        {{ shape.width.toFixed(0) }} × {{ shape.height.toFixed(0) }} × {{ zs.total.toFixed(1) }} mm
      </figcaption>
    </figure>
  </div>
  <div v-else class="sheet-of-labels" :class="size">
    <div v-for="l in labels" :key="l.id" class="label">
      <QrCode :text="linkTo(l)" />
      <div class="text">
        <strong>{{ l.name }}</strong>
        <span>{{ parents(l) }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.bar { display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem; }
.mode { margin: 0.5rem 0; }
.options { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 0.6rem; margin-bottom: 0.75rem; }
.plates { display: flex; flex-wrap: wrap; gap: 1rem; }
.plates figure { margin: 0; width: 160px; }
.plates svg { display: block; width: 100%; filter: drop-shadow(0 1px 3px rgba(0, 0, 0, 0.35)); }
.plates figcaption { text-align: center; margin-top: 0.3rem; }
.pick { list-style: none; margin: 0.75rem 0 0; padding: 0; max-height: 40vh; overflow-y: auto; }
.pick label { display: flex; align-items: baseline; gap: 0.6rem; padding: 0.35rem 0; }
.pick input { padding: 0; flex: none; }
.sheet-of-labels { display: flex; flex-wrap: wrap; gap: 3mm; --qr: 30mm; --text: 11pt; }
.sheet-of-labels.small { --qr: 20mm; --text: 9pt; }
.sheet-of-labels.large { --qr: 45mm; --text: 15pt; }
.label {
  display: flex; align-items: center; width: calc(var(--qr) * 2.4); max-width: 100%;
  background: #fff; color: #000; border: 1px dashed #999; border-radius: 1mm; break-inside: avoid;
}
.label svg { flex: none; width: var(--qr); height: var(--qr); }
.text { display: grid; gap: 0.5mm; min-width: 0; padding: 1mm 2mm 1mm 0; font-size: var(--text); line-height: 1.15; overflow-wrap: anywhere; }
.text span { font-size: 0.7em; }
@media print {
  .controls { display: none; }
}
</style>
