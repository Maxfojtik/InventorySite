import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    // `npm run dev` → http://localhost:5173, API calls proxied to uvicorn.
    // Same-origin in dev and prod, so no CORS config is needed anywhere.
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
