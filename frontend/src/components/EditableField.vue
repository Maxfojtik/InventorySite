<script setup>
import { computed, nextTick, ref } from 'vue'
import { saveAttribute, saveCategory, saveLocation } from '../itemfields.js'
import { useRefData } from '../refdata.js'
import LocationPicker from './LocationPicker.vue'

// One value of an item that turns into an input when clicked (Edit mode only).
// Lists save on picking; text saves on Enter or clicking away. Esc cancels.
const props = defineProps({
  item: { type: Object, required: true },
  field: { type: String, required: true }, // 'category', 'location' or 'attribute'
  attr: { type: Object, default: null }, // { key, value, unit } for an attribute
})

const { categories, locationPaths } = useRefData()

const open = ref(false)
const saving = ref(false)
const error = ref('')
const draft = ref('')
const control = ref(null) // the <select> or <input>

const current = computed(() =>
  props.field === 'attribute' ? String(props.attr.value) : (props.item[props.field]?.id ?? ''),
)
const text = computed(() => {
  if (props.field === 'attribute') return `${props.attr.key}: ${props.attr.value} ${props.attr.unit}`
  if (props.field === 'category') return props.item.category?.name ?? '—'
  const loc = props.item.location
  return loc ? (locationPaths.value.get(loc.id) ?? loc.name) : '—'
})
const label = computed(() => (props.field === 'attribute' ? props.attr.key : props.field))

const schema = computed(() =>
  props.field === 'attribute' ? props.item.category?.attribute_schema?.[props.attr.key] : null,
)
// [{ value, label }] for a <select>, or null for a text box
const options = computed(() => {
  if (props.field === 'category') return categories.value.map((c) => ({ value: c.id, label: c.name }))
  if (schema.value?.type !== 'choice') return null
  const list = schema.value.options ?? []
  // Keep a value that isn't one of the options (any more) selectable.
  const all = list.includes(current.value) ? list : [current.value, ...list]
  return all.map((o) => ({ value: o, label: o }))
})

async function start() {
  error.value = ''
  draft.value = current.value
  open.value = true
  await nextTick()
  const el = control.value
  if (!el) return // the location picker opens itself
  el.focus()
  if (el.tagName === 'INPUT') el.select()
  else {
    try {
      el.showPicker() // saves a second click
    } catch {
      // Older browsers: the list opens on the next click.
    }
  }
}

async function save(value) {
  const v = typeof value === 'string' ? value.trim() : value
  if (saving.value || v === current.value) return
  error.value = ''
  saving.value = true
  try {
    if (props.field === 'category') await saveCategory(props.item, v)
    else if (props.field === 'location') await saveLocation(props.item, v)
    else await saveAttribute(props.item, props.attr.key, v)
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

function commit() {
  if (!open.value) return
  open.value = false
  save(draft.value)
}

function onBlur(e) {
  // Still the active element: only the browser window lost focus.
  if (!open.value || document.activeElement === e.target) return
  save(draft.value)
  // Close a little later, so the page doesn't shift under the click that
  // caused this and make it miss.
  setTimeout(() => (open.value = false), 150)
}
</script>

<template>
  <span class="editable" :class="{ block: field !== 'attribute' }">
    <LocationPicker
      v-if="open && field === 'location'"
      class="picker"
      :model-value="current"
      auto-open
      @update:model-value="save"
      @close="open = false"
    />
    <span v-else-if="open" class="editing">
      <span v-if="attr">{{ attr.key }}:</span>
      <select
        v-if="options"
        ref="control"
        v-model="draft"
        :aria-label="label"
        @change="commit"
        @blur="onBlur"
        @keydown.esc="open = false"
      >
        <option value="">—</option>
        <option v-for="o in options" :key="o.value" :value="o.value">{{ o.label }}</option>
      </select>
      <input
        v-else
        ref="control"
        v-model="draft"
        :aria-label="label"
        :inputmode="schema?.type === 'number' ? 'decimal' : 'text'"
        autocomplete="off"
        @keydown.enter.prevent="commit"
        @blur="onBlur"
        @keydown.esc="open = false"
      />
      <span v-if="attr?.unit" class="muted">{{ attr.unit }}</span>
    </span>
    <button
      v-else
      type="button"
      class="value"
      :class="{ tag: field === 'attribute' }"
      :title="`Change ${label}`"
      :disabled="saving"
      @click="start"
    >{{ text }}</button>
    <span v-if="error" class="error small" role="alert">{{ error }}</span>
  </span>
</template>

<style scoped>
.editable.block { display: block; }
.value {
  max-width: 100%; padding: 0; text-align: left; overflow-wrap: anywhere;
  background: none; color: inherit; border: none; border-radius: 0; border-bottom: 1px dashed var(--accent);
}
.value.tag { padding: 0 0.4rem; border: 1px dashed var(--accent); border-radius: 4px; }
.value:hover:not(:disabled) { color: var(--accent); }
.editing { display: inline-flex; align-items: center; gap: 0.3rem; max-width: 100%; margin: 0 0.25rem 0.25rem 0; }
.editing input { width: 8rem; }
.editing input, .editing select { padding: 0.2rem 0.4rem; }
.block .editing, .block .editing select { width: 100%; }
.error { display: block; }
/* The column is narrow; the list of paths may be wider. */
.picker :deep(.loc-options) { min-width: 260px; }
</style>
