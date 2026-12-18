import { api } from './api.js'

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
