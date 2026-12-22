<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api.js'
import { attrList } from '../attrs.js'
import { isOverdue } from '../checkouts.js'
import CheckoutStatus from '../components/CheckoutStatus.vue'
import ItemEditor from '../components/ItemEditor.vue'
import ItemPhotos from '../components/ItemPhotos.vue'
import TagChips from '../components/TagChips.vue'
import { editMode } from '../editmode.js'
import { bumpQuantity } from '../quantity.js'
import { useRefData } from '../refdata.js'

// Everything about one item, with its check-out history.
const route = useRoute()
const router = useRouter()
const { locationPaths, reloadRefData } = useRefData()

const item = ref(null)
const history = ref([])
const error = ref('')
const editing = ref(false)
const photosOpen = ref(false)
const id = computed(() => route.params.itemId)

async function loadHistory() {
  history.value = await api(`/items/${id.value}/checkouts`, { params: { limit: 200 } })
}

async function load() {
  error.value = ''
  item.value = null
  history.value = []
  try {
    const [, loaded] = await Promise.all([reloadRefData(), api(`/items/${id.value}`), loadHistory()])
    item.value = loaded
  } catch (e) {
    error.value = e.status === 404 ? 'This item no longer exists.' : e.message
  }
}
watch(id, (v) => v && load(), { immediate: true })

watch(editMode, (on) => {
  if (!on) editing.value = false
})

async function run(fn) {
  error.value = ''
  try {
    await fn()
  } catch (e) {
    error.value = e.message
  }
}

const adjust = (delta) => editMode.value && run(() => bumpQuantity(item.value, delta))

function onSaved(updated) {
  Object.assign(item.value, updated)
  editing.value = false
}

function onCheckout(updated) {
  Object.assign(item.value, updated)
  run(loadHistory)
}

function remove() {
  if (!editMode.value || !confirm(`Delete "${item.value.name}"?`)) return
  run(async () => {
    await api(`/items/${item.value.id}`, { method: 'DELETE' })
    router.push('/')
  })
}

const fmt = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })
const day = (iso) => fmt.format(new Date(iso))
</script>

<template>
  <p v-if="error" class="error">{{ error }}</p>
  <template v-if="item">
    <section class="card">
      <div class="head">
        <h1>{{ item.name }}</h1>
        <span v-if="editMode" class="actions">
          <button type="button" class="link" @click="editing = true">Edit</button>
          <button type="button" class="link danger" @click="remove">Delete</button>
        </span>
      </div>
      <div v-if="item.tags.length"><TagChips :tags="item.tags" /></div>

      <div class="layout">
        <button
          type="button"
          class="photo"
          :disabled="!item.images.length && !editMode"
          :aria-label="item.images.length ? 'Pictures' : 'Add pictures'"
          @click="photosOpen = true"
        >
          <img v-if="item.images.length" :src="item.images[0].url" :alt="item.name" />
          <span v-else class="muted small">{{ editMode ? '+ Add pictures' : 'No pictures' }}</span>
          <span v-if="item.images.length > 1" class="pic-count">{{ item.images.length }}</span>
        </button>

        <div>
          <dl class="kv">
            <dt>Quantity</dt>
            <dd class="qty">
              <button v-if="editMode" type="button" class="small" aria-label="One less" @click="adjust(-1)">−</button>
              <strong>{{ item.quantity }}</strong>
              <button v-if="editMode" type="button" class="small" aria-label="One more" @click="adjust(1)">+</button>
            </dd>
            <dt>Location</dt>
            <dd>
              <RouterLink v-if="item.location" :to="`/browse/${item.location.id}`">
                {{ locationPaths.get(item.location.id) ?? item.location.name }}
              </RouterLink>
              <template v-else>—</template>
            </dd>
            <dt>Category</dt>
            <dd>{{ item.category?.name ?? '—' }}</dd>
            <template v-for="a in attrList(item)" :key="a.key">
              <dt>{{ a.key }}</dt>
              <dd>{{ a.value }} {{ a.unit }}</dd>
            </template>
            <dt>Added</dt>
            <dd>{{ day(item.created_at) }}</dd>
          </dl>
          <p v-if="item.description" class="description">{{ item.description }}</p>
          <CheckoutStatus :item="item" @updated="onCheckout" />
        </div>
      </div>
    </section>

    <section v-if="item.checkoutable || history.length" class="card">
      <h2>Check-out history</h2>
      <p v-if="!history.length" class="muted">Never checked out.</p>
      <ul class="history">
        <li v-for="co in history" :key="co.id">
          <div>
            <strong>{{ co.user.username }}</strong>{{ co.quantity > 1 ? ` ×${co.quantity}` : '' }}
            <span v-if="co.destination"> · {{ co.destination }}</span>
          </div>
          <div class="small muted">
            {{ day(co.checked_out_at) }} –
            <template v-if="co.checked_in_at">
              {{ day(co.checked_in_at)
              }}<template v-if="co.checked_in_by && co.checked_in_by.id !== co.user.id">, returned by {{ co.checked_in_by.username }}</template>
            </template>
            <strong v-else :class="{ overdue: isOverdue(co) }">{{ isOverdue(co) ? 'overdue' : 'still out' }}</strong>
          </div>
          <div v-if="co.note" class="small muted">{{ co.note }}</div>
        </li>
      </ul>
    </section>

    <ItemPhotos v-if="photosOpen" :item="item" :editable="editMode" @close="photosOpen = false" />
    <ItemEditor v-if="editing" :item="item" @saved="onSaved" @close="editing = false" />
  </template>
</template>

<style scoped>
.head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 0.25rem 1rem; }
.head h1 { font-size: 1.3rem; margin: 0 0 0.4rem; overflow-wrap: anywhere; }
.actions { display: flex; gap: 1rem; }
.layout { display: grid; grid-template-columns: minmax(0, 280px) minmax(0, 1fr); gap: 1.25rem; margin-top: 0.75rem; }
.photo {
  position: relative; width: 100%; aspect-ratio: 1; padding: 0; overflow: hidden; align-self: start;
  background: var(--bg); border-color: var(--border);
}
.photo img { width: 100%; height: 100%; object-fit: cover; display: block; }
.kv dd { overflow-wrap: anywhere; }
.kv a { color: var(--accent); }
.qty { display: flex; align-items: center; gap: 0.6rem; }
.qty button { min-width: 2.2rem; min-height: 2.2rem; }
.description { white-space: pre-line; overflow-wrap: anywhere; }
.history { list-style: none; margin: 0; padding: 0; }
.history li { padding: 0.5rem 0; border-bottom: 1px solid var(--border); overflow-wrap: anywhere; }
.overdue { color: var(--danger); }
@media (max-width: 700px) {
  .layout { grid-template-columns: minmax(0, 1fr); }
  .photo { aspect-ratio: 4 / 3; }
}
</style>
