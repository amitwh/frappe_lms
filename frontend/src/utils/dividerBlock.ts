import { createApp, h } from 'vue'
import type { App } from 'vue'
import type { BlockAPI } from '@editorjs/editorjs'
import { SeparatorHorizontal } from 'lucide-vue-next'
import DividerBlock from '@/components/DividerBlock.vue'
import { registerDirectives } from '@/directives'
import { mountBlock } from '@/utils/blockMount'

export type DividerStyle = 'solid' | 'dashed' | 'dotted'

type DividerBlockData = {
	style?: DividerStyle
}

export const DIVIDER_STYLES: readonly DividerStyle[] = [
	'solid',
	'dashed',
	'dotted',
]

// Anything outside the three presets — a missing value, a typo, a hand-edited
// payload — is the plain solid rule. save(), sanitizeEditorJs and the view all
// funnel through this so the stored data stays inside the contract.
export const normalizeDividerStyle = (style: unknown): DividerStyle =>
	DIVIDER_STYLES.includes(style as DividerStyle)
		? (style as DividerStyle)
		: 'solid'

const STYLE_LABELS: Record<DividerStyle, string> = {
	solid: __('Solid'),
	dashed: __('Dashed'),
	dotted: __('Dotted'),
}

// The `divider` EditorJS block: a horizontal rule in one of three line styles.
// The learner's read-only render is DividerBlock; the edit form follows
// Callout's (utils/calloutBlock.ts).
export class Divider {
	data: DividerBlockData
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
		data: DividerBlockData
		readOnly: boolean
		block?: BlockAPI
	}) {
		this.data = data ?? {}
		this.readOnly = readOnly
		this.block = block
	}

	static get toolbox() {
		const app = createApp({
			render: () => h(SeparatorHorizontal, { size: 18, strokeWidth: 1.5 }),
		})
		registerDirectives(app)

		const div = document.createElement('div')
		app.mount(div)

		return {
			title: __('Divider'),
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
		this.previewApp = mountBlock(this.wrapper, DividerBlock, {
			style: normalizeDividerStyle(this.data.style),
		})
	}

	renderConfig(): void {
		const box = document.createElement('div')
		box.className = 'rounded-6 bg-surface-gray-2 p-3'
		box.dataset.mutationFree = 'true'

		box.append(this.makeStyleSelect())

		this.previewHolder = document.createElement('div')
		this.refreshPreview()
		box.append(this.previewHolder)

		this.wrapper.append(box)
	}

	private makeStyleSelect(): HTMLElement {
		const row = document.createElement('label')
		row.className =
			'not-prose mt-2 flex flex-col gap-1 text-p-sm text-ink-gray-7'
		const caption = document.createElement('span')
		caption.textContent = __('Style')
		const select = document.createElement('select')
		select.className =
			'rounded-5 border-0 bg-surface-gray-1 px-2 py-1 text-p-base text-ink-gray-9 outline-none'
		const current = normalizeDividerStyle(this.data.style)
		for (const style of DIVIDER_STYLES) {
			const option = document.createElement('option')
			option.value = style
			option.textContent = STYLE_LABELS[style]
			option.selected = style === current
			select.append(option)
		}
		select.addEventListener('change', () => {
			this.data.style = normalizeDividerStyle(select.value)
			this.block?.dispatchChange()
			this.refreshPreview()
		})
		// EditorJS must not read the form as block shortcuts.
		select.addEventListener('keydown', (event) => event.stopPropagation())
		row.append(caption, select)
		return row
	}

	private refreshPreview(): void {
		if (!this.previewHolder) return
		this.previewApp?.unmount()
		this.previewApp = mountBlock(this.previewHolder, DividerBlock, {
			style: normalizeDividerStyle(this.data.style),
		})
	}

	destroy(): void {
		this.previewApp?.unmount()
		this.previewApp = null
	}

	validate(): boolean {
		return true
	}

	save(): DividerBlockData {
		return { style: normalizeDividerStyle(this.data.style) }
	}
}
