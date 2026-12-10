import { createApp, h } from 'vue'
import type { App } from 'vue'
import type { BlockAPI } from '@editorjs/editorjs'
import { MessageSquareWarning } from 'lucide-vue-next'
import CalloutBlock from '@/components/CalloutBlock.vue'
import { registerDirectives } from '@/directives'
import { mountBlock } from '@/utils/blockMount'
import translationPlugin from '../translation'

// The block's data contract — what the editor-side sanitizeEditorJs
// (utils/index.js) agrees on; the text takes the default string pass there,
// like every other block's text fields.
type CalloutBlockData = {
	variant?: CalloutVariant
	text?: string
}

export type CalloutVariant = 'info' | 'tip' | 'warning' | 'danger'

export const CALLOUT_VARIANTS: readonly CalloutVariant[] = [
	'info',
	'tip',
	'warning',
	'danger',
]

// Anything outside the four presets — an empty one, a typo, a hand-edited
// payload — is the plain info callout. save(), sanitizeEditorJs and the view
// all funnel through this so the stored data stays inside the contract.
export const normalizeCalloutVariant = (
	variant: unknown
): CalloutVariant =>
	CALLOUT_VARIANTS.includes(variant as CalloutVariant)
		? (variant as CalloutVariant)
		: 'info'

const VARIANT_LABELS: Record<CalloutVariant, string> = {
	info: __('Info'),
	tip: __('Tip'),
	warning: __('Warning'),
	danger: __('Danger'),
}

// The `callout` EditorJS block: a tinted aside with a variant accent and one
// inline-markdown sentence. The learner's read-only render is the styled box
// (CalloutBlock). Modelled on the svgBlock tool (utils/svgBlock.ts), with the
// variant picker following the document block's select (utils/protectedDocument.ts).
export class Callout {
	data: CalloutBlockData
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
		data: CalloutBlockData
		readOnly: boolean
		block?: BlockAPI
	}) {
		this.data = data ?? {}
		this.readOnly = readOnly
		this.block = block
	}

	static get toolbox() {
		const app = createApp({
			render: () => h(MessageSquareWarning, { size: 18, strokeWidth: 1.5 }),
		})
		registerDirectives(app)

		const div = document.createElement('div')
		app.mount(div)

		return {
			title: __('Callout'),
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

	// Learner view: the styled aside, mounted as its own app the way every
	// EditorJS block that carries a Vue component is.
	renderView(): void {
		this.previewApp = mountBlock(this.wrapper, CalloutBlock, {
			variant: this.data.variant,
			text: this.data.text,
		})
	}

	// Instructor edit view: pick a variant, write the note, and a small preview
	// so the author sees the aside as it will read. The form reports real
	// changes through dispatchChange, so EditorJS need not watch its DOM.
	renderConfig(): void {
		const box = document.createElement('div')
		box.className = 'rounded-6 bg-surface-gray-2 p-3'
		box.dataset.mutationFree = 'true'

		box.append(this.makeVariantSelect())
		box.append(this.makeTextfield())

		this.previewHolder = document.createElement('div')
		this.refreshPreview()
		box.append(this.previewHolder)

		this.wrapper.append(box)
	}

	// The variant is a fixed set, so a select like the document block's kind
	// picker, not a free field.
	private makeVariantSelect(): HTMLElement {
		const row = document.createElement('label')
		row.className =
			'not-prose mt-2 flex flex-col gap-1 text-p-sm text-ink-gray-7'
		const caption = document.createElement('span')
		caption.textContent = __('Variant')
		const select = document.createElement('select')
		select.className =
			'rounded-5 border-0 bg-surface-gray-1 px-2 py-1 text-p-base text-ink-gray-9 outline-none'
		const current = normalizeCalloutVariant(this.data.variant)
		for (const variant of CALLOUT_VARIANTS) {
			const option = document.createElement('option')
			option.value = variant
			option.textContent = VARIANT_LABELS[variant]
			option.selected = variant === current
			select.append(option)
		}
		select.addEventListener('change', () => {
			this.data.variant = normalizeCalloutVariant(select.value)
			this.block?.dispatchChange()
			this.refreshPreview()
		})
		// EditorJS must not read typing in the config form as block shortcuts.
		select.addEventListener('keydown', (event) => event.stopPropagation())
		row.append(caption, select)
		return row
	}

	private makeTextfield(): HTMLElement {
		const row = document.createElement('label')
		row.className =
			'not-prose mt-2 flex flex-col gap-1 text-p-sm text-ink-gray-7'
		const caption = document.createElement('span')
		caption.textContent = __('Text')
		const input = document.createElement('input')
		input.type = 'text'
		input.value = this.data.text ?? ''
		input.className =
			'rounded-5 border-0 bg-surface-gray-1 px-2 py-1 text-p-base text-ink-gray-9 outline-none'
		input.addEventListener('input', () => {
			this.data.text = input.value.trim() || undefined
			this.block?.dispatchChange()
			this.refreshPreview()
		})
		// EditorJS must not read typing in the config form as block shortcuts.
		input.addEventListener('keydown', (event) => event.stopPropagation())
		row.append(caption, input)
		return row
	}

	// Re-mount the preview so it follows the variant and the text as the
	// author edits.
	private refreshPreview(): void {
		if (!this.previewHolder) return
		this.previewApp?.unmount()
		this.previewApp = mountBlock(this.previewHolder, CalloutBlock, {
			variant: this.data.variant,
			text: this.data.text,
		})
	}

	// Tear down the preview when EditorJS removes the block so the app does
	// not outlive the lesson view.
	destroy(): void {
		this.previewApp?.unmount()
		this.previewApp = null
	}

	validate(savedData: CalloutBlockData): boolean {
		return Boolean(savedData.text)
	}

	save(): CalloutBlockData {
		const data: CalloutBlockData = {
			variant: normalizeCalloutVariant(this.data.variant),
		}
		if (this.data.text) data.text = this.data.text
		return data
	}
}
