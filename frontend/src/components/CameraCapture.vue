<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

// Full-screen in-app camera. Emits 'capture' with a JPEG File per shot and
// stays open so you can take several. Emits 'close' when done.
// Uploads still go through the normal API, so the server re-encodes them.
const emit = defineEmits(['capture', 'close'])

const video = ref(null)
const facing = ref(localStorage.getItem('camera-facing') || 'environment')
const cameraCount = ref(0)
const starting = ref(true)
const error = ref('')
const flash = ref(false)
const taken = ref(0)
const lastThumb = ref('')
let stream = null

const canSwitch = computed(() => cameraCount.value > 1)

function stop() {
  stream?.getTracks().forEach((t) => t.stop())
  stream = null
  if (video.value) video.value.srcObject = null
}

function describe(e) {
  switch (e?.name) {
    case 'NotAllowedError':
    case 'SecurityError':
      return "Camera access was blocked. Allow the camera for this site in your browser's settings, then try again."
    case 'NotFoundError':
    case 'OverconstrainedError':
      return 'No camera was found on this device.'
    case 'NotReadableError':
    case 'AbortError':
      return 'The camera is in use by another app. Close it and try again.'
    default:
      return `Couldn't start the camera (${e?.name || e}).`
  }
}

async function start() {
  stop()
  starting.value = true
  error.value = ''
  if (!window.isSecureContext) {
    error.value = 'The camera only works over HTTPS. Open the site through its https:// address.'
    starting.value = false
    return
  }
  const want = { facingMode: { ideal: facing.value }, width: { ideal: 2560 }, height: { ideal: 1920 } }
  try {
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: want, audio: false })
    } catch (e) {
      if (e?.name !== 'OverconstrainedError') throw e
      stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false })
    }
    await nextTick()
    video.value.srcObject = stream
    await video.value.play().catch(() => {}) // iOS: autoplay+muted+playsinline usually suffices
    // Device labels/count are only reliable after permission is granted.
    const devices = await navigator.mediaDevices.enumerateDevices()
    cameraCount.value = devices.filter((d) => d.kind === 'videoinput').length
  } catch (e) {
    stop()
    error.value = describe(e)
  } finally {
    starting.value = false
  }
}

function switchCamera() {
  facing.value = facing.value === 'environment' ? 'user' : 'environment'
  localStorage.setItem('camera-facing', facing.value)
  start()
}

async function shoot() {
  const v = video.value
  if (!stream || !v?.videoWidth) return
  const canvas = document.createElement('canvas')
  canvas.width = v.videoWidth
  canvas.height = v.videoHeight
  canvas.getContext('2d').drawImage(v, 0, 0)
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.92))
  if (!blob) {
    error.value = 'Capturing the photo failed. Try again.'
    return
  }
  flash.value = true
  setTimeout(() => (flash.value = false), 150)
  taken.value++
  if (lastThumb.value) URL.revokeObjectURL(lastThumb.value)
  lastThumb.value = URL.createObjectURL(blob)
  emit('capture', new File([blob], `camera-${Date.now()}.jpg`, { type: 'image/jpeg' }))
}

function close() {
  stop()
  emit('close')
}

function onKey(e) {
  if (e.key === 'Escape') close()
  else if (e.key === ' ' || e.key === 'Enter') {
    e.preventDefault()
    shoot()
  }
}

// Release the camera if the tab is hidden (phone locked, app switched).
function onVisibility() {
  if (document.hidden) stop()
  else if (!error.value) start()
}

onMounted(() => {
  window.addEventListener('keydown', onKey)
  document.addEventListener('visibilitychange', onVisibility)
  start()
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey)
  document.removeEventListener('visibilitychange', onVisibility)
  stop()
  if (lastThumb.value) URL.revokeObjectURL(lastThumb.value)
})
</script>

<template>
  <div class="cam" role="dialog" aria-label="Camera">
    <video ref="video" class="cam-video" :class="{ mirror: facing === 'user' }" autoplay muted playsinline />
    <div v-if="flash" class="cam-flash" />

    <p v-if="starting" class="cam-msg">Starting camera…</p>
    <div v-else-if="error" class="cam-msg">
      <p>{{ error }}</p>
      <button class="cam-btn" @click="start">Try again</button>
    </div>

    <div class="cam-bar">
      <button class="cam-btn" @click="close">{{ taken ? 'Done' : 'Cancel' }}</button>
      <button
        class="cam-shutter"
        aria-label="Take photo"
        :disabled="starting || !!error"
        @click="shoot"
      />
      <div class="cam-right">
        <img v-if="lastThumb" :src="lastThumb" alt="" class="cam-last" />
        <span v-if="taken" class="cam-count">{{ taken }}</span>
        <button v-if="canSwitch" class="cam-btn" aria-label="Switch camera" @click="switchCamera">⟲</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.cam {
  position: fixed; inset: 0; z-index: 50; background: #000; color: #fff;
  display: grid; grid-template-rows: 1fr auto;
}
.cam-video { width: 100%; height: 100%; object-fit: contain; min-height: 0; background: #000; }
.cam-video.mirror { transform: scaleX(-1); }
.cam-flash { position: absolute; inset: 0; background: #fff; opacity: 0.7; pointer-events: none; }
.cam-msg {
  position: absolute; inset: 0 0 auto; margin: 0; padding: 2rem 1.5rem; text-align: center;
  display: grid; gap: 1rem; justify-items: center;
}
.cam-msg p { margin: 0; max-width: 32rem; }
.cam-bar {
  display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 1rem;
  padding: 1rem 1.25rem calc(1rem + env(safe-area-inset-bottom));
  background: rgba(0, 0, 0, 0.6);
}
.cam-right { display: flex; align-items: center; justify-content: flex-end; gap: 0.6rem; }
.cam-btn {
  background: transparent; border: 1px solid rgba(255, 255, 255, 0.5); color: #fff;
  padding: 0.5rem 0.9rem; border-radius: 999px; font-size: 1rem; justify-self: start;
}
.cam-shutter {
  width: 72px; height: 72px; padding: 0; border-radius: 50%;
  background: #fff; border: 5px solid rgba(255, 255, 255, 0.45); background-clip: padding-box;
}
.cam-shutter:active { transform: scale(0.94); }
.cam-shutter:disabled { opacity: 0.4; }
.cam-last { width: 44px; height: 44px; object-fit: cover; border-radius: 6px; border: 2px solid #fff; }
.cam-count { font-variant-numeric: tabular-nums; }
</style>
