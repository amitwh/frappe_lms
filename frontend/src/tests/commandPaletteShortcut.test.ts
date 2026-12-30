/**
 * The Ctrl/⌘+K command palette shortcut.
 *
 * The handler lives in a composable mounted once by App.vue, not in the
 * sidebar: a phone has no sidebar, so the shortcut has to work without one.
 * Held Ctrl/⌘+K auto-repeats the keydown, which used to re-toggle the palette,
 * so a held shortcut opened it then closed it before key-up.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { mount, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

vi.mock('frappe-ui', () => ({
	createResource: () => ({
		data: null,
		loading: false,
		promise: Promise.resolve(),
		reload: vi.fn(() => Promise.resolve()),
		submit: vi.fn(),
	}),
}))

import { useSettings } from '@/stores/settings'
import { useCommandPaletteShortcut } from '@/composables/useCommandPaletteShortcut'

const Harness = defineComponent({
	setup() {
		useCommandPaletteShortcut()
		return () => h('div')
	},
})

function press(
	target: EventTarget = document.body,
	init: KeyboardEventInit = {},
) {
	const event = new KeyboardEvent('keydown', {
		key: 'k',
		ctrlKey: true,
		bubbles: true,
		cancelable: true,
		...init,
	})
	target.dispatchEvent(event)
	return event
}

let wrapper: VueWrapper | undefined

beforeEach(() => {
	setActivePinia(createPinia())
})

afterEach(() => {
	wrapper?.unmount()
	wrapper = undefined
})

function build() {
	wrapper = mount(Harness)
	return wrapper
}

describe('the command palette shortcut', () => {
	it('toggles the palette on Ctrl+K', () => {
		build()
		const settings = useSettings()

		const event = press()
		expect(settings.isCommandPaletteOpen).toBe(true)
		expect(event.defaultPrevented).toBe(true)

		press()
		expect(settings.isCommandPaletteOpen).toBe(false)
	})

	it('opens on Cmd+K', () => {
		build()
		const settings = useSettings()

		press(document.body, { ctrlKey: false, metaKey: true })

		expect(settings.isCommandPaletteOpen).toBe(true)
	})

	it('handles a target that is not an Element', () => {
		build()
		const settings = useSettings()

		press(document)

		expect(settings.isCommandPaletteOpen).toBe(true)
	})

	it('ignores an autorepeat keydown from a held Ctrl+K', () => {
		build()
		const settings = useSettings()

		press()
		press(document.body, { repeat: true })

		expect(settings.isCommandPaletteOpen).toBe(true)
	})

	it('ignores a keydown targeting a ProseMirror editor', () => {
		build()
		const settings = useSettings()
		const editor = document.createElement('div')
		editor.className = 'ProseMirror'
		document.body.appendChild(editor)

		const event = press(editor)

		expect(settings.isCommandPaletteOpen).toBe(false)
		expect(event.defaultPrevented).toBe(false)
		editor.remove()
	})

	it('removes the listener on unmount', () => {
		const mounted = build()
		const settings = useSettings()
		mounted.unmount()
		wrapper = undefined

		press()

		expect(settings.isCommandPaletteOpen).toBe(false)
	})
})
