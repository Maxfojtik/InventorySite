<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { login } from '../auth.js'

const route = useRoute()
const router = useRouter()
const username = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)

async function submit() {
  error.value = ''
  busy.value = true
  try {
    await login(username.value, password.value)
    const n = route.query.next
    const next = typeof n === 'string' && n.startsWith('/') && !n.startsWith('//') ? n : '/'
    router.replace(next)
  } catch (e) {
    error.value = e.status === 401 ? e.message : `Login failed (${e.status ?? 'network error'})`
  } finally {
    password.value = ''
    busy.value = false
  }
}
</script>

<template>
  <form class="card login" @submit.prevent="submit">
    <h1>Inventory</h1>
    <label>
      Username
      <input v-model="username" autocomplete="username" autofocus required />
    </label>
    <label>
      Password
      <input v-model="password" type="password" autocomplete="current-password" required />
    </label>
    <p v-if="error" class="error">{{ error }}</p>
    <button type="submit" :disabled="busy">{{ busy ? 'Signing in…' : 'Sign in' }}</button>
  </form>
</template>
