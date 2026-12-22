import { createRouter, createWebHistory } from 'vue-router'
import { setUnauthorizedHandler } from './api.js'
import { auth, loadUser } from './auth.js'
import LoginView from './views/LoginView.vue'
import IntakeView from './views/IntakeView.vue'
import ItemsView from './views/ItemsView.vue'
import ItemView from './views/ItemView.vue'
import LabelsView from './views/LabelsView.vue'
import LocationsView from './views/LocationsView.vue'
import BrowseView from './views/BrowseView.vue'
import OutView from './views/OutView.vue'
import SettingsView from './views/SettingsView.vue'

const router = createRouter({
  history: createWebHistory(),
  // Going back returns to where you were in the list.
  scrollBehavior: (to, from, saved) => saved ?? (to.path === from.path ? undefined : { top: 0 }),
  routes: [
    { path: '/login', name: 'login', component: LoginView, meta: { public: true } },
    { path: '/', name: 'items', component: ItemsView },
    { path: '/items/:itemId(\\d+)', name: 'item', component: ItemView },
    { path: '/browse/:id?', name: 'browse', component: BrowseView },
    { path: '/labels', name: 'labels', component: LabelsView },
    { path: '/out', name: 'out', component: OutView },
    { path: '/intake', name: 'intake', component: IntakeView },
    { path: '/locations', name: 'locations', component: LocationsView },
    { path: '/settings', name: 'settings', component: SettingsView },
    { path: '/system', redirect: '/settings' },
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
