<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { api } from '../api.js'
import { addSchemaRows, toObject, toRows } from '../attrs.js'
import { useRefData } from '../refdata.js'
import AttributeRows from './AttributeRows.vue'

// Edit dialog for one item (edit mode only). Emits 'saved' with the updated item.
const props = defineProps({ item: { type: Object, required: true } })
const emit = defineEmits(['saved', 'close'])

const { categories, locationPaths, sortedLocations } = useRefData()

const form = reactive({
  name: props.item.name,
  quantity: props.item.quantity,
  category_id: props.item.category?.id ?? '',
  location_id: props.item.location?.id ?? '',
  description: props.item.description ?? '',
  attrs: toRows(props.item.attributes),
})
const saving = ref(false)
const error = ref('')

const category = computed(() => categories.value.find((c) => c.id === form.category_id))
watch(() => form.category_id, () => addSchemaRows(form.attrs, category.value))

async function save() {
  error.value = ''
  saving.value = true
  try {
    const updated = await api(`/items/${props.item.id}`, {
      method: 'PATCH',
      body: {
        name: form.name.trim(),
        quantity: Number(form.quantity),
        category_id: form.category_id || null,
        location_id: form.location_id || null,
        description: form.description.trim() || null,
        attributes: toObject(form.attrs),
      },
    })
    emit('saved', updated)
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
    <form class="card editor grid" role="dialog" :aria-label="`Edit ${item.name}`" @submit.prevent="save">
      <div class="span4 editor-head">
        <h2>Edit item</h2>
        <button type="button" class="link" @click="emit('close')">Cancel</button>
      </div>
      <label class="span3">Name <input v-model="form.name" required maxlength="255" /></label>
      <label>Qty <input v-model="form.quantity" type="number" min="0" required /></label>
      <label class="span2">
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
      <label class="span4">Description <textarea v-model="form.description" class="prose" rows="3" /></label>
      <AttributeRows class="span4" :rows="form.attrs" :schema="category?.attribute_schema" />
      <p v-if="error" class="span4 error">{{ error }}</p>
      <div class="span4"><button type="submit" :disabled="saving">{{ saving ? 'Saving…' : 'Save changes' }}</button></div>
    </form>
  </div>
</template>

<style scoped>
.editor { width: min(760px, 100%); margin: 0; }
.editor-head { display: flex; justify-content: space-between; align-items: baseline; }
.editor-head h2 { margin: 0; }
.span3 { grid-column: span 3; }
textarea.prose { font-family: inherit; }
@media (max-width: 700px) {
  .span3 { grid-column: span 2; }
}
</style>
