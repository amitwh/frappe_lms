import { createApp, h } from 'vue'
import type { App } from 'vue'
import type { BlockAPI } from '@editorjs/editorjs'
import { SquareChevronDown } from 'lucide-vue-next'
import ToggleBlock from '@/components/ToggleBlock.vue'
import { registerDirectives } from '@/directives'
import { mountBlock } from '@/utils/blockMount'
import { makeRichField } from '@/utils/richField'

// The block's data contract — what save() and the editor-side sanitizeEditorJs
// (utils/index.js) agree on. Both fields take the default string pass.
type ToggleBlockData = {
	summary?: string
	content?: string
}

// The `toggle` EditorJS block: a collapsible FAQ/accordion. The learner's
// read-only render is ToggleBlock; the edit form follows Callout's
// (utils/calloutBlock.ts).
export class Toggle {
	data: ToggleBlockData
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
		data: ToggleBlockData
		readOnly: boolean
		block?: BlockAPI
	}) {
		this.data = data ?? {}
		this.readOnly = readOnly
		this.block = block
	}

	static get toolbox() {
		const app = createApp({
			render: () => h(SquareChevronDown, { size: 18, strokeWidth: 1.5 }),
		})
		registerDirectives(app)

		const div = document.createElement('div')
		app.mount(div)

		return {
			title: __('Toggle'),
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
		this.previewApp = mountBlock(this.wrapper, ToggleBlock, {
			summary: this.data.summary,
			content: this.data.content,
		})
	}

	renderConfig(): void {
		const box = document.createElement('div')
		box.className = 'rounded-6 bg-surface-gray-2 p-3'
		box.dataset.mutationFree = 'true'

		box.append(this.makeSummaryInput(), this.makeContentTextarea())

		this.previewHolder = document.createElement('div')
		this.refreshPreview()
		box.append(this.previewHolder)

		this.wrapper.append(box)
	}

	private makeSummaryInput(): HTMLElement {
		return this.makeField(__('Summary'), 'summary', false)
	}

	private makeContentTextarea(): HTMLElement {
		return this.makeField(__('Content'), 'content', true)
	}

	private makeField(
		label: string,
		key: 'summary' | 'content',
		multiline: boolean,
	): HTMLElement {
		const field = makeRichField({
			label,
			value: this.data[key],
			multiline,
			onInput: (value) => {
				this.data[key] = value || undefined
				this.block?.dispatchChange()
				this.refreshPreview()
			},
		})
		field.classList.add('mt-2')
		return field
	}

	private refreshPreview(): void {
		if (!this.previewHolder) return
		this.previewApp?.unmount()
		this.previewApp = mountBlock(this.previewHolder, ToggleBlock, {
			summary: this.data.summary,
			content: this.data.content,
		})
	}

	destroy(): void {
		this.previewApp?.unmount()
		this.previewApp = null
	}

	validate(savedData: ToggleBlockData): boolean {
		return Boolean(savedData?.summary?.trim())
	}

	save(): ToggleBlockData {
		const data: ToggleBlockData = {
			summary: (this.data.summary ?? '').trim(),
		}
		const content = (this.data.content ?? '').trim()
		if (content) data.content = content
		return data
	}
}
