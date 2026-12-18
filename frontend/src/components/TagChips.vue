<script setup>
import { TAG_COLORS } from '../refdata.js'

// Read-only coloured tag labels.
defineProps({ tags: { type: Array, default: () => [] } })
</script>

<template>
  <span
    v-for="t in tags"
    :key="t.id"
    class="chip"
    :style="{ '--chip': TAG_COLORS[t.color] ?? TAG_COLORS.gray }"
  >{{ t.name }}</span>
</template>
