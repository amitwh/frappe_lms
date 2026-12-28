import { createApp, h } from 'vue'
import type { App } from 'vue'
import type { BlockAPI } from '@editorjs/editorjs'
import { Quote as QuoteIcon } from 'lucide-vue-next'
import QuoteBlock from '@/components/QuoteBlock.vue'
import { registerDirectives } from '@/directives'
import { mountBlock } from '@/utils/blockMount'

// The block's data contract — what save() and the editor-side sanitizeEditorJs
// (utils/index.js) agree on. Both text fields take the default string pass.
type QuoteBlockData = {
	text?: string
	caption?: string
}

// The `quote` EditorJS block: a blockquote with an optional caption. The
// learner's read-only render is QuoteBlock; the edit form follows Callout's
// (utils/calloutBlock.ts).
export class Quote {
	data: QuoteBlockData
	readOnly: boolean
	block?: BlockAPI
	wrapper!: HTMLDivElement
	previewApp: App | null = null
	previewHolder: HTMLDivElement | null = null

	constructor({
		data,
		readOnly,
		block,
	}: {
		data: QuoteBlockData
		readOnly: boolean
		block?: BlockAPI
	}) {
		this.data = data ?? {}
		this.readOnly = readOnly
		this.block = block
	}

	static get toolbox() {
		const app = createApp({
			render: () => h(QuoteIcon, { size: 18, strokeWidth: 1.5 }),
		})
		registerDirectives(app)

		const div = document.createElement('div')
		app.mount(div)

		return {
			title: __('Quote'),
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
		this.previewApp = mountBlock(this.wrapper, QuoteBlock, {
			text: this.data.text,
			caption: this.data.caption,
		})
	}

	renderConfig(): void {
		const box = document.createElement('div')
		box.className = 'rounded-6 bg-surface-gray-2 p-3'
		box.dataset.mutationFree = 'true'

		box.append(this.makeTextarea(), this.makeCaptionInput())

		this.previewHolder = document.createElement('div')
		this.refreshPreview()
		box.append(this.previewHolder)

		this.wrapper.append(box)
	}

	private makeField(
		label: string,
		control: HTMLInputElement | HTMLTextAreaElement
	): HTMLElement {
		const row = document.createElement('label')
		row.className =
			'not-prose mt-2 flex flex-col gap-1 text-p-sm text-ink-gray-7'
		const caption = document.createElement('span')
		caption.textContent = label
		control.className =
			'rounded-5 border-0 bg-surface-gray-1 px-2 py-1 text-p-base text-ink-gray-9 outline-none'
		// EditorJS must not read typing in the config form as block shortcuts.
		control.addEventListener('keydown', (event) => event.stopPropagation())
		row.append(caption, control)
		return row
	}

	private makeTextarea(): HTMLElement {
		const textarea = document.createElement('textarea')
		textarea.rows = 3
		textarea.value = this.data.text ?? ''
		textarea.addEventListener('input', () => {
			this.data.text = textarea.value.trim() || undefined
			this.block?.dispatchChange()
			this.refreshPreview()
		})
		const field = this.makeField(__('Quote'), textarea)
		textarea.classList.add('resize-y')
		return field
	}

	private makeCaptionInput(): HTMLElement {
		const input = document.createElement('input')
		input.type = 'text'
		input.value = this.data.caption ?? ''
		input.addEventListener('input', () => {
			this.data.caption = input.value.trim() || undefined
			this.block?.dispatchChange()
			this.refreshPreview()
		})
		return this.makeField(__('Caption'), input)
	}

	private refreshPreview(): void {
		if (!this.previewHolder) return
		this.previewApp?.unmount()
		this.previewApp = mountBlock(this.previewHolder, QuoteBlock, {
			text: this.data.text,
			caption: this.data.caption,
		})
	}

	destroy(): void {
		this.previewApp?.unmount()
		this.previewApp = null
	}

	validate(savedData: QuoteBlockData): boolean {
		return Boolean(savedData?.text?.trim())
	}

	save(): QuoteBlockData {
		const data: QuoteBlockData = { text: (this.data.text ?? '').trim() }
		const caption = (this.data.caption ?? '').trim()
		if (caption) data.caption = caption
		return data
	}
}
