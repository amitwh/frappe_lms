import { createApp, h } from 'vue'
import type { App } from 'vue'
import type { BlockAPI } from '@editorjs/editorjs'
import { toast } from 'frappe-ui'
import { Shapes } from 'lucide-vue-next'
import SvgBlockView from '@/components/SvgBlockView.vue'
import UploadPlugin from '@/components/UploadPlugin.vue'
import { registerDirectives } from '@/directives'
import { mountBlock } from '@/utils/blockMount'
import translationPlugin from '../translation'

// The block's data contract — what the save-time server sanitizer
// (lms/lms/html_sanitizer.py) and the editor-side sanitizeEditorJs agree on.
type SvgBlockData = {
	markup?: string
	file_url?: string
	caption?: string
}

// The same ceiling the server refuses past (SVG_MAX_CHARS there); a larger
// paste is refused here, before EditorJS ever sees it as block data.
const SVG_MAX_CHARS = 1_000_000

// The `svgBlock` EditorJS block: an instructor pastes SVG source, uploads an
// .svg file, or both, and captions the drawing. The learner's read-only
// render is the sanitized inline diagram (SvgBlockView). Modelled on the
// ProtectedVideo tool (utils/protectedVideo.ts).
export class SvgBlock {
	data: SvgBlockData
	readOnly: boolean
	block?: BlockAPI
	config: Record<string, unknown>
	wrapper!: HTMLDivElement
	previewApp: App | null = null
	uploaderApp: App | null = null
	previewHolder: HTMLDivElement | null = null

	constructor({
		data,
		readOnly,
		block,
		config,
	}: {
		data: SvgBlockData
		readOnly: boolean
		block?: BlockAPI
		config?: Record<string, unknown>
	}) {
		this.data = data ?? {}
		this.readOnly = readOnly
		this.block = block
		this.config = config || {}
	}

	static get toolbox() {
		const app = createApp({
			render: () => h(Shapes, { size: 18, strokeWidth: 1.5 }),
		})
		registerDirectives(app)

		const div = document.createElement('div')
		app.mount(div)

		return {
			title: __('Diagram'),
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

	// Learner view: the sanitized inline diagram, mounted as its own app the
	// way every EditorJS block that carries a Vue component is.
	renderView(): void {
		this.previewApp = mountBlock(
			this.wrapper,
			SvgBlockView,
			{
				markup: this.data.markup,
				fileUrl: this.data.file_url,
				caption: this.data.caption,
			}
		)
	}

	// Instructor edit view: paste a source, upload an .svg file, caption it —
	// and a small preview so the author sees the diagram as they edit. A
	// moving upload progress bar is not an edit; the form reports real changes
	// through dispatchChange, so EditorJS need not watch its DOM.
	renderConfig(): void {
		const box = document.createElement('div')
		box.className = 'rounded-6 bg-surface-gray-2 p-3'
		box.dataset.mutationFree = 'true'

		box.append(this.makeSourceField())

		const picker = document.createElement('div')
		this.uploaderApp = createApp(UploadPlugin, {
			uploadContext: this.config,
			onFileUploaded: (file: { file_url: string }) => {
				this.data.file_url = file.file_url
				this.refreshPreview()
			},
		})
		registerDirectives(this.uploaderApp)
		this.uploaderApp.use(translationPlugin)
		this.uploaderApp.mount(picker)
		box.append(picker)

		box.append(this.makeTextField('caption', __('Caption')))

		this.previewHolder = document.createElement('div')
		this.refreshPreview()
		box.append(this.previewHolder)

		this.wrapper.append(box)
	}

	private makeSourceField(): HTMLElement {
		const row = document.createElement('label')
		row.className =
			'not-prose mt-2 flex flex-col gap-1 text-p-sm text-ink-gray-7'
		const label = document.createElement('span')
		label.textContent = __('SVG source')
		const textarea = document.createElement('textarea')
		textarea.value = this.data.markup ?? ''
		textarea.rows = 6
		textarea.className =
			'rounded-5 border-0 bg-surface-gray-1 px-2 py-1 text-p-base text-ink-gray-9 outline-none'
		textarea.addEventListener('input', () => {
			this.setMarkup(textarea.value)
		})
		// EditorJS must not read typing in the config form as block shortcuts.
		textarea.addEventListener('keydown', (event) => event.stopPropagation())
		row.append(label, textarea)
		return row
	}

	private setMarkup(source: string): void {
		const value = source.trim()
		if (value.length > SVG_MAX_CHARS) {
			// Keep the author's text on screen so they can trim it; the block
			// data keeps whatever was valid before, and save() sends no markup.
			toast.error(__('The diagram is too large — keep it under 1 MB.'))
			return
		}
		this.data.markup = value || undefined
		this.block?.dispatchChange()
		this.refreshPreview()
	}

	private makeTextField(field: 'caption', label: string): HTMLElement {
		const row = document.createElement('label')
		row.className =
			'not-prose mt-2 flex flex-col gap-1 text-p-sm text-ink-gray-7'
		const caption = document.createElement('span')
		caption.textContent = label
		const input = document.createElement('input')
		input.type = 'text'
		input.value = this.data[field] ?? ''
		input.className =
			'rounded-5 border-0 bg-surface-gray-1 px-2 py-1 text-p-base text-ink-gray-9 outline-none'
		input.addEventListener('input', () => {
			this.data[field] = input.value.trim() || undefined
			this.block?.dispatchChange()
			this.refreshPreview()
		})
		// EditorJS must not read typing in the config form as block shortcuts.
		input.addEventListener('keydown', (event) => event.stopPropagation())
		row.append(caption, input)
		return row
	}

	// Re-mount the preview so it follows the markup, the file and the caption
	// as the author edits.
	private refreshPreview(): void {
		if (!this.previewHolder) return
		this.previewApp?.unmount()
		this.previewApp = mountBlock(this.previewHolder, SvgBlockView, {
			markup: this.data.markup,
			fileUrl: this.data.file_url,
			caption: this.data.caption,
		})
	}

	// Tear down the preview and the uploader when EditorJS removes the block
	// so neither app outlives the lesson view.
	destroy(): void {
		this.previewApp?.unmount()
		this.previewApp = null
		this.uploaderApp?.unmount()
		this.uploaderApp = null
	}

	validate(savedData: SvgBlockData): boolean {
		return !savedData.markup || savedData.markup.length <= SVG_MAX_CHARS
	}

	save(): SvgBlockData {
		const data: SvgBlockData = {}
		if (this.data.markup && this.data.markup.length <= SVG_MAX_CHARS)
			data.markup = this.data.markup
		if (this.data.file_url) data.file_url = this.data.file_url
		if (this.data.caption) data.caption = this.data.caption
		return data
	}
}
