<script setup>
import { computed } from 'vue'
import { encode } from 'uqr'

// QR code as a single SVG path. Always black on white so it scans in dark mode.
const props = defineProps({ text: { type: String, required: true } })

const qr = computed(() => encode(props.text, { ecc: 'M', border: 4 }))
const path = computed(() =>
  qr.value.data.flatMap((row, y) => row.map((on, x) => (on ? `M${x} ${y}h1v1h-1z` : ''))).join(''),
)
</script>

<template>
  <svg :viewBox="`0 0 ${qr.size} ${qr.size}`" shape-rendering="crispEdges" role="img" :aria-label="`QR code for ${text}`">
    <rect width="100%" height="100%" fill="#fff" />
    <path :d="path" fill="#000" />
  </svg>
</template>
