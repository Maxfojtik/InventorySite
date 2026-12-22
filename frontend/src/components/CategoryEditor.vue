<script setup>
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { api } from '../api.js'
import { fieldNames } from '../attrs.js'

// Rename a category and set its fields (Edit mode only). Emits 'saved'.
const props = defineProps({ category: { type: Object, required: true } })
const emit = defineEmits(['saved', 'close'])

let nextId = 0
const form = reactive({
  name: props.category.name,
  // `was` is the saved name, so a renamed field takes its values along.
  fields: fieldNames(props.category.attribute_schema).map((name) => {
    const f = props.category.attribute_schema[name]
    return {
      id: nextId++,
      was: name,
      name,
      type: f.type ?? 'text',
      unit: f.unit ?? '',
      options: (f.options ?? []).join(', '),
    }
  }),
})
const saving = ref(false)
const error = ref('')

const add = () => form.fields.push({ id: nextId++, was: null, name: '', type: 'text', unit: '', options: '' })

function moveUp(i) {
  form.fields.splice(i - 1, 0, form.fields.splice(i, 1)[0])
}

async function save() {
  error.value = ''
  const schema = {}
  const renames = {}
  for (const [order, f] of form.fields.entries()) {
    const name = f.name.trim()
    if (Object.hasOwn(schema, name)) {
      error.value = `There are two fields called "${name}"`
      return
    }
    const options = [...new Set(f.options.split(',').map((o) => o.trim()).filter(Boolean))]
    if (f.type === 'choice' && !options.length) {
      error.value = `Add at least one option for "${name}"`
      return
    }
    schema[name] = {
      type: f.type,
      order,
      ...(f.unit.trim() && f.type !== 'choice' ? { unit: f.unit.trim() } : {}),
      ...(f.type === 'choice' ? { options } : {}),
    }
    if (f.was && f.was !== name) renames[f.was] = name
  }
  saving.value = true
  try {
    await api(`/categories/${props.category.id}`, {
      method: 'PATCH',
      body: { name: form.name.trim(), attribute_schema: schema, renames },
    })
    emit('saved')
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

function onKey(e) {
  if (e.key === 'Escape') emit('close')
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <div class="overlay" @click.self="emit('close')">
    <form class="card sheet wide" role="dialog" :aria-label="`Edit ${category.name}`" @submit.prevent="save">
      <div class="sheet-head">
        <h2>Edit category</h2>
        <button type="button" class="link" @click="emit('close')">Cancel</button>
      </div>
      <label>Name <input v-model="form.name" required maxlength="128" /></label>
      <div class="field">
        <span class="field-label">Fields</span>
        <p class="muted small hint">Every item in this category gets these boxes, and Claude fills them in on the Intake page.</p>
        <div v-for="(f, i) in form.fields" :key="f.id" class="field-row">
          <input v-model="f.name" class="name" placeholder="Name (e.g. resistance)" aria-label="Field name" required maxlength="64" />
          <select v-model="f.type" aria-label="Field type">
            <option value="text">Text</option>
            <option value="number">Number</option>
            <option value="choice">Pick from a list</option>
          </select>
          <input v-if="f.type !== 'choice'" v-model="f.unit" class="unit" placeholder="Unit" aria-label="Unit" maxlength="16" />
          <input v-else v-model="f.options" class="options" placeholder="0402, 0603, 0805" aria-label="Options, separated by commas" />
          <span class="field-actions">
            <button type="button" class="link small" :disabled="i === 0" @click="moveUp(i)">Move up</button>
            <button type="button" class="link danger small" @click="form.fields.splice(i, 1)">Remove</button>
          </span>
        </div>
        <button type="button" class="link small add" @click="add">+ Add field</button>
        <p class="muted small hint">Removing a field keeps the values items already have.</p>
      </div>
      <p v-if="error" class="error">{{ error }}</p>
      <button type="submit" :disabled="saving">{{ saving ? 'Saving…' : 'Save category' }}</button>
    </form>
  </div>
</template>

<style scoped>
.wide { width: min(640px, 100%); }
.hint { margin: 0; }
.field-row {
  display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem;
  padding: 0.5rem 0; border-bottom: 1px solid var(--border);
}
.name { flex: 2 1 10rem; }
.unit { flex: 1 1 4rem; }
.options { flex: 1 1 100%; }
.field-actions { display: flex; gap: 0.75rem; margin-left: auto; }
.add { justify-self: start; }
</style>
