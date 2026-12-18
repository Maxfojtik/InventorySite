import { ref } from 'vue'

// View mode by default: nothing on the page can change data until Edit mode
// is switched on in the top bar. Not saved, so every page load starts safe.
export const editMode = ref(false)
