<script setup>
// Editable list of { key, value } attribute rows (mutates the array in place).
const props = defineProps({
  rows: { type: Array, required: true },
  schema: { type: Object, default: () => ({}) },
  disabled: { type: Boolean, default: false },
})

const unit = (key) => props.schema?.[key]?.unit || ''
</script>

<template>
  <div class="attrs">
    <span class="attrs-label">Attributes</span>
    <div v-for="(a, i) in rows" :key="i" class="attr-row">
      <input v-model="a.key" placeholder="key" aria-label="Attribute name" :disabled="disabled" />
      <input v-model="a.value" :placeholder="unit(a.key) || 'value'" aria-label="Attribute value" :disabled="disabled" />
      <button type="button" class="link danger small" :disabled="disabled" @click="rows.splice(i, 1)">Remove</button>
    </div>
    <button type="button" class="link small add-attr" :disabled="disabled" @click="rows.push({ key: '', value: '' })">
      + Add attribute
    </button>
  </div>
</template>

<style scoped>
.attrs { display: grid; gap: 0.4rem; font-size: 0.9rem; }
.attr-row { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.4fr) auto; gap: 0.5rem; align-items: center; }
.add-attr { justify-self: start; }
</style>
