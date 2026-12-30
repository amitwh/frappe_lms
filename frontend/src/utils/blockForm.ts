/** Small DOM pieces the block edit forms build themselves from. */
import { createApp, h, type Component } from 'vue'
import { registerDirectives } from '@/directives'

export const toolboxIcon = (icon: Component): string => {
	const holder = document.createElement('div')
	const app = createApp({
		render: () => h(icon, { size: 18, strokeWidth: 1.5 }),
	})
	registerDirectives(app)
	app.mount(holder)
	return holder.innerHTML
}

export const formBox = (): HTMLDivElement => {
	const box = document.createElement('div')
	box.className = 'rounded-6 bg-surface-gray-2 p-3'
	box.dataset.mutationFree = 'true'
	return box
}

export const formButton = (label: string, run: () => void) => {
	const button = document.createElement('button')
	button.type = 'button'
	button.className =
		'not-prose mt-2 rounded-5 bg-surface-gray-1 px-2 py-1 text-p-sm text-ink-gray-8'
	button.textContent = label
	button.addEventListener('keydown', (event) => event.stopPropagation())
	button.addEventListener('click', run)
	return button
}

export const formInput = (
	label: string,
	value: string,
	onInput: (value: string) => void,
	type = 'text',
): HTMLElement => {
	const row = document.createElement('label')
	row.className = 'not-prose mt-2 flex flex-col gap-1 text-p-sm text-ink-gray-7'
	const caption = document.createElement('span')
	caption.textContent = label
	const input = document.createElement('input')
	input.type = type
	input.value = value
	input.className =
		'rounded-5 border-0 bg-surface-gray-1 px-2 py-1 text-p-base text-ink-gray-9 outline-none'
	// EditorJS must not read typing in the config form as block shortcuts.
	input.addEventListener('keydown', (event) => event.stopPropagation())
	input.addEventListener('paste', (event) => event.stopPropagation())
	input.addEventListener('input', () => onInput(input.value))
	row.append(caption, input)
	return row
}
