<script setup>
import { onMounted, reactive, ref } from 'vue'
import { api } from '../api.js'
import UpdatePanel from '../components/UpdatePanel.vue'

// Claude setup for the Intake page. The API key is write-only: the server
// only ever tells us whether one is set and its last 4 characters.
const claude = ref(null)
const form = reactive({ api_key: '', model: '', effort: '', style_examples: 30 })
const saving = ref(false)
const testing = ref(false)
const error = ref('')
const message = ref('')
const testResult = ref(null)

function fill(data) {
  claude.value = data
  Object.assign(form, { api_key: '', model: data.model, effort: data.effort, style_examples: data.style_examples })
}

async function save({ clearKey = false } = {}) {
  error.value = ''
  message.value = ''
  testResult.value = null
  saving.value = true
  try {
    const key = form.api_key.trim()
    fill(
      await api('/settings/claude', {
        method: 'PUT',
        body: {
          api_key: !clearKey && key ? key : null,
          clear_key: clearKey,
          model: form.model,
          effort: form.effort,
          style_examples: Number(form.style_examples),
        },
      }),
    )
    message.value = clearKey ? 'Key removed.' : 'Saved.'
    if (!clearKey && key) await test()
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

function removeKey() {
  if (confirm('Remove the saved Claude API key? The Intake page will stop filling in fields.')) save({ clearKey: true })
}

async function test() {
  testing.value = true
  testResult.value = null
  try {
    testResult.value = await api('/settings/claude/test', { method: 'POST' })
  } catch (e) {
    testResult.value = { ok: false, message: e.message }
  } finally {
    testing.value = false
  }
}

onMounted(async () => {
  try {
    fill(await api('/settings/claude'))
  } catch (e) {
    error.value = e.message
  }
})
</script>

<template>
  <section class="card">
    <h2>Claude</h2>
    <p class="muted small">Used by the Intake page to fill in items from photos.</p>
    <p v-if="error" class="error">{{ error }}</p>

    <form v-if="claude" class="settings" autocomplete="off" @submit.prevent="save()">
      <div class="key-status">
        <template v-if="claude.key_set">
          API key set <code>{{ claude.key_hint }}</code>
          <span v-if="claude.key_source === 'env'" class="muted small">(from the server's env file)</span>
          <button v-if="claude.key_source === 'settings'" type="button" class="link danger small" :disabled="saving" @click="removeKey">
            Remove
          </button>
        </template>
        <span v-else>No API key yet. Create one at console.anthropic.com, then paste it below.</span>
      </div>

      <label>
        {{ claude.key_set ? 'Replace API key' : 'API key' }}
        <input
          v-model="form.api_key"
          type="password"
          placeholder="sk-ant-…"
          maxlength="512"
          autocomplete="off"
          spellcheck="false"
        />
      </label>

      <label>
        Model
        <select v-model="form.model">
          <option v-for="(label, id) in claude.models" :key="id" :value="id">{{ label }}</option>
        </select>
      </label>

      <label>
        Effort <span class="muted small">(higher reads photos more carefully but is slower)</span>
        <select v-model="form.effort">
          <option v-for="e in claude.efforts" :key="e" :value="e">{{ e }}</option>
        </select>
      </label>

      <label>
        Style examples <span class="muted small">(recent items Claude copies the writing style from)</span>
        <input v-model="form.style_examples" type="number" min="0" max="200" required />
      </label>

      <div class="actions">
        <button type="submit" :disabled="saving">{{ saving ? 'Saving…' : 'Save' }}</button>
        <button type="button" class="link" :disabled="testing || !claude.key_set" @click="test">
          {{ testing ? 'Testing…' : 'Test connection' }}
        </button>
        <span v-if="message" class="muted">{{ message }}</span>
      </div>
      <p v-if="testResult" :class="testResult.ok ? 'ok' : 'error'">{{ testResult.message }}</p>
    </form>
  </section>

  <UpdatePanel />
</template>

<style scoped>
.settings { display: grid; gap: 0.75rem; max-width: 34rem; }
.key-status { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.5rem; }
.actions { display: flex; flex-wrap: wrap; align-items: center; gap: 1rem; }
.ok { color: var(--accent); margin: 0; }
</style>
