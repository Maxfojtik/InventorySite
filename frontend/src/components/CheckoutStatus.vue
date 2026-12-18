<script setup>
import { ref } from 'vue'
import { ago, dueLabel, isOverdue } from '../checkouts.js'
import CheckinDialog from './CheckinDialog.vue'
import CheckoutDialog from './CheckoutDialog.vue'

// Who has this item and Check out / Check in buttons. Works in View mode:
// any logged-in account can check things out and back in.
// Emits 'updated' with the fresh item.
const props = defineProps({ item: { type: Object, required: true } })
const emit = defineEmits(['updated'])

const checkingOut = ref(false)
const checkingIn = ref(null) // the open check-out being returned

function onOut(updated) {
  checkingOut.value = false
  emit('updated', updated)
}

function onIn(done) {
  checkingIn.value = null
  emit('updated', done.item)
}
</script>

<template>
  <div v-if="item.checkoutable || item.open_checkouts.length" class="co-status">
    <div v-for="co in item.open_checkouts" :key="co.id" class="co-line" :class="{ overdue: isOverdue(co) }">
      <span>
        <strong>Out</strong>{{ co.quantity > 1 ? ` ×${co.quantity}` : '' }} · {{ co.user.username }}
        <span class="muted">· {{ ago(co.checked_out_at) }}</span>
        <span v-if="co.destination" class="muted"> · {{ co.destination }}</span>
        <span v-if="co.due_at" class="due"> · {{ dueLabel(co.due_at) }}</span>
      </span>
      <button type="button" class="small" @click="checkingIn = co">Check in</button>
    </div>
    <div v-if="item.checkoutable && item.available > 0" class="co-line">
      <span v-if="item.open_checkouts.length" class="muted">{{ item.available }} still here</span>
      <span v-else class="in">✓ In</span>
      <button type="button" class="small" @click="checkingOut = true">Check out</button>
    </div>
  </div>

  <CheckoutDialog v-if="checkingOut" :item="item" @done="onOut" @close="checkingOut = false" />
  <CheckinDialog
    v-if="checkingIn"
    :item="item"
    :checkout="checkingIn"
    @done="onIn"
    @close="checkingIn = null"
  />
</template>

<style scoped>
.co-status { display: grid; gap: 0.25rem; margin-top: 0.3rem; font-size: 0.85rem; }
.co-line { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; }
.co-line button { white-space: nowrap; padding: 0.1rem 0.5rem; }
.co-line.overdue .due { color: var(--danger); font-weight: 600; }
.in { color: #3a9a4d; }
</style>
