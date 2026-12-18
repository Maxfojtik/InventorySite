<script setup>
import { computed, nextTick, ref } from 'vue'
import { useRefData } from '../refdata.js'

// Type-to-search folder picker. v-model is a location id or '' for none.
// Every typed word must appear somewhere in the path: "kal con" finds
// "Home / Office / Kallax / Connectors".
const model = defineModel({ type: [Number, String], default: '' })
const props = defineProps({
  placeholder: { type: String, default: 'Search folders…' },
  noneLabel: { type: String, default: '— none —' },
  allowNone: { type: Boolean, default: true },
})

const { locationPaths, sortedLocations } = useRefData()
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
])

function start() {
  query.value = ''
  active.value = 0
  open.value = true
  nextTick(() => input.value?.focus())
}

function pick(opt) {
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

// Let a click on an option land before the list closes.
function onBlur() {
  setTimeout(() => (open.value = false), 150)
}
</script>

<template>
  <div class="loc-picker">
    <button v-if="!open" type="button" class="loc-current" @click="start">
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
          :class="{ active: i === active, chosen: opt.id === model }"
          @mousedown.prevent="pick(opt)"
        >{{ opt.path }}</li>
        <li v-if="!options.length" class="muted empty">No folder matches</li>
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
.loc-options li.empty { cursor: default; }
</style>
