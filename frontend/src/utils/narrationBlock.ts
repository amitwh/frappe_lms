import type { App } from 'vue'
import type { BlockAPI } from '@editorjs/editorjs'
import { Mic } from 'lucide-vue-next'
import NarrationBlock from '@/components/NarrationBlock.vue'
import { mountBlock } from '@/utils/blockMount'
import { formBox, formButton, formInput, toolboxIcon } from '@/utils/blockForm'
import { uploadFile } from '@/utils/chunkedUpload'
import { lessonImageDisplayUrl } from '@/utils/lessonImage'
import { safeUrl } from '@/utils/safeUrl'
import { canRecord, startRecording, type Recording } from '@/utils/recorder'
import { clock } from '@/utils/videoMarkers'

type NarrationData = {
	file_url?: string
	title?: string
	transcript?: string
}

/** A take is stopped at this length so a forgotten microphone does not run on. */
const MAX_SECONDS = 15 * 60

/** Narration the author records in the lesson, with a transcript. */
export class Narration {
	private data: NarrationData
	private readonly readOnly: boolean
	private readonly block?: BlockAPI
	private readonly config: { docname?: string; fieldname?: string }
	private app: App | null = null
	private recording: Recording | null = null
	private timer: ReturnType<typeof setInterval> | undefined
	private previewUrl = ''
	private destroyed = false
	private record!: HTMLButtonElement
	private status!: HTMLParagraphElement
	private player!: HTMLAudioElement

	constructor({
		data,
		readOnly,
		block,
		config,
	}: {
		data?: NarrationData
		readOnly: boolean
		block?: BlockAPI
		config?: { docname?: string; fieldname?: string }
	}) {
		this.data = { ...data }
		this.readOnly = readOnly
		this.block = block
		this.config = config ?? {}
	}

	static get toolbox() {
		return { title: __('Record narration'), icon: toolboxIcon(Mic) }
	}

	static get isReadOnlySupported() {
		return true
	}

	render(): HTMLDivElement {
		const wrapper = document.createElement('div')
		if (this.readOnly) {
			this.app = mountBlock(wrapper, NarrationBlock, {
				fileUrl: this.data.file_url,
				title: this.data.title,
				transcript: this.data.transcript,
			})
			return wrapper
		}

		const box = formBox()
		this.record = formButton('', () => this.toggle())
		this.status = document.createElement('p')
		this.status.className = 'mt-1 text-p-sm text-ink-gray-7'
		this.status.setAttribute('role', 'status')
		this.player = document.createElement('audio')
		this.player.controls = true
		this.player.className = 'mt-2 w-full max-w-lg'
		this.showPlayer(
			this.data.file_url ? lessonImageDisplayUrl(this.data.file_url) : '',
		)

		const transcript = document.createElement('label')
		transcript.className = 'mt-2 flex flex-col gap-1 text-p-sm text-ink-gray-7'
		const caption = document.createElement('span')
		caption.textContent = __('Transcript (for learners who cannot listen)')
		const text = document.createElement('textarea')
		text.rows = 4
		text.value = this.data.transcript ?? ''
		text.className =
			'resize-y rounded-5 border-0 bg-surface-gray-1 px-2 py-1 text-p-base text-ink-gray-9 outline-none'
		text.addEventListener('keydown', (event) => event.stopPropagation())
		text.addEventListener('paste', (event) => event.stopPropagation())
		text.addEventListener('input', () => {
			this.data.transcript = text.value.trim() || undefined
			this.block?.dispatchChange()
		})
		transcript.append(caption, text)

		box.append(
			formInput(__('Title'), this.data.title ?? '', (value) => {
				this.data.title = value.trim() || undefined
				this.block?.dispatchChange()
			}),
			this.record,
			this.status,
			this.player,
			transcript,
		)
		this.labelRecordButton()
		if (!canRecord()) {
			this.record.disabled = true
			this.status.textContent = __(
				'Recording needs a microphone and a secure (https) connection.',
			)
		}
		wrapper.append(box)
		return wrapper
	}

	private labelRecordButton(): void {
		this.record.textContent = this.recording
			? __('Stop recording')
			: this.data.file_url
				? __('Record again')
				: __('Start recording')
	}

	private showPlayer(url: string): void {
		const safe = url.startsWith('blob:') ? url : safeUrl(url) || ''
		this.player.hidden = !safe
		if (safe) this.player.src = safe
	}

	private async toggle(): Promise<void> {
		if (this.recording) return this.finish()
		this.record.disabled = true
		try {
			const recording = await startRecording()
			// The block can be deleted while the browser asks for permission.
			if (this.destroyed) return recording.cancel()
			this.recording = recording
		} catch (error) {
			this.status.textContent =
				(error as Error).name === 'NotAllowedError'
					? __('Allow microphone access to record.')
					: (error as Error).message
			return
		} finally {
			this.record.disabled = false
		}
		this.labelRecordButton()
		let seconds = 0
		this.status.textContent = __('Recording {0}').format(clock(seconds))
		this.timer = setInterval(() => {
			seconds += 1
			this.status.textContent = __('Recording {0}').format(clock(seconds))
			if (seconds >= MAX_SECONDS) void this.finish()
		}, 1000)
	}

	private async finish(): Promise<void> {
		const recording = this.recording
		if (!recording) return
		this.recording = null
		clearInterval(this.timer)
		this.record.disabled = true
		this.status.textContent = __('Saving the recording…')
		const file = await recording.stop()
		try {
			const { docname, fieldname } = this.config
			const saved = await uploadFile(
				file,
				docname
					? {
							doctype: 'Course Lesson',
							docname,
							fieldname: fieldname || 'content',
						}
					: {},
			)
			this.data.file_url = saved.file_url
			// The take just made plays from memory; no lesson mentions it yet.
			URL.revokeObjectURL(this.previewUrl)
			this.previewUrl = URL.createObjectURL(file)
			this.showPlayer(this.previewUrl)
			this.status.textContent = __('Recording saved.')
			this.block?.dispatchChange()
		} catch (error) {
			this.status.textContent = (error as Error).message
		} finally {
			this.record.disabled = false
			this.labelRecordButton()
		}
	}

	destroy(): void {
		this.destroyed = true
		clearInterval(this.timer)
		this.recording?.cancel()
		this.recording = null
		if (this.previewUrl) URL.revokeObjectURL(this.previewUrl)
		this.app?.unmount()
		this.app = null
	}

	validate(saved: NarrationData): boolean {
		return Boolean(saved?.file_url)
	}

	save(): NarrationData {
		const { file_url, title, transcript } = this.data
		return {
			...(file_url ? { file_url } : {}),
			...(title ? { title } : {}),
			...(transcript ? { transcript } : {}),
		}
	}
}
