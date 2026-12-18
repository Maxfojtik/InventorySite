<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../api.js'
import { ago, refreshOutCount } from '../checkouts.js'
import { useRefData } from '../refdata.js'
import LocationPicker from './LocationPicker.vue'

// Check one check-out back in. `item` is the checked-out item, `checkout` the
// open check-out. Emits 'done' with the check-out (which carries the fresh item).
const props = defineProps({
  item: { type: Object, required: true },
  checkout: { type: Object, required: true },
})
const emit = defineEmits(['done', 'close'])

const { locationPaths } = useRefData()
const home = props.item.location?.id ?? ''
const elsewhere = ref(false)
const where = ref(home)
const saving = ref(false)
const error = ref('')

async function submit() {
  error.value = ''
  saving.value = true
  try {
    const body = elsewhere.value && where.value !== home ? { location_id: where.value || null } : {}
    if (elsewhere.value && !where.value) {
      error.value = 'Pick a folder, or put it back in its home spot'
      return
    }
    const done = await api(`/checkouts/${props.checkout.id}/checkin`, { method: 'POST', body })
    refreshOutCount()
    emit('done', done)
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
    <form class="card sheet" role="dialog" :aria-label="`Check in ${item.name}`" @submit.prevent="submit">
      <div class="sheet-head">
        <h2>Check in</h2>
        <button type="button" class="link" @click="emit('close')">Cancel</button>
      </div>
      <p class="sheet-item">
        <strong>{{ item.name }}</strong>
        <span class="muted small">
          {{ checkout.quantity > 1 ? `${checkout.quantity} · ` : '' }}out with {{ checkout.user.username }}
          since {{ ago(checkout.checked_out_at) }}
        </span>
      </p>
      <div class="seg">
        <button type="button" :class="{ on: !elsewhere }" @click="elsewhere = false">Back to its spot</button>
        <button type="button" :class="{ on: elsewhere }" @click="elsewhere = true">Somewhere else</button>
      </div>
      <p v-if="!elsewhere" class="muted small">
        {{ home ? locationPaths.get(home) : 'It has no home folder yet.' }}
      </p>
      <template v-else>
        <LocationPicker v-model="where" :allow-none="false" />
        <p class="muted small">This becomes its new home folder.</p>
      </template>
      <p v-if="error" class="error">{{ error }}</p>
      <button type="submit" :disabled="saving">{{ saving ? 'Checking in…' : 'Check in' }}</button>
    </form>
  </div>
</template>
