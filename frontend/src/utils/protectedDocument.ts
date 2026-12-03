import { createApp, h } from 'vue'
import type { App } from 'vue'
import type { BlockAPI } from '@editorjs/editorjs'
import { FileLock2 } from 'lucide-vue-next'
import ProtectedFileViewer from '@/components/ProtectedFileViewer.vue'
import { registerDirectives } from '@/directives'
import { mountBlock } from '@/utils/blockMount'

type DocumentKind = 'pdf' | 'image' | 'office' | 'html'

type ProtectedDocumentData = {
	asset?: string
	kind?: DocumentKind
}

const KIND_OPTIONS: { value: DocumentKind; label: string }[] = [
	{ value: 'pdf', label: 'PDF' },
	{ value: 'image', label: 'Image' },
	{ value: 'office', label: 'Office document (DOCX, PPTX, XLSX)' },
	{ value: 'html', label: 'HTML page (standalone .html)' },
]

// The `protected_document` EditorJS block: an instructor inserts it and names
// a wrapped Document Asset; a learner's read-only render is the entitlement-
// gated, watermarked viewer. Modelled on the Protected video tool
// (utils/protectedVideo).
export class ProtectedDocument {
	data: ProtectedDocumentData
	readOnly: boolean
	block?: BlockAPI
	wrapper!: HTMLDivElement
	viewerApp: App | null = null

	constructor({
		data,
		readOnly,
		block,
	}: {
		data: ProtectedDocumentData
		readOnly: boolean
		block?: BlockAPI
	}) {
		this.data = data
		this.readOnly = readOnly
		this.block = block
	}

	static get toolbox() {
		const app = createApp({
			render: () => h(FileLock2, { size: 5, strokeWidth: 1.5 }),
		})
		registerDirectives(app)

		const div = document.createElement('div')
		app.mount(div)

		return {
			title: __('Protected document'),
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
			this.renderViewer()
		} else {
			this.renderConfig()
		}
		return this.wrapper
	}

	// Learner view (and any read-only render): the real viewer, mounted as its
	// own app the way every EditorJS block that carries a Vue component is.
	renderViewer(): void {
		if (!this.data.asset) {
			const note = document.createElement('div')
			note.className =
				'flex items-center gap-3 rounded-6 bg-surface-gray-2 p-3 text-p-sm text-ink-gray-7'
			note.textContent = __('This document is not set up yet.')
			this.wrapper.append(note)
			return
		}
		this.viewerApp = mountBlock(this.wrapper, ProtectedFileViewer, {
			asset: this.data.asset,
			kind: this.data.kind,
		})
	}

	// Instructor edit view: name the asset and its kind. A live viewer here
	// would fetch the member-stamped document on every editor open, so the
	// edit view is a plain form, not a preview.
	renderConfig(): void {
		const box = document.createElement('div')
		box.className = 'rounded-6 bg-surface-gray-2 p-3'

		const title = document.createElement('div')
		title.className = 'text-p-sm-medium text-ink-gray-8'
		title.textContent = __('Protected document')
		box.append(title)

		const hint = document.createElement('div')
		hint.className = 'text-p-sm text-ink-gray-6 mt-1'
		hint.textContent = __(
			'The document asset name (DA-YYYY-NNNNN) and its kind. Learners get a watermarked viewer with no download.'
		)
		box.append(hint)

		box.append(this.makeAssetField())
		box.append(this.makeKindSelect())

		this.wrapper.append(box)
	}

	private makeAssetField(): HTMLElement {
		const row = document.createElement('label')
		row.className =
			'not-prose mt-2 flex flex-col gap-1 text-p-sm text-ink-gray-7'
		const caption = document.createElement('span')
		caption.textContent = __('Asset name')
		const input = document.createElement('input')
		input.type = 'text'
		input.value = this.data.asset ?? ''
		input.className =
			'rounded-5 border-0 bg-surface-gray-1 px-2 py-1 text-p-base text-ink-gray-9 outline-none'
		input.addEventListener('input', () => {
			this.data.asset = input.value.trim()
			this.block?.dispatchChange()
		})
		// EditorJS must not read typing in the config form as block shortcuts.
		input.addEventListener('keydown', (event) => event.stopPropagation())
		row.append(caption, input)
		return row
	}

	private makeKindSelect(): HTMLElement {
		const row = document.createElement('label')
		row.className =
			'not-prose mt-2 flex flex-col gap-1 text-p-sm text-ink-gray-7'
		const caption = document.createElement('span')
		caption.textContent = __('Kind')
		const select = document.createElement('select')
		select.className =
			'rounded-5 border-0 bg-surface-gray-1 px-2 py-1 text-p-base text-ink-gray-9 outline-none'
		const current = this.data.kind ?? 'pdf'
		for (const option of KIND_OPTIONS) {
			const element = document.createElement('option')
			element.value = option.value
			element.textContent = option.label
			element.selected = option.value === current
			select.append(element)
		}
		select.addEventListener('change', () => {
			this.data.kind = select.value as DocumentKind
			this.block?.dispatchChange()
		})
		select.addEventListener('keydown', (event) => event.stopPropagation())
		row.append(caption, select)
		return row
	}

	// Tear down the inline viewer when EditorJS removes the block so the pdf.js
	// document, its render tasks and the shared worker ref do not outlive the
	// lesson view.
	destroy(): void {
		this.viewerApp?.unmount()
		this.viewerApp = null
	}

	save(): ProtectedDocumentData {
		const data: ProtectedDocumentData = {}
		if (this.data.asset) data.asset = this.data.asset
		data.kind = this.data.kind ?? 'pdf'
		return data
	}
}
