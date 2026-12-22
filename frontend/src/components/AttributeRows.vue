<script setup>
// Editable list of { key, value, fixed } attribute rows (mutates the array in
// place). Fixed rows are fields of the category: their name can't be changed,
// and leaving one empty means it isn't saved.
const props = defineProps({
  rows: { type: Array, required: true },
  schema: { type: Object, default: () => ({}) },
  disabled: { type: Boolean, default: false },
})

const field = (row) => (row.fixed ? props.schema?.[row.key] : null)

// Keep a value that isn't one of the options (any more) selectable.
function options(row) {
  const list = field(row)?.options ?? []
  return row.value !== '' && !list.includes(String(row.value)) ? [String(row.value), ...list] : list
}
</script>

<template>
  <div class="attrs">
    <span class="attrs-label">Attributes</span>
    <div v-for="(a, i) in rows" :key="i" class="attr-row">
      <template v-if="field(a)">
        <span class="attr-name">{{ a.key }}</span>
        <select v-if="field(a).type === 'choice'" v-model="a.value" :aria-label="a.key" :disabled="disabled">
          <option value="">—</option>
          <option v-for="o in options(a)" :key="o" :value="o">{{ o }}</option>
        </select>
        <input
          v-else
          v-model="a.value"
          :inputmode="field(a).type === 'number' ? 'decimal' : 'text'"
          :aria-label="a.key"
          :disabled="disabled"
        />
        <span class="muted small">{{ field(a).unit }}</span>
      </template>
      <template v-else>
        <input v-model="a.key" placeholder="key" aria-label="Attribute name" :disabled="disabled" />
        <input v-model="a.value" placeholder="value" aria-label="Attribute value" :disabled="disabled" />
        <button type="button" class="link danger small" :disabled="disabled" @click="rows.splice(i, 1)">Remove</button>
      </template>
    </div>
    <button
      type="button"
      class="link small add-attr"
      :disabled="disabled"
      @click="rows.push({ key: '', value: '', fixed: false })"
    >
      + Add attribute
    </button>
  </div>
</template>

<style scoped>
.attrs { display: grid; gap: 0.4rem; font-size: 0.9rem; }
.attr-row { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.4fr) 3.6rem; gap: 0.5rem; align-items: center; }
.attr-name { overflow-wrap: anywhere; }
.add-attr { justify-self: start; }
</style>
