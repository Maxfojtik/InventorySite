<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { api } from '../api.js'
import { auth } from '../auth.js'
import { ago, dueLabel, isOverdue, refreshOutCount } from '../checkouts.js'
import CheckinDialog from '../components/CheckinDialog.vue'
import { useRefData } from '../refdata.js'

// Everything checked out right now, overdue first.
const { locationPaths, reloadRefData } = useRefData()
const list = ref([])
const mine = ref(localStorage.getItem('out-mine') === '1')
const error = ref('')
const loading = ref(true)
const returning = ref(null)

const sorted = computed(() =>
  [...list.value].sort((a, b) => Number(isOverdue(b)) - Number(isOverdue(a))),
)

async function load() {
  error.value = ''
  try {
    list.value = await api('/checkouts', { params: { open: true, mine: mine.value || '' } })
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

watch(mine, (v) => {
  localStorage.setItem('out-mine', v ? '1' : '0')
  load()
})

function onDone(done) {
  list.value = list.value.filter((c) => c.id !== done.id)
  returning.value = null
}

onMounted(async () => {
  await Promise.all([reloadRefData(), load()])
  refreshOutCount()
})
</script>

<template>
  <section class="card">
    <div class="out-head">
      <h2>Checked out</h2>
      <label class="check"><input v-model="mine" type="checkbox" /> Only mine ({{ auth.user?.username }})</label>
    </div>
    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="!loading && !sorted.length" class="muted">Nothing is checked out. Items with a check-out tag (like Tool) show a Check out button.</p>
    <ul class="out-list">
      <li v-for="co in sorted" :key="co.id" :class="{ overdue: isOverdue(co) }">
        <img v-if="co.item.images.length" :src="co.item.images[0].thumb_url" alt="" class="thumb" loading="lazy" />
        <span v-else class="thumb" />
        <div class="body">
          <RouterLink :to="`/items/${co.item.id}`" class="item-link"><strong>{{ co.item.name }}</strong></RouterLink>{{ co.quantity > 1 ? ` ×${co.quantity}` : '' }}
          <div class="small">
            {{ co.user.username }} · {{ ago(co.checked_out_at) }}
            <span v-if="co.destination"> · {{ co.destination }}</span>
            <span v-if="co.due_at" class="due"> · {{ dueLabel(co.due_at) }}</span>
          </div>
          <div v-if="co.note" class="small muted">{{ co.note }}</div>
          <div v-if="co.item.location" class="small muted">
            Home: <RouterLink :to="`/browse/${co.item.location.id}`">{{ locationPaths.get(co.item.location.id) }}</RouterLink>
          </div>
        </div>
        <button type="button" @click="returning = co">Check in</button>
      </li>
    </ul>
  </section>

  <CheckinDialog
    v-if="returning"
    :item="returning.item"
    :checkout="returning"
    @done="onDone"
    @close="returning = null"
  />
</template>

<style scoped>
.out-head { display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 0.5rem; }
.check { display: flex; align-items: center; gap: 0.4rem; }
.check input { padding: 0; }
.out-list { list-style: none; margin: 0; padding: 0; }
.out-list li {
  display: flex; align-items: center; gap: 0.75rem; padding: 0.6rem 0;
  border-bottom: 1px solid var(--border);
}
.thumb { flex: none; width: 48px; height: 48px; border-radius: 6px; object-fit: cover; background: var(--bg); }
.body { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.body a { color: inherit; }
li.overdue .due { color: var(--danger); font-weight: 600; }
li button { flex: none; }
</style>
