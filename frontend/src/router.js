import { createRouter, createWebHistory } from 'vue-router'
import { setUnauthorizedHandler } from './api.js'
import { auth, loadUser } from './auth.js'
import LoginView from './views/LoginView.vue'
import IntakeView from './views/IntakeView.vue'
import ItemsView from './views/ItemsView.vue'
import LocationsView from './views/LocationsView.vue'
import SystemView from './views/SystemView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: LoginView, meta: { public: true } },
    { path: '/', name: 'items', component: ItemsView },
    { path: '/intake', name: 'intake', component: IntakeView },
    { path: '/locations', name: 'locations', component: LocationsView },
    { path: '/system', name: 'system', component: SystemView },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.beforeEach(async (to) => {
  if (!auth.checked) await loadUser()
  if (!to.meta.public && !auth.user) {
    return { name: 'login', query: to.fullPath !== '/' ? { next: to.fullPath } : {} }
  }
  if (to.name === 'login' && auth.user) return { name: 'items' }
})

// Session expired or revoked mid-use → back to login
setUnauthorizedHandler(() => {
  auth.user = null
  if (router.currentRoute.value.name !== 'login') {
    router.push({ name: 'login', query: { next: router.currentRoute.value.fullPath } })
  }
})

export default router
