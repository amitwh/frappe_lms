import { createApp, h } from 'vue'
import type { App } from 'vue'
import type { BlockAPI } from '@editorjs/editorjs'
import { ShieldCheck } from 'lucide-vue-next'
import ProtectedVideoBlock from '@/components/ProtectedVideoBlock.vue'
import VideoMarkersForm from '@/components/VideoMarkersForm.vue'
import type { Chapter, TimedQuiz } from '@/utils/videoMarkers'
import { registerDirectives } from '@/directives'
import { mountBlock } from '@/utils/blockMount'
import { uploadFile } from '@/utils/chunkedUpload'
import { pollAsset, uploadVideo } from '@/utils/mediaUpload'
import { createUploadField } from '@/utils/mediaUploadField'
import type { UploadField } from '@/utils/mediaUploadField'

type CaptionTrack = { language_code: string; label: string; url: string }

// The caption list rides the session cookie like mediaUpload's calls do. The
// GET answers with the tracks themselves (frappe passes the endpoint's
// werkzeug Response straight to the wire); the POSTs answer in `message`.
const captionsUrl = (asset: string) =>
	`/api/method/lms.lms.api_media.get_media_captions?asset=${encodeURIComponent(
		asset,
	)}`

const answered = (status: number) =>
	__('The server answered {0}. Try again.').format(String(status))

const serverMessage = (body: {
	_server_messages?: string
	message?: string
}): string => {
	try {
		return JSON.parse(JSON.parse(body._server_messages || '[]')[0]).message
	} catch {
		return body?.message || ''
	}
}

async function listCaptions(asset: string): Promise<CaptionTrack[]> {
	const response = await fetch(captionsUrl(asset), { credentials: 'include' })
	if (!response.ok) throw new Error(answered(response.status))
	return response.json()
}

async function postCaption(
	method: string,
	body: Record<string, unknown>,
): Promise<any> {
	const response = await fetch(`/api/method/${method}`, {
		method: 'POST',
		credentials: 'include',
		headers: {
			'Content-Type': 'application/json',
			'X-Frappe-CSRF-Token': window.csrf_token || '',
		},
		body: JSON.stringify(body),
	})
	const payload = (await response.json().catch(() => ({}))) as {
		message?: unknown
		_server_messages?: string
	}
	if (!response.ok) {
		// serverMessage only reads what a frappe error body carries.
		const shown = serverMessage(
			payload as { message?: string; _server_messages?: string },
		)
		throw new Error(shown || answered(response.status))
	}
	return payload.message
}

type ProtectedVideoData = {
	asset?: string
	poster?: string
	chapters?: Chapter[]
	quizzes?: TimedQuiz[]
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
	markersApp: App | null = null
	captionField: UploadField | null = null
	captionList: HTMLElement | null = null
	captionAlert: HTMLElement | null = null
	captionLanguage!: HTMLInputElement
	captionLabel!: HTMLInputElement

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
		this.playerApp = mountBlock(this.wrapper, ProtectedVideoBlock, {
			asset: this.data.asset,
			poster: this.data.poster,
			chapters: this.data.chapters,
			quizzes: this.data.quizzes,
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
			'Upload a video, or enter the name of a transcoded asset (MA-YYYY-NNNNN). Learners get a watermarked streaming player.',
		)
		box.append(hint)

		const assetRow = this.makeField('asset', __('Asset name'))
		const assetInput = assetRow.querySelector('input') as HTMLInputElement
		this.uploadField = this.makeUploadField(assetInput)
		box.append(this.uploadField.element, assetRow)
		box.append(this.makeField('poster', __('Poster image URL')))
		box.append(this.makeMarkers())

		this.wrapper.append(box)
		// Captions live on the asset, not in the block's data: any lesson using
		// this asset gets them, so they are managed here only when one is named.
		if (this.data.asset) this.renderCaptions(box)
	}

	// Chapter and quiz times, a small Vue form of its own.
	private makeMarkers(): HTMLElement {
		const holder = document.createElement('div')
		// EditorJS normalize()s a block to see whether it is empty, which drops the
		// empty text nodes Vue anchors its lists on (see utils/blockMount).
		this.wrapper.normalize = () => {}
		this.markersApp = createApp(VideoMarkersForm, {
			chapters: this.data.chapters,
			quizzes: this.data.quizzes,
			onChange: (value: { chapters: Chapter[]; quizzes: TimedQuiz[] }) => {
				this.data.chapters = value.chapters
				this.data.quizzes = value.quizzes
				this.block?.dispatchChange()
			},
		})
		registerDirectives(this.markersApp)
		// The page has already loaded the translations; this app only needs `__`.
		this.markersApp.config.globalProperties.__ = window.__
		this.markersApp.mount(holder)
		return holder
	}

	// The caption section of the edit form: the tracks already on the asset,
	// and the language/label inputs plus the .vtt picker that add one. A pick
	// uploads the file privately against the asset and saves the row at once.
	private renderCaptions(box: HTMLElement): void {
		const section = document.createElement('div')
		section.className =
			'mt-3 flex flex-col gap-2 border-t border-outline-gray-2 pt-3'

		const heading = document.createElement('div')
		heading.className = 'text-p-sm-medium text-ink-gray-8'
		heading.textContent = __('Captions')
		section.append(heading)

		this.captionList = document.createElement('ul')
		this.captionList.dataset.captionList = ''
		this.captionList.className = 'flex flex-col gap-1'
		section.append(this.captionList)

		this.captionAlert = document.createElement('div')
		this.captionAlert.className = 'text-p-sm text-ink-red-5'
		this.captionAlert.setAttribute('role', 'alert')
		this.captionAlert.hidden = true
		section.append(this.captionAlert)

		const language = this.makeCaptionInput(__('Language code (e.g. en)'))
		language.input.dataset.captionLanguage = ''
		const label = this.makeCaptionInput(__('Label shown on the player'))
		label.input.dataset.captionLabel = ''
		this.captionLanguage = language.input
		this.captionLabel = label.input

		this.captionField = createUploadField({
			label: __('Add captions (.vtt)…'),
			accept: '.vtt',
			// Dropped files skip the picker's filter, so refuse them here too.
			accepts: (file) => file.name.toLowerCase().endsWith('.vtt'),
			run: async (file, report, signal) => {
				const languageCode = this.captionLanguage.value.trim()
				const captionLabel = this.captionLabel.value.trim()
				if (!languageCode || !captionLabel) {
					throw new Error(
						__('Enter a language code and a label for the captions.'),
					)
				}
				// No doctype/docname fields: attaching to the asset needs the write
				// role no LMS author holds (uploads.upload_file's check), and the
				// caption row points at the file by its URL anyway.
				const saved = await uploadFile(
					file,
					{},
					// uploadFile reports two numbers, unlike uploadVideo's object.
					(uploaded, total) =>
						report({
							phase: 'uploading',
							percent: Math.floor((uploaded / total) * 100),
						}),
					signal,
				)
				await postCaption('lms.lms.api_media.add_media_caption', {
					asset: this.data.asset,
					language_code: languageCode,
					label: captionLabel,
					file_name: saved?.name,
				})
				this.captionLanguage.value = ''
				this.captionLabel.value = ''
				await this.refreshCaptions()
				return languageCode
			},
			onBusyChange: (busy) => {
				this.captionLanguage.disabled = busy
				this.captionLabel.disabled = busy
			},
		})
		this.captionField.element.dataset.captionPicker = ''
		section.append(language.row, label.row, this.captionField.element)

		box.append(section)
		void this.refreshCaptions()
	}

	private makeCaptionInput(label: string): {
		row: HTMLElement
		input: HTMLInputElement
	} {
		const row = document.createElement('label')
		row.className = 'not-prose flex flex-col gap-1 text-p-sm text-ink-gray-7'
		const caption = document.createElement('span')
		caption.textContent = label
		const input = document.createElement('input')
		input.type = 'text'
		input.className =
			'rounded-5 border-0 bg-surface-gray-1 px-2 py-1 text-p-base text-ink-gray-9 outline-none'
		// EditorJS must not read typing in the config form as block shortcuts.
		input.addEventListener('keydown', (event) => event.stopPropagation())
		row.append(caption, input)
		return { row, input }
	}

	private async refreshCaptions(): Promise<void> {
		const list = this.captionList
		if (!list || !this.data.asset) return
		try {
			const tracks = await listCaptions(this.data.asset)
			list.replaceChildren(...tracks.map((track) => this.captionRow(track)))
			this.captionAlert!.hidden = true
		} catch (error) {
			this.captionAlert!.hidden = false
			this.captionAlert!.textContent = (error as Error).message
		}
	}

	private captionRow(track: CaptionTrack): HTMLLIElement {
		const row = document.createElement('li')
		row.className = 'flex items-center justify-between gap-2'
		row.dataset.languageCode = track.language_code

		const name = document.createElement('span')
		name.className = 'flex items-center gap-2 text-p-sm text-ink-gray-7'
		const code = document.createElement('span')
		code.className = 'text-p-sm-medium text-ink-gray-8'
		code.textContent = track.language_code.toUpperCase()
		const label = document.createElement('span')
		label.textContent = track.label
		name.append(code, label)

		const remove = document.createElement('button')
		remove.type = 'button'
		remove.dataset.removeCaption = ''
		remove.className =
			'rounded-5 border-0 bg-surface-gray-3 px-2 py-1 text-p-sm text-ink-gray-8 cursor-pointer'
		remove.textContent = __('Remove')
		remove.addEventListener('click', async () => {
			remove.disabled = true
			try {
				await postCaption('lms.lms.api_media.remove_media_caption', {
					asset: this.data.asset,
					language_code: track.language_code,
				})
				row.remove()
			} catch (error) {
				this.captionAlert!.hidden = false
				this.captionAlert!.textContent = (error as Error).message
			} finally {
				remove.disabled = false
			}
		})

		row.append(name, remove)
		return row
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
					{ signal },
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
		this.captionField?.destroy()
		this.captionField = null
		this.markersApp?.unmount()
		this.markersApp = null
		this.playerApp?.unmount()
		this.playerApp = null
	}

	save(): ProtectedVideoData {
		const data: ProtectedVideoData = {}
		if (this.data.asset) data.asset = this.data.asset
		if (this.data.poster) data.poster = this.data.poster
		if (this.data.chapters?.length) data.chapters = this.data.chapters
		if (this.data.quizzes?.length) data.quizzes = this.data.quizzes
		return data
	}
}
