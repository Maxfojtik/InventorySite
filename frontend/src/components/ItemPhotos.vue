<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../api.js'
import { cameraSupported, uploadImages } from '../images.js'
import CameraCapture from './CameraCapture.vue'

// Picture viewer for one item; adding and deleting only when editable (Edit
// mode). Mutates item.images in place.
const props = defineProps({
  item: { type: Object, required: true },
  editable: { type: Boolean, default: false },
})
const emit = defineEmits(['close'])

const current = ref(props.item.images[0] ?? null)
const pending = ref(0) // uploads in flight
const busy = computed(() => pending.value > 0)
const error = ref('')
const cameraOpen = ref(false)
const captureInput = ref(null)

async function upload(files) {
  if (!files.length) return
  pending.value += files.length
  const { added, errors } = await uploadImages(props.item.id, files)
  pending.value -= files.length
  props.item.images.push(...added)
  if (added.length) current.value = added[added.length - 1]
  if (errors.length) error.value = errors.join('; ')
}

function onFiles(ev) {
  const files = [...ev.target.files]
  ev.target.value = ''
  error.value = ''
  upload(files)
}

function takePhoto() {
  error.value = ''
  // In-app viewfinder where possible; otherwise the phone's own camera app.
  if (cameraSupported()) cameraOpen.value = true
  else captureInput.value?.click()
}

function onKey(e) {
  if (e.key === 'Escape' && !cameraOpen.value) emit('close')
}

async function remove(img) {
  if (!props.editable || !confirm('Delete this picture?')) return
  error.value = ''
  try {
    await api(`/images/${img.id}`, { method: 'DELETE' })
  } catch (e) {
    error.value = e.message
    return
  }
  const list = props.item.images
  const i = list.findIndex((x) => x.id === img.id)
  list.splice(i, 1)
  if (current.value?.id === img.id) current.value = list[Math.min(i, list.length - 1)] ?? null
}

onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <div class="overlay" @click.self="emit('close')">
    <div class="card photos" role="dialog" :aria-label="`Pictures of ${item.name}`">
      <div class="photos-head">
        <h2>{{ item.name }}</h2>
        <button class="link" @click="emit('close')">Close</button>
      </div>

      <a v-if="current" :href="current.url" target="_blank" rel="noopener" class="photo-main">
        <img :src="current.url" :width="current.width" :height="current.height" :alt="item.name" />
      </a>
      <p v-else class="muted">No pictures yet.{{ editable ? '' : ' Switch on Edit mode to add some.' }}</p>

      <div class="thumbs">
        <div v-for="img in item.images" :key="img.id" class="thumb" :class="{ active: img.id === current?.id }">
          <img :src="img.thumb_url" alt="" loading="lazy" @click="current = img" />
          <button v-if="editable" class="link danger small" @click="remove(img)">Delete</button>
        </div>
      </div>

      <div v-if="editable" class="add-row">
        <button type="button" @click="takePhoto">Take photo</button>
        <label class="upload">
          <span class="muted small">or choose files</span>
          <input type="file" accept="image/*" multiple @change="onFiles" />
        </label>
        <span v-if="busy" class="muted small">Uploading {{ pending }}…</span>
      </div>
      <!-- Fallback when the in-app camera isn't available: opens the camera app directly -->
      <input ref="captureInput" type="file" accept="image/*" capture="environment" hidden @change="onFiles" />
      <p v-if="error" class="error">{{ error }}</p>
    </div>
  </div>
  <CameraCapture v-if="cameraOpen && editable" @capture="(f) => upload([f])" @close="cameraOpen = false" />
</template>

<style scoped>
.add-row { display: flex; flex-wrap: wrap; align-items: end; gap: 0.75rem; }
.add-row .upload { flex: 1; min-width: 12rem; }
</style>
