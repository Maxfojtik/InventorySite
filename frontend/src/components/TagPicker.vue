<script setup>
import { TAG_COLORS, useRefData } from '../refdata.js'

// Tap tags on and off. v-model is an array of tag ids.
const model = defineModel({ type: Array, default: () => [] })
const { tags } = useRefData()

function toggle(id) {
  model.value = model.value.includes(id) ? model.value.filter((x) => x !== id) : [...model.value, id]
}
</script>

<template>
  <div class="tag-picker">
    <button
      v-for="t in tags"
      :key="t.id"
      type="button"
      class="chip toggle"
      :class="{ on: model.includes(t.id) }"
      :style="{ '--chip': TAG_COLORS[t.color] ?? TAG_COLORS.gray }"
      :aria-pressed="model.includes(t.id)"
      @click="toggle(t.id)"
    >{{ t.name }}</button>
    <RouterLink v-if="!tags.length" to="/locations" class="muted small">No tags yet: add some</RouterLink>
  </div>
</template>

<style scoped>
.tag-picker { display: flex; flex-wrap: wrap; gap: 0.35rem; align-items: center; }
</style>
