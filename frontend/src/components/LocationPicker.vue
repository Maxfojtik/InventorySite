<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { api } from '../api.js'
import { useRefData } from '../refdata.js'

// Type-to-search folder picker. v-model is a location id or '' for none.
// Every typed word must appear somewhere in the path: "kal con" finds
// "Home / Office / Kallax / Connectors".
const model = defineModel({ type: [Number, String], default: '' })
const props = defineProps({
  placeholder: { type: String, default: 'Search folders…' },
  noneLabel: { type: String, default: '— none —' },
  allowNone: { type: Boolean, default: true },
  // Offer to make a new folder and pick it.
  creatable: { type: Boolean, default: false },
  // Show the list right away instead of after a click.
  autoOpen: { type: Boolean, default: false },
})
const emit = defineEmits(['close']) // the list closed, with or without a pick

const { locations, locationPaths, sortedLocations, reloadRefData } = useRefData()
const query = ref('')
const open = ref(false)
const active = ref(0)
const input = ref(null)

const selectedPath = computed(() => (model.value ? locationPaths.value.get(model.value) ?? '' : ''))

const matches = computed(() => {
  const words = query.value.toLowerCase().split(/\s+/).filter(Boolean)
  const list = sortedLocations.value.filter((l) => {
    const p = locationPaths.value.get(l.id).toLowerCase()
    return words.every((w) => p.includes(w))
  })
  return list.slice(0, 50)
})

const options = computed(() => [
  ...(props.allowNone && !query.value ? [{ id: '', path: props.noneLabel }] : []),
  ...matches.value.map((l) => ({ id: l.id, path: locationPaths.value.get(l.id) })),
  ...(props.creatable
    ? [{ id: 'new', path: query.value.trim() ? `+ New folder “${query.value.trim()}”…` : '+ New folder…' }]
    : []),
])

function start() {
  query.value = ''
  // On the current pick, so Enter straight away changes nothing.
  active.value = options.value.findIndex((o) => o.id === model.value)
  open.value = true
  nextTick(() => input.value?.focus())
}
onMounted(() => props.autoOpen && start())
watch(open, (on) => !on && emit('close'))

function pick(opt) {
  if (opt.id === 'new') {
    startNew()
    return
  }
  model.value = opt.id
  open.value = false
}

function onKey(e) {
  if (e.key === 'ArrowDown') {
    active.value = Math.min(active.value + 1, options.value.length - 1)
    e.preventDefault()
  } else if (e.key === 'ArrowUp') {
    active.value = Math.max(active.value - 1, 0)
    e.preventDefault()
  } else if (e.key === 'Enter') {
    if (options.value[active.value]) pick(options.value[active.value])
    e.preventDefault()
  } else if (e.key === 'Escape') {
    open.value = false
    e.stopPropagation()
  }
}

// --- new folder ---
const creating = ref(null) // { name, parent }
const saving = ref(false)
const error = ref('')
const nameInput = ref(null)

function startNew() {
  // Most often the next bin on the same shelf, so start beside the current pick.
  const current = locations.value.find((l) => l.id === model.value)
  creating.value = { name: query.value.trim(), parent: current?.parent_id ?? '' }
  error.value = ''
  open.value = false
  nextTick(() => nameInput.value?.focus())
}

async function create() {
  const name = creating.value.name.trim()
  if (!name || saving.value) return
  error.value = ''
  saving.value = true
  try {
    const made = await api('/locations', {
      method: 'POST',
      body: { name, parent_id: creating.value.parent || null },
    })
    await reloadRefData()
    model.value = made.id
    creating.value = null
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

// Let a click on an option land before the list closes.
function onBlur() {
  setTimeout(() => (open.value = false), 150)
}
</script>

<template>
  <div class="loc-picker">
    <!-- Not a <form>: this sits inside the item form -->
    <div v-if="creating" class="new-folder" role="group" aria-label="New folder">
      <label>
        New folder
        <input
          ref="nameInput"
          v-model="creating.name"
          maxlength="128"
          placeholder="Name (e.g. Bin 12)"
          @keydown.enter.prevent="create"
          @keydown.esc.stop="creating = null"
        />
      </label>
      <div class="field">
        <span class="field-label">Inside</span>
        <LocationPicker v-model="creating.parent" none-label="Top level" />
      </div>
      <p v-if="error" class="error">{{ error }}</p>
      <div class="new-actions">
        <button type="button" :disabled="saving || !creating.name.trim()" @click="create">
          {{ saving ? 'Creating…' : 'Create folder' }}
        </button>
        <button type="button" class="link" :disabled="saving" @click="creating = null">Cancel</button>
      </div>
    </div>
    <button v-else-if="!open" type="button" class="loc-current" @click="start">
      <span :class="{ muted: !selectedPath }">{{ selectedPath || noneLabel }}</span>
      <span class="muted" aria-hidden="true">▾</span>
    </button>
    <template v-else>
      <input
        ref="input"
        v-model="query"
        type="search"
        :placeholder="placeholder"
        autocomplete="off"
        @input="active = 0"
        @keydown="onKey"
        @blur="onBlur"
      />
      <ul class="loc-options" role="listbox">
        <li
          v-for="(opt, i) in options"
          :key="opt.id"
          role="option"
          :aria-selected="opt.id === model"
          :class="{ active: i === active, chosen: opt.id === model, new: opt.id === 'new' }"
          @mousedown.prevent="pick(opt)"
        >{{ opt.path }}</li>
        <li v-if="!matches.length && query" class="muted empty">No folder matches</li>
      </ul>
    </template>
  </div>
</template>

<style scoped>
.loc-picker { position: relative; min-width: 0; }
.loc-picker input { width: 100%; }
.loc-current {
  width: 100%; display: flex; justify-content: space-between; gap: 0.5rem; text-align: left;
  background: var(--bg); color: var(--text); border-color: var(--border);
}
.loc-current span:first-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.loc-options {
  position: absolute; z-index: 20; left: 0; right: 0; top: calc(100% + 2px);
  max-height: 50vh; overflow-y: auto; list-style: none; margin: 0; padding: 0.25rem 0;
  background: var(--card); border: 1px solid var(--border); border-radius: 6px;
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.18);
}
.loc-options li { padding: 0.45rem 0.6rem; cursor: pointer; overflow-wrap: anywhere; }
.loc-options li.active { background: var(--bg); }
.loc-options li.chosen { font-weight: 600; }
/* Stays in view below a long list */
.loc-options li.new {
  position: sticky; bottom: -0.25rem; color: var(--accent);
  background: var(--card); border-top: 1px solid var(--border);
}
.loc-options li.new.active { background: var(--bg); }
.new-folder { display: grid; gap: 0.5rem; padding: 0.6rem; border: 1px solid var(--border); border-radius: 6px; }
.new-actions { display: flex; align-items: center; gap: 1rem; }
.loc-options li.empty { cursor: default; }
</style>
