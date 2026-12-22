<script setup>
import { onMounted, reactive, ref, watch } from 'vue'
import { api } from '../api.js'
import { editMode } from '../editmode.js'
import CategoryEditor from '../components/CategoryEditor.vue'
import TagChips from '../components/TagChips.vue'
import { fieldNames } from '../attrs.js'
import { TAG_COLORS, useRefData } from '../refdata.js'

// Tags and categories. Folders (locations) are managed on the Browse page.
const { categories, tags, reloadRefData } = useRefData()
const error = ref('')
const tag = reactive({ name: '', color: 'gray', checkoutable: false })
const cat = reactive({ name: '' })
const editingCat = ref(null) // category in the edit dialog
const COLORS = Object.keys(TAG_COLORS)

// Adding and deleting needs Edit mode (top bar).
async function run(fn) {
  if (!editMode.value) return
  error.value = ''
  try {
    await fn()
    await reloadRefData()
  } catch (e) {
    error.value = e.message
  }
}

const addTag = () =>
  run(async () => {
    await api('/tags', { method: 'POST', body: { ...tag, name: tag.name.trim() } })
    Object.assign(tag, { name: '', color: 'gray', checkoutable: false })
  })

const patchTag = (t, body) => run(() => api(`/tags/${t.id}`, { method: 'PATCH', body }))

const renameTag = (t) => {
  const name = prompt('Rename tag:', t.name)
  if (name?.trim() && name.trim() !== t.name) patchTag(t, { name: name.trim() })
}

const deleteTag = (t) =>
  confirm(`Delete tag "${t.name}"? It is removed from every item; the items stay.`) &&
  run(() => api(`/tags/${t.id}`, { method: 'DELETE' }))

const addCategory = () =>
  run(async () => {
    await api('/categories', { method: 'POST', body: { name: cat.name } })
    cat.name = ''
  })

const deleteCategory = (c) =>
  confirm(`Delete category "${c.name}"? Items keep existing, uncategorized.`) &&
  run(() => api(`/categories/${c.id}`, { method: 'DELETE' }))

const onCategorySaved = () => {
  editingCat.value = null
  run(async () => {})
}

// Leaving Edit mode closes the edit dialog.
watch(editMode, (on) => {
  if (!on) editingCat.value = null
})

onMounted(reloadRefData)
</script>

<template>
  <p v-if="error" class="error">{{ error }}</p>
  <p v-if="!editMode" class="muted small">Switch on Edit mode in the top bar to change tags and categories.</p>
  <p class="muted small">Folders for where things live are on the <RouterLink to="/browse">Browse</RouterLink> page.</p>
  <div class="two-col">
    <section class="card">
      <h2>Tags</h2>
      <p class="muted small">Items with a tag marked “Can be checked out” get Check out / Check in buttons.</p>
      <form v-if="editMode" class="inline" @submit.prevent="addTag">
        <input v-model="tag.name" placeholder="Name (e.g. Tool, Consumable)" required maxlength="64" />
        <select v-model="tag.color" aria-label="Colour">
          <option v-for="c in COLORS" :key="c" :value="c">{{ c }}</option>
        </select>
        <label class="check"><input v-model="tag.checkoutable" type="checkbox" /> Can be checked out</label>
        <button type="submit">Add</button>
      </form>
      <ul class="list">
        <li v-for="t in tags" :key="t.id" class="tag-row">
          <span><TagChips :tags="[t]" /><span v-if="t.checkoutable" class="muted small">can be checked out</span></span>
          <span v-if="editMode" class="tag-actions">
            <select :value="t.color" aria-label="Colour" @change="patchTag(t, { color: $event.target.value })">
              <option v-for="c in COLORS" :key="c" :value="c">{{ c }}</option>
            </select>
            <label class="check">
              <input type="checkbox" :checked="t.checkoutable" @change="patchTag(t, { checkoutable: $event.target.checked })" />
              Check-out
            </label>
            <button class="link" @click="renameTag(t)">Rename</button>
            <button class="link danger" @click="deleteTag(t)">Delete</button>
          </span>
        </li>
      </ul>
    </section>

    <section class="card">
      <h2>Categories</h2>
      <p class="muted small">Give a category fields, like resistance or package, to fill in on every item in it.</p>
      <form v-if="editMode" class="inline" @submit.prevent="addCategory">
        <input v-model="cat.name" placeholder="Name (e.g. Hole saws)" required maxlength="128" />
        <button type="submit">Add</button>
      </form>
      <ul class="list">
        <li v-for="c in categories" :key="c.id">
          <span>
            {{ c.name }}
            <span class="muted small">{{ fieldNames(c.attribute_schema).join(', ') }}</span>
          </span>
          <span v-if="editMode" class="tag-actions">
            <button class="link" @click="editingCat = c">Edit</button>
            <button class="link danger" @click="deleteCategory(c)">Delete</button>
          </span>
        </li>
      </ul>
    </section>
  </div>
  <CategoryEditor v-if="editingCat" :category="editingCat" @saved="onCategorySaved" @close="editingCat = null" />
</template>

<style scoped>
.check { display: flex; align-items: center; gap: 0.35rem; grid-template-columns: none; }
.check input { padding: 0; }
.tag-row { flex-wrap: wrap; gap: 0.4rem; align-items: center; }
.tag-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem; }
.tag-actions select { padding: 0.15rem 0.3rem; }
</style>
