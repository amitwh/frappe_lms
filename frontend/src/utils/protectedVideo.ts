import { createApp, h } from 'vue'
import type { App } from 'vue'
import type { BlockAPI } from '@editorjs/editorjs'
import { ShieldCheck } from 'lucide-vue-next'
import ProtectedVideoPlayer from '@/components/ProtectedVideoPlayer.vue'
import { registerDirectives } from '@/directives'
import { mountBlock } from '@/utils/blockMount'
import { pollAsset, uploadVideo } from '@/utils/mediaUpload'
import { createUploadField } from '@/utils/mediaUploadField'
import type { UploadField } from '@/utils/mediaUploadField'

type ProtectedVideoData = {
	asset?: string
	poster?: string
}

// The `protected_video` EditorJS block: an instructor inserts it and names a
// transcoded Media Asset; a learner's read-only render is the token-gated,
// watermarked HLS player. Modelled on the Quiz tool (utils/quiz.ts).
export class ProtectedVideo {
	data: ProtectedVideoData
	readOnly: boolean
	block?: BlockAPI
	wrapper!: HTMLDivElement
	playerApp: App | null = null
	uploadField: UploadField | null = null

	constructor({
		data,
		readOnly,
		block,
	}: {
		data: ProtectedVideoData
		readOnly: boolean
		block?: BlockAPI
	}) {
		this.data = data
		this.readOnly = readOnly
		this.block = block
	}

	static get toolbox() {
		const app = createApp({
			render: () => h(ShieldCheck, { size: 5, strokeWidth: 1.5 }),
		})
		registerDirectives(app)

		const div = document.createElement('div')
		app.mount(div)

		return {
			title: __('Protected video'),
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
			this.renderPlayer()
		} else {
			this.renderConfig()
		}
		return this.wrapper
	}

	// Learner view (and any read-only render): the real player, mounted as its
	// own app the way every EditorJS block that carries a Vue component is.
	renderPlayer(): void {
		if (!this.data.asset) {
			const note = document.createElement('div')
			note.className =
				'flex items-center gap-3 rounded-6 bg-surface-gray-2 p-3 text-p-sm text-ink-gray-7'
			note.textContent = __('This video is not set up yet.')
			this.wrapper.append(note)
			return
		}
		this.playerApp = mountBlock(this.wrapper, ProtectedVideoPlayer, {
			asset: this.data.asset,
			poster: this.data.poster,
		})
	}

	// Instructor edit view: upload a video or name an existing asset (and
	// optionally a poster URL). A live player here would mint playback tokens on
	// every editor open, so the edit view is a plain form, not a preview.
	renderConfig(): void {
		const box = document.createElement('div')
		box.className = 'rounded-6 bg-surface-gray-2 p-3'
		// A moving progress bar is not an edit. The form reports real changes
		// through dispatchChange, so EditorJS need not watch its DOM and autosave
		// on every tick.
		box.dataset.mutationFree = 'true'

		const title = document.createElement('div')
		title.className = 'text-p-sm-medium text-ink-gray-8'
		title.textContent = __('Protected video')
		box.append(title)

		const hint = document.createElement('div')
		hint.className = 'text-p-sm text-ink-gray-6 mt-1'
		hint.textContent = __(
			'Upload a video, or enter the name of a transcoded asset (MA-YYYY-NNNNN). Learners get a watermarked streaming player.'
		)
		box.append(hint)

		const assetRow = this.makeField('asset', __('Asset name'))
		const assetInput = assetRow.querySelector('input') as HTMLInputElement
		this.uploadField = this.makeUploadField(assetInput)
		box.append(this.uploadField.element, assetRow)
		box.append(this.makeField('poster', __('Poster image URL')))

		this.wrapper.append(box)
	}

	private makeUploadField(assetInput: HTMLInputElement): UploadField {
		return createUploadField({
			label: __('Choose a video file…'),
			accept: 'video/*',
			run: async (file, report, signal) => {
				const { asset } = await uploadVideo(
					file,
					({ sentBytes, totalBytes }) =>
						report({
							phase: 'uploading',
							percent: Math.floor((sentBytes / totalBytes) * 100),
						}),
					{ signal }
				)
				report({ phase: 'converting', asset })
				await pollAsset('LMS Media Asset', asset, { signal })
				this.data.asset = asset
				assetInput.value = asset
				this.block?.dispatchChange()
				return asset
			},
			onBusyChange: (busy) => {
				assetInput.disabled = busy
			},
		})
	}

	private makeField(field: 'asset' | 'poster', label: string): HTMLElement {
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
			this.data[field] = input.value.trim()
			this.block?.dispatchChange()
		})
		// EditorJS must not read typing in the config form as block shortcuts.
		input.addEventListener('keydown', (event) => event.stopPropagation())
		row.append(caption, input)
		return row
	}

	// Tear down the inline player when EditorJS removes the block so the hls
	// instance and its timers do not outlive the lesson view. An upload still
	// running in the edit form is aborted with it.
	destroy(): void {
		this.uploadField?.destroy()
		this.uploadField = null
		this.playerApp?.unmount()
		this.playerApp = null
	}

	save(): ProtectedVideoData {
		const data: ProtectedVideoData = {}
		if (this.data.asset) data.asset = this.data.asset
		if (this.data.poster) data.poster = this.data.poster
		return data
	}
}
