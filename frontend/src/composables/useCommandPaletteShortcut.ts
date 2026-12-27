import { onMounted, onUnmounted } from 'vue'
import { useSettings } from '@/stores/settings'

/**
 * Ctrl/⌘+K opens and closes the command palette. Mounted once in App.vue so the
 * shortcut works on every layout, including the mobile one with no sidebar.
 */
export function useCommandPaletteShortcut(): void {
	const settingsStore = useSettings()

	const onKeyboardShortcut = (e: KeyboardEvent): void => {
		if (e.key.toLowerCase() !== 'k' || !(e.ctrlKey || e.metaKey) || e.repeat) {
			return
		}
		// The rich-text editor handles Ctrl+K itself. `target` is an Element only
		// when the key was pressed inside one; document/window have no classList.
		if (
			e.target instanceof Element &&
			e.target.classList.contains('ProseMirror')
		) {
			return
		}
		settingsStore.isCommandPaletteOpen = !settingsStore.isCommandPaletteOpen
		e.preventDefault()
	}

	onMounted(() => {
		window.addEventListener('keydown', onKeyboardShortcut)
	})

	onUnmounted(() => {
		window.removeEventListener('keydown', onKeyboardShortcut)
	})
}
