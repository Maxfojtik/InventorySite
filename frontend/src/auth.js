import { reactive } from 'vue'
import { api } from './api.js'

export const auth = reactive({
  user: null,
  checked: false, // true once we've asked the backend who we are
})

export async function loadUser() {
  try {
    auth.user = await api('/auth/me')
  } catch {
    auth.user = null
  }
  auth.checked = true
  return auth.user
}

export async function login(username, password) {
  auth.user = await api('/auth/login', { method: 'POST', body: { username, password } })
  auth.checked = true
}

export async function logout() {
  try {
    await api('/auth/logout', { method: 'POST' })
  } finally {
    auth.user = null
  }
}
