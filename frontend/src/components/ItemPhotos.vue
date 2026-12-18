<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../api.js'
import { uploadImages } from '../images.js'

// Picture viewer/manager for one item. Mutates item.images in place.
const props = defineProps({ item: { type: Object, required: true } })
const emit = defineEmits(['close'])

const current = ref(props.item.images[0] ?? null)
const busy = ref(false)
const error = ref('')

async function onFiles(ev) {
  const files = [...ev.target.files]
  ev.target.value = ''
  if (!files.length) return
  busy.value = true
  error.value = ''
  const { added, errors } = await uploadImages(props.item.id, files)
  props.item.images.push(...added)
  if (added.length) current.value = added[added.length - 1]
  error.value = errors.join('; ')
  busy.value = false
}

async function remove(img) {
  if (!confirm('Delete this picture?')) return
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

function onKey(e) {
  if (e.key === 'Escape') emit('close')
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
      <p v-else class="muted">No pictures yet.</p>

      <div class="thumbs">
        <div v-for="img in item.images" :key="img.id" class="thumb" :class="{ active: img.id === current?.id }">
          <img :src="img.thumb_url" alt="" loading="lazy" @click="current = img" />
          <button class="link danger small" @click="remove(img)">Delete</button>
        </div>
      </div>

      <label class="upload">
        <span>{{ busy ? 'Uploading…' : 'Add pictures' }}</span>
        <input type="file" accept="image/*" multiple :disabled="busy" @change="onFiles" />
      </label>
      <p v-if="error" class="error">{{ error }}</p>
    </div>
  </div>
</template>
