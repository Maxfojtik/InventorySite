// "Add to home screen" support.
//
// Chrome/Edge/Samsung Internet (Android and desktop) fire `beforeinstallprompt`,
// often before Vue has mounted, so we catch it here at import time and keep it
// until the user taps Install. iOS has no such event: there we can only show
// "Share > Add to Home Screen" instructions.
import { reactive } from 'vue'

const DISMISS_KEY = 'inventory-install-dismissed'
const SNOOZE_MS = 30 * 24 * 60 * 60 * 1000 // ask again after 30 days

let deferredPrompt = null

function isStandalone() {
  return window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true
}

function isIos() {
  const ua = window.navigator.userAgent
  // iPadOS reports itself as a Mac; the touch points give it away.
  return /iPhone|iPad|iPod/.test(ua) || (window.navigator.platform === 'MacIntel' && window.navigator.maxTouchPoints > 1)
}

function recentlyDismissed() {
  const at = Number(localStorage.getItem(DISMISS_KEY) || 0)
  return Date.now() - at < SNOOZE_MS
}

export const install = reactive({
  canPrompt: false, // a native install prompt is ready
  ios: !isStandalone() && isIos(),
  installed: isStandalone(),
  dismissed: recentlyDismissed(),
  get showBanner() {
    return !this.installed && !this.dismissed && (this.canPrompt || this.ios)
  },
})

window.addEventListener('beforeinstallprompt', (event) => {
  event.preventDefault() // show our own banner instead of the browser mini-infobar
  deferredPrompt = event
  install.canPrompt = true
})

window.addEventListener('appinstalled', () => {
  deferredPrompt = null
  install.canPrompt = false
  install.installed = true
})

export async function promptInstall() {
  if (!deferredPrompt) return
  deferredPrompt.prompt()
  const { outcome } = await deferredPrompt.userChoice
  deferredPrompt = null // a prompt can only be used once
  install.canPrompt = false
  if (outcome === 'accepted') install.installed = true
  else dismissInstall()
}

export function dismissInstall() {
  localStorage.setItem(DISMISS_KEY, String(Date.now()))
  install.dismissed = true
}

export function registerServiceWorker() {
  if (!('serviceWorker' in navigator) || !import.meta.env.PROD) return
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {})
  })
}
