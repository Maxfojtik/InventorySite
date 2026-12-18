// Thin fetch wrapper. The session lives in an HttpOnly cookie, so there is
// no token handling here. Every request sends X-Requested-With, which the
// backend's CSRF guard requires on POST/PATCH/PUT/DELETE.

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === 'string' ? detail : JSON.stringify(detail))
    this.status = status
    this.detail = detail
  }
}

let onUnauthorized = () => {}
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn
}

export async function api(path, { method = 'GET', body, params } = {}) {
  let url = `/api${path}`
  if (params) {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ''),
    )
    if ([...qs].length) url += `?${qs}`
  }

  // FormData (file uploads) goes as-is so the browser sets the multipart boundary.
  const isForm = body instanceof FormData
  const res = await fetch(url, {
    method,
    credentials: 'same-origin',
    headers: {
      'X-Requested-With': 'inventory',
      ...(body !== undefined && !isForm ? { 'Content-Type': 'application/json' } : {}),
    },
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
  })

  if (res.status === 204) return null
  const data = res.headers.get('content-type')?.includes('application/json') ? await res.json() : null

  if (!res.ok) {
    if (res.status === 401 && path !== '/auth/login') onUnauthorized()
    throw new ApiError(res.status, data?.detail ?? res.statusText)
  }
  return data
}
