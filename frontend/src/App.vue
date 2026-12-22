<script setup>
import { watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { auth, logout } from './auth.js'
import { outCount, refreshOutCount } from './checkouts.js'
import { editMode } from './editmode.js'
import InstallBanner from './components/InstallBanner.vue'

const router = useRouter()
const route = useRoute()

// Top-bar "Out" count: load once logged in.
watch(
  () => auth.user?.id,
  (id) => (id ? refreshOutCount() : (outCount.value = 0)),
  { immediate: true },
)

async function doLogout() {
  editMode.value = false
  await logout()
  router.push({ name: 'login' })
}
</script>

<template>
  <header v-if="auth.user" class="topbar" :class="{ editing: editMode }">
    <strong class="brand">Inventory</strong>
    <nav>
      <RouterLink to="/">Items</RouterLink>
      <RouterLink to="/browse" :class="{ 'router-link-exact-active': route.name === 'browse' }">Browse</RouterLink>
      <RouterLink to="/out">Out<span v-if="outCount" class="badge">{{ outCount }}</span></RouterLink>
      <RouterLink to="/intake">Intake</RouterLink>
      <RouterLink to="/locations">Tags &amp; categories</RouterLink>
      <RouterLink to="/settings">Settings</RouterLink>
    </nav>
    <span class="spacer" />
    <button
      class="mode-toggle"
      :class="{ on: editMode }"
      :aria-pressed="editMode"
      :title="editMode ? 'Changes allowed. Click to go back to view mode.' : 'View only. Click to allow changes.'"
      @click="editMode = !editMode"
    >
      {{ editMode ? 'Editing' : 'View mode' }}
    </button>
    <span class="muted">{{ auth.user.username }}</span>
    <button class="link" @click="doLogout">Log out</button>
  </header>
  <main>
    <!-- Items stays alive so going back from an item keeps the search and place in the list. -->
    <RouterView v-slot="{ Component }">
      <KeepAlive :key="auth.user?.id" include="ItemsView">
        <component :is="Component" />
      </KeepAlive>
    </RouterView>
  </main>
  <InstallBanner v-if="auth.user" />
</template>
