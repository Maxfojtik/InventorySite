import { api } from './api.js'

// In-app viewfinder needs getUserMedia, which browsers only offer over HTTPS.
// Without it, callers fall back to <input type="file" capture="environment">,
// which opens the phone's own camera app.
export function cameraSupported() {
  return !!(window.isSecureContext && navigator.mediaDevices?.getUserMedia)
}

// Uploads files one at a time (phones send several large photos at once).
// Returns { added: [ImageOut], errors: ["name: reason"] }.
export async function uploadImages(itemId, files) {
  const added = []
  const errors = []
  for (const file of files) {
    const fd = new FormData()
    fd.append('file', file)
    try {
      added.push(await api(`/items/${itemId}/images`, { method: 'POST', body: fd }))
    } catch (e) {
      errors.push(`${file.name}: ${e.status === 413 ? 'file too large' : e.message}`)
    }
  }
  return { added, errors }
}
