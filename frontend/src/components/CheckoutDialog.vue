<script setup>
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { api } from '../api.js'
import { auth } from '../auth.js'
import { refreshOutCount } from '../checkouts.js'

// Check an item out to the logged-in account. Emits 'done' with the updated item.
const props = defineProps({ item: { type: Object, required: true } })
const emit = defineEmits(['done', 'close'])

const DUE = [
  { key: '', label: 'No due date' },
  { key: '1', label: 'Tomorrow' },
  { key: '7', label: '1 week' },
  { key: 'date', label: 'Pick date' },
]

const form = reactive({ quantity: 1, destination: '', note: '', due: '', date: '' })
const saving = ref(false)
const error = ref('')

function dueAt() {
  if (form.due === 'date') {
    if (!form.date) return null
    const [y, m, d] = form.date.split('-').map(Number)
    return new Date(y, m - 1, d, 23, 59).toISOString()
  }
  if (!form.due) return null
  const d = new Date()
  d.setDate(d.getDate() + Number(form.due))
  d.setHours(23, 59, 0, 0)
  return d.toISOString()
}

async function submit() {
  error.value = ''
  saving.value = true
  try {
    const updated = await api(`/items/${props.item.id}/checkout`, {
      method: 'POST',
      body: {
        quantity: Number(form.quantity) || 1,
        destination: form.destination.trim() || null,
        note: form.note.trim() || null,
        due_at: dueAt(),
      },
    })
    refreshOutCount()
    emit('done', updated)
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
    <form class="card sheet" role="dialog" :aria-label="`Check out ${item.name}`" @submit.prevent="submit">
      <div class="sheet-head">
        <h2>Check out</h2>
        <button type="button" class="link" @click="emit('close')">Cancel</button>
      </div>
      <p class="sheet-item">
        <strong>{{ item.name }}</strong>
        <span class="muted small">to {{ auth.user?.username }}</span>
      </p>
      <label v-if="item.available > 1">
        How many (of {{ item.available }} available)
        <input v-model="form.quantity" type="number" min="1" :max="item.available" required />
      </label>
      <label>
        Where is it going?
        <input v-model="form.destination" maxlength="255" placeholder="e.g. Garage, car project, Mom's house" />
      </label>
      <div class="field">
        <span class="field-label">Due back</span>
        <div class="seg">
          <button
            v-for="d in DUE"
            :key="d.key"
            type="button"
            :class="{ on: form.due === d.key }"
            @click="form.due = d.key"
          >{{ d.label }}</button>
        </div>
        <input v-if="form.due === 'date'" v-model="form.date" type="date" required />
      </div>
      <label>Note <input v-model="form.note" maxlength="2000" placeholder="Optional" /></label>
      <p v-if="error" class="error">{{ error }}</p>
      <button type="submit" :disabled="saving">{{ saving ? 'Checking out…' : 'Check out' }}</button>
    </form>
  </div>
</template>
