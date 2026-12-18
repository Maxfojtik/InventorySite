<script setup>
import { onMounted, reactive, ref } from 'vue'
import { api } from '../api.js'
import { editMode } from '../editmode.js'
import { useRefData } from '../refdata.js'

const { categories, locationPaths, sortedLocations, reloadRefData } = useRefData()
const error = ref('')
const loc = reactive({ name: '', parent_id: '', description: '' })
const cat = reactive({ name: '' })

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

const addLocation = () =>
  run(async () => {
    await api('/locations', {
      method: 'POST',
      body: { name: loc.name, parent_id: loc.parent_id || null, description: loc.description || null },
    })
    Object.assign(loc, { name: '', description: '' }) // keep parent selected for adding siblings
  })

const deleteLocation = (l) =>
  confirm(`Delete "${locationPaths.value.get(l.id)}"? Items there become unassigned.`) &&
  run(() => api(`/locations/${l.id}`, { method: 'DELETE' }))

const addCategory = () =>
  run(async () => {
    await api('/categories', { method: 'POST', body: { name: cat.name } })
    cat.name = ''
  })

const deleteCategory = (c) =>
  confirm(`Delete category "${c.name}"? Items keep existing, uncategorized.`) &&
  run(() => api(`/categories/${c.id}`, { method: 'DELETE' }))

onMounted(reloadRefData)
</script>

<template>
  <p v-if="error" class="error">{{ error }}</p>
  <p v-if="!editMode" class="muted small">Switch on Edit mode in the top bar to add or delete locations and categories.</p>
  <div class="two-col">
    <section class="card">
      <h2>Locations</h2>
      <form v-if="editMode" class="inline" @submit.prevent="addLocation">
        <input v-model="loc.name" placeholder="Name (e.g. Bin A1)" required maxlength="128" />
        <select v-model="loc.parent_id">
          <option value="">(top level)</option>
          <option v-for="l in sortedLocations" :key="l.id" :value="l.id">{{ locationPaths.get(l.id) }}</option>
        </select>
        <button type="submit">Add</button>
      </form>
      <ul class="list">
        <li v-for="l in sortedLocations" :key="l.id">
          <span>{{ locationPaths.get(l.id) }}</span>
          <button v-if="editMode" class="link danger" @click="deleteLocation(l)">Delete</button>
        </li>
      </ul>
    </section>

    <section class="card">
      <h2>Categories</h2>
      <form v-if="editMode" class="inline" @submit.prevent="addCategory">
        <input v-model="cat.name" placeholder="Name (e.g. Hole saws)" required maxlength="128" />
        <button type="submit">Add</button>
      </form>
      <ul class="list">
        <li v-for="c in categories" :key="c.id">
          <span>{{ c.name }}</span>
          <button v-if="editMode" class="link danger" @click="deleteCategory(c)">Delete</button>
        </li>
      </ul>
    </section>
  </div>
</template>
