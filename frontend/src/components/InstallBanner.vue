<script setup>
import { install, promptInstall, dismissInstall } from '../install.js'
</script>

<template>
  <!-- keeps the end of the page scrollable above the fixed banner -->
  <div v-if="install.showBanner" class="install-spacer" aria-hidden="true" />
  <div v-if="install.showBanner" class="install-banner" role="dialog" aria-label="Add Inventory to your home screen">
    <img src="/icons/icon-192.png" alt="" width="40" height="40" />
    <div class="install-text">
      <strong>Add Inventory to your home screen</strong>
      <span v-if="install.canPrompt" class="muted">Opens full screen, like a regular app.</span>
      <span v-else class="muted">
        Tap <b>Share</b>
        <svg class="share-icon" viewBox="0 0 16 20" aria-label="Share icon"><path d="M8 1v12M4 5l4-4 4 4M3 9H1v10h14V9h-2" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>
        then <b>Add to Home Screen</b>.
      </span>
    </div>
    <div class="install-actions">
      <button class="link" @click="dismissInstall">Not now</button>
      <button v-if="install.canPrompt" @click="promptInstall">Install</button>
    </div>
  </div>
</template>
