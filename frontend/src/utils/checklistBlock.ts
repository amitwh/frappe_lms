import { createApp, h } from 'vue'
import type { App } from 'vue'
import type { BlockAPI } from '@editorjs/editorjs'
import { ListChecks } from 'lucide-vue-next'
import ChecklistBlock from '@/components/ChecklistBlock.vue'
import { registerDirectives } from '@/directives'
import { mountBlock } from '@/utils/blockMount'

type ChecklistItem = {
	text?: string
	checked?: boolean
}

// The block's data contract — what save() and the editor-side sanitizeEditorJs
// (utils/index.js) agree on.
type ChecklistBlockData = {
	items?: ChecklistItem[]
}

// The `checklist` EditorJS block: a list of checkable items. The learner's
// read-only render is ChecklistBlock; the edit form is plain DOM in the same
// shape as Callout's (utils/calloutBlock.ts).
export class Checklist {
	data: ChecklistBlockData
	readOnly: boolean
	block?: BlockAPI
	wrapper!: HTMLDivElement
	previewApp: App | null = null

	constructor({
		data,
		readOnly,
		block,
	}: {
		data: ChecklistBlockData
		readOnly: boolean
		block?: BlockAPI
	}) {
		this.data = data ?? {}
		this.readOnly = readOnly
		this.block = block
	}

	static get toolbox() {
		const app = createApp({
			render: () => h(ListChecks, { size: 18, strokeWidth: 1.5 }),
		})
		registerDirectives(app)

		const div = document.createElement('div')
		app.mount(div)

		return {
			title: __('Checklist'),
			icon: div.innerHTML,
		}
	}

	static get isReadOnlySupported() {
		return true
	}

	render(): HTMLDivElement {
		this.wrapper = document.createElement('div')
		this.wrapper.className = 'not-prose my-5'
		if (this.readOnly) {
			this.renderView()
		} else {
			this.renderConfig()
		}
		return this.wrapper
	}

	renderView(): void {
		this.previewApp = mountBlock(this.wrapper, ChecklistBlock, {
			items: this.data.items,
		})
	}

	renderConfig(): void {
		const box = document.createElement('div')
		box.className = 'rounded-6 bg-surface-gray-2 p-3'
		box.dataset.mutationFree = 'true'

		const rawItems = Array.isArray(this.data.items) ? this.data.items : []
		const items: ChecklistItem[] = rawItems
			.filter((item) => Boolean(item) && typeof item === 'object')
			.map((item) => ({
				text: typeof item.text === 'string' ? item.text : '',
				checked: Boolean(item.checked),
			}))
		if (!items.length) items.push({ text: '', checked: false })
		this.data.items = items

		const list = document.createElement('div')
		list.className = 'flex flex-col gap-2'
		for (const item of items) {
			list.append(this.makeItemRow(item, items))
		}

		const addButton = document.createElement('button')
		addButton.type = 'button'
		addButton.className =
			'not-prose mt-2 rounded-5 bg-surface-gray-1 px-2 py-1 text-p-sm text-ink-gray-8'
		addButton.textContent = __('Add item')
		addButton.addEventListener('keydown', (event) => event.stopPropagation())
		addButton.addEventListener('click', () => {
			const item: ChecklistItem = { text: '', checked: false }
			items.push(item)
			const row = this.makeItemRow(item, items)
			list.append(row)
			this.block?.dispatchChange()
			row.querySelector<HTMLInputElement>('input[type="text"]')?.focus()
		})

		box.append(list, addButton)
		this.wrapper.append(box)
	}

	private makeItemRow(
		item: ChecklistItem,
		items: ChecklistItem[]
	): HTMLElement {
		const row = document.createElement('div')
		row.className = 'flex items-center gap-2'

		const checkbox = document.createElement('input')
		checkbox.type = 'checkbox'
		checkbox.className = 'size-4 shrink-0'
		checkbox.checked = Boolean(item.checked)
		checkbox.setAttribute('aria-label', __('Checked'))
		checkbox.addEventListener('keydown', (event) => event.stopPropagation())
		checkbox.addEventListener('change', () => {
			item.checked = checkbox.checked
			this.block?.dispatchChange()
		})

		const input = document.createElement('input')
		input.type = 'text'
		input.value = item.text ?? ''
		input.className =
			'min-w-0 flex-1 rounded-5 border-0 bg-surface-gray-1 px-2 py-1 text-p-base text-ink-gray-9 outline-none'
		input.setAttribute('aria-label', __('Item text'))
		input.addEventListener('keydown', (event) => event.stopPropagation())
		input.addEventListener('input', () => {
			item.text = input.value
			this.block?.dispatchChange()
		})

		const removeButton = document.createElement('button')
		removeButton.type = 'button'
		removeButton.className = 'rounded-5 px-2 py-1 text-p-sm text-ink-gray-7'
		removeButton.textContent = __('Remove')
		removeButton.setAttribute('aria-label', __('Remove item'))
		removeButton.addEventListener('keydown', (event) => event.stopPropagation())
		removeButton.addEventListener('click', () => {
			const index = items.indexOf(item)
			if (index >= 0) items.splice(index, 1)
			row.remove()
			this.block?.dispatchChange()
		})

		row.append(checkbox, input, removeButton)
		return row
	}

	destroy(): void {
		this.previewApp?.unmount()
		this.previewApp = null
	}

	validate(savedData: ChecklistBlockData): boolean {
		const items = savedData?.items
		return (
			Array.isArray(items) &&
			items.some(
				(item) =>
					Boolean(item) &&
					typeof item.text === 'string' &&
					item.text.trim().length > 0
			)
		)
	}

	save(): ChecklistBlockData {
		const items = (Array.isArray(this.data.items) ? this.data.items : [])
			.map((item) => ({
				text: (item?.text ?? '').trim(),
				checked: Boolean(item?.checked),
			}))
			.filter((item) => item.text)
		return { items }
	}
}
