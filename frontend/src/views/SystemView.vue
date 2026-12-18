<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../api.js'

const info = ref(null)
const error = ref('')
const checking = ref(false)
// idle | requested | running | restarting | done | failed | stuck
const phase = ref('idle')
let prevAt = null // last_run.at before this update; a new value means a new run finished
let requestedAt = 0
let timer = null

const short = (sha) => sha?.slice(0, 7)
const busy = computed(() => ['requested', 'running', 'restarting'].includes(phase.value))
const lastRun = computed(() => info.value?.last_run)

async function load(check = false) {
  checking.value = check
  error.value = ''
  try {
    info.value = await api('/system/update', { params: { check } })
    // Opened the page mid-update: follow it.
    if (info.value.last_run?.state === 'running' && !busy.value) startPolling('running')
  } catch (e) {
    error.value = e.message
  } finally {
    checking.value = false
  }
}

async function update() {
  if (!confirm('Pull the latest code from GitHub and restart the site? It will be down for a few seconds.')) return
  error.value = ''
  try {
    await api('/system/update', { method: 'POST' })
  } catch (e) {
    error.value = e.message
    return
  }
  startPolling('requested')
}

function startPolling(initial) {
  phase.value = initial
  prevAt = info.value?.last_run?.at ?? null
  requestedAt = Date.now()
  clearInterval(timer)
  timer = setInterval(poll, 2000)
}

async function poll() {
  let data
  try {
    data = await api('/system/update')
  } catch {
    // nginx answers 502 while the API is stopped for migrations / restart
    if (phase.value === 'running') phase.value = 'restarting'
    return
  }
  info.value = data
  const run = data.last_run
  if (run?.state === 'running') {
    if (phase.value === 'requested') phase.value = 'running'
    return
  }
  if (!run?.at || run.at === prevAt) {
    // systemd hasn't picked the request up yet
    if (phase.value === 'requested' && Date.now() - requestedAt > 30000) {
      clearInterval(timer)
      phase.value = 'stuck'
    }
    return
  }
  clearInterval(timer)
  if (run.state === 'success') {
    phase.value = 'done'
    setTimeout(() => window.location.reload(), 1500) // load the new frontend
  } else {
    phase.value = 'failed'
  }
}

onMounted(() => load(true))
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <section class="card">
    <h2>Update</h2>
    <p v-if="error" class="error">{{ error }}</p>
    <template v-if="info">
      <p v-if="!info.enabled" class="muted">
        Self-update isn't set up on this server. Run <code>inventory-update</code> once in the container to install it.
      </p>
      <dl class="kv">
        <dt>Branch</dt>
        <dd>{{ info.branch ?? '—' }}</dd>
        <dt>Running</dt>
        <dd>
          <template v-if="info.current">
            <code>{{ short(info.current.commit) }}</code> {{ info.current.subject }}
            <span class="muted small">({{ new Date(info.current.date).toLocaleString() }})</span>
          </template>
          <template v-else>—</template>
        </dd>
        <dt>On GitHub</dt>
        <dd>
          <template v-if="checking">checking…</template>
          <template v-else-if="info.latest">
            <code>{{ short(info.latest.commit) }}</code>
            <strong v-if="info.update_available"> update available</strong>
            <span v-else class="muted"> up to date</span>
          </template>
          <template v-else>
            <span class="muted">unknown</span>
          </template>
          <button class="link small" :disabled="checking || busy" @click="load(true)">Check again</button>
        </dd>
      </dl>

      <div class="update-actions">
        <button :disabled="!info.enabled || busy" @click="update">
          {{ busy ? 'Updating…' : info.update_available ? 'Update now' : 'Update / redeploy' }}
        </button>
        <span v-if="phase === 'requested'" class="muted">Waiting for the updater to start…</span>
        <span v-else-if="phase === 'running'" class="muted">Pulling, installing and building. This takes a minute or two.</span>
        <span v-else-if="phase === 'restarting'" class="muted">Restarting the API…</span>
        <span v-else-if="phase === 'done'">Updated. Reloading…</span>
        <span v-else-if="phase === 'failed'" class="error">Update failed ({{ lastRun?.state }}). See the log below.</span>
        <span v-else-if="phase === 'stuck'" class="error">
          The updater didn't start. Check <code>systemctl status inventory-update.path</code> in the container.
        </span>
      </div>

      <template v-if="lastRun?.state">
        <h3 class="small muted">
          Last update: {{ lastRun.state }}
          <template v-if="lastRun.at">at {{ new Date(lastRun.at).toLocaleString() }}</template>
        </h3>
        <pre v-if="lastRun.log" class="log">{{ lastRun.log }}</pre>
      </template>
    </template>
  </section>
</template>
