<script setup>
import { useRouter } from 'vue-router'
import { auth, logout } from './auth.js'
import InstallBanner from './components/InstallBanner.vue'

const router = useRouter()

async function doLogout() {
  await logout()
  router.push({ name: 'login' })
}
</script>

<template>
  <header v-if="auth.user" class="topbar">
    <strong class="brand">Inventory</strong>
    <nav>
      <RouterLink to="/">Items</RouterLink>
      <RouterLink to="/intake">Intake</RouterLink>
      <RouterLink to="/locations">Locations &amp; categories</RouterLink>
      <RouterLink to="/system">Update</RouterLink>
    </nav>
    <span class="spacer" />
    <span class="muted">{{ auth.user.username }}</span>
    <button class="link" @click="doLogout">Log out</button>
  </header>
  <main>
    <RouterView />
  </main>
  <InstallBanner v-if="auth.user" />
</template>
