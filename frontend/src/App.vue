<script setup>
import { useRouter } from 'vue-router'
import { auth, logout } from './auth.js'
import { editMode } from './editmode.js'
import InstallBanner from './components/InstallBanner.vue'

const router = useRouter()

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
      <RouterLink to="/intake">Intake</RouterLink>
      <RouterLink to="/locations">Locations &amp; categories</RouterLink>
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
    <RouterView />
  </main>
  <InstallBanner v-if="auth.user" />
</template>
