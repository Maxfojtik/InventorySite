<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import QrCode from '../components/QrCode.vue'
import { useRefData } from '../refdata.js'

// Printable QR labels for folders. Scanning one opens that folder on the
// Browse page. The code holds the folder's id, so renaming or moving the
// folder doesn't break its label.
// /labels = all folders, /labels?folder=3 = that folder and its sub-folders.
const route = useRoute()
const { sortedLocations, locationChains, subtreeIds, reloadRefData } = useRefData()

const SIZES = { small: 'Small (20 mm code)', medium: 'Medium (30 mm code)', large: 'Large (45 mm code)' }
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
    <div class="bar">
      <select v-model="size" aria-label="Label size">
        <option v-for="(text, key) in SIZES" :key="key" :value="key">{{ text }}</option>
      </select>
      <button type="button" class="link" @click="setAll(true)">Select all</button>
      <button type="button" class="link" @click="setAll(false)">Select none</button>
      <button type="button" :disabled="!labels.length" @click="print">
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

  <div class="sheet-of-labels" :class="size">
    <div v-for="l in labels" :key="l.id" class="label">
      <QrCode :text="`${origin}/browse/${l.id}`" />
      <div class="text">
        <strong>{{ l.name }}</strong>
        <span>{{ parents(l) }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.bar { display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem; }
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
