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

// Zoom: the camera's own zoom when the browser exposes it (Android Chrome;
// on phones with a telephoto lens this switches lenses, which also lets you
// stay far enough away to focus). Otherwise digital zoom: the preview is
// scaled and the shot is cropped to what you see.
const zoom = ref(1)
const zoomMin = ref(1)
const zoomMax = ref(4)
const zoomStep = ref(0.1)
const hwZoom = ref(false)
const ZOOM_KEY = 'camera-zoom'
let pendingZoom = null

function setupZoom() {
  const track = stream?.getVideoTracks()[0]
  const caps = track?.getCapabilities?.()
  hwZoom.value = !!(caps?.zoom && caps.zoom.max > caps.zoom.min)
  if (hwZoom.value) {
    zoomMin.value = caps.zoom.min
    zoomMax.value = Math.min(caps.zoom.max, 10)
    zoomStep.value = caps.zoom.step || 0.1
  } else {
    zoomMin.value = 1
    zoomMax.value = 4
    zoomStep.value = 0.1
  }
  setZoom(Number(localStorage.getItem(ZOOM_KEY)) || zoomMin.value)
}

function setZoom(v) {
  v = Math.min(zoomMax.value, Math.max(zoomMin.value, Number(v)))
  zoom.value = Math.round(v * 100) / 100
  localStorage.setItem(ZOOM_KEY, String(zoom.value))
  if (!hwZoom.value || pendingZoom !== null) {
    pendingZoom = hwZoom.value ? zoom.value : null
    return
  }
  // Coalesce slider/pinch updates into one applyConstraints per frame.
  pendingZoom = zoom.value
  requestAnimationFrame(async () => {
    const track = stream?.getVideoTracks()[0]
    const target = pendingZoom
    try {
      await track?.applyConstraints({ advanced: [{ zoom: target }] })
    } catch {
      hwZoom.value = false // camera refused: fall back to digital zoom
    }
    pendingZoom = null
    if (hwZoom.value && zoom.value !== target) setZoom(zoom.value)
  })
}

const digitalScale = computed(() => (hwZoom.value ? 1 : zoom.value))
const videoTransform = computed(() => {
  const parts = []
  if (facing.value === 'user') parts.push('scaleX(-1)')
  if (digitalScale.value !== 1) parts.push(`scale(${digitalScale.value})`)
  return parts.join(' ') || 'none'
})
const zoomLabel = computed(() => `${zoom.value.toFixed(1)}×`)

// Two-finger pinch on the preview
let pinch = null
const dist = (t) => Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY)
function onTouchStart(e) {
  if (e.touches.length === 2) pinch = { d: dist(e.touches), z: zoom.value }
}
function onTouchMove(e) {
  if (pinch && e.touches.length === 2) {
    e.preventDefault()
    setZoom(pinch.z * (dist(e.touches) / pinch.d))
  }
}
function onTouchEnd(e) {
  if (e.touches.length < 2) pinch = null
}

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
    setupZoom()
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
  // Digital zoom: keep only the centre part that's visible in the preview.
  const k = digitalScale.value
  const sw = Math.round(v.videoWidth / k)
  const sh = Math.round(v.videoHeight / k)
  const canvas = document.createElement('canvas')
  canvas.width = sw
  canvas.height = sh
  const ctx = canvas.getContext('2d')
  ctx.drawImage(v, (v.videoWidth - sw) / 2, (v.videoHeight - sh) / 2, sw, sh, 0, 0, sw, sh)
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
  else if (e.key === '+' || e.key === '=') setZoom(zoom.value + 0.5)
  else if (e.key === '-') setZoom(zoom.value - 0.5)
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
    <div class="cam-view" @touchstart="onTouchStart" @touchmove="onTouchMove" @touchend="onTouchEnd" @touchcancel="onTouchEnd">
      <video ref="video" class="cam-video" :style="{ transform: videoTransform }" autoplay muted playsinline />
    </div>
    <div v-if="flash" class="cam-flash" />

    <p v-if="starting" class="cam-msg">Starting camera…</p>
    <div v-else-if="error" class="cam-msg">
      <p>{{ error }}</p>
      <button class="cam-btn" @click="start">Try again</button>
    </div>

    <div v-if="!starting && !error" class="cam-zoom">
      <button class="cam-btn small" aria-label="Zoom out" @click="setZoom(zoom - 0.5)">−</button>
      <input
        type="range"
        :min="zoomMin"
        :max="zoomMax"
        :step="zoomStep"
        :value="zoom"
        aria-label="Zoom"
        @input="setZoom($event.target.value)"
      />
      <button class="cam-btn small" aria-label="Zoom in" @click="setZoom(zoom + 0.5)">+</button>
      <button class="cam-btn small zoom-label" title="Reset zoom" @click="setZoom(zoomMin)">{{ zoomLabel }}</button>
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
  display: grid; grid-template-rows: minmax(0, 1fr) auto auto;
  touch-action: none; /* pinch zooms the camera, not the page */
}
.cam-view { position: relative; min-height: 0; overflow: hidden; }
.cam-video { width: 100%; height: 100%; object-fit: contain; background: #000; transform-origin: center; }
.cam-zoom {
  display: flex; align-items: center; gap: 0.6rem; padding: 0.5rem 1.25rem 0;
  background: rgba(0, 0, 0, 0.6);
}
.cam-zoom input[type='range'] { flex: 1; min-width: 0; padding: 0; border: none; background: transparent; accent-color: #fff; }
.cam-btn.small { padding: 0.2rem 0.7rem; font-size: 0.95rem; }
.zoom-label { min-width: 3.6rem; font-variant-numeric: tabular-nums; }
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
