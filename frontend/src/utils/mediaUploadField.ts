// The file picker, drop zone, progress bar and cancel button shared by the
// Protected video and Protected document editor forms. Plain DOM, like the rest
// of those forms.

export type UploadState =
	// `percent` is null when the number of bytes sent cannot be measured.
	| { phase: 'uploading'; percent: number | null }
	| { phase: 'converting'; asset: string }

type UploadFieldOptions = {
	// The picker button's text.
	label: string
	accept: string
	// Dropped files skip the picker's `accept` filter; this refuses them.
	accepts?: (file: File) => boolean
	// Upload and convert. Resolves with the asset name once it is filled in.
	run: (
		file: File,
		report: (state: UploadState) => void,
		signal: AbortSignal
	) => Promise<string>
	// The form locks its manual fields while an upload would overwrite them.
	onBusyChange: (busy: boolean) => void
}

export type UploadField = {
	element: HTMLElement
	destroy: () => void
}

const BUTTON_CLASS =
	'rounded-5 border-0 bg-surface-gray-3 px-2 py-1 text-p-sm text-ink-gray-8 cursor-pointer disabled:cursor-default disabled:opacity-50'

const makeButton = (text: string): HTMLButtonElement => {
	const button = document.createElement('button')
	button.type = 'button'
	button.className = BUTTON_CLASS
	button.textContent = text
	return button
}

export function createUploadField({
	label,
	accept,
	accepts,
	run,
	onBusyChange,
}: UploadFieldOptions): UploadField {
	let controller: AbortController | null = null
	// The asset the server is converting, named so a cancel does not lose it.
	let converting = ''

	const element = document.createElement('div')
	element.className = 'mt-2 flex flex-col gap-2'

	const zone = document.createElement('div')
	zone.dataset.dropZone = ''
	zone.className =
		'flex flex-wrap items-center gap-2 rounded-5 border border-dashed border-outline-gray-3 p-3'

	const input = document.createElement('input')
	input.type = 'file'
	input.accept = accept
	input.hidden = true

	const choose = makeButton(label)
	const dropHint = document.createElement('span')
	dropHint.className = 'text-p-sm text-ink-gray-6'
	dropHint.textContent = __('or drop it here')
	zone.append(input, choose, dropHint)

	const progressRow = document.createElement('div')
	progressRow.className = 'flex items-center gap-2'
	progressRow.hidden = true
	const bar = document.createElement('progress')
	bar.max = 100
	bar.setAttribute('aria-label', __('Upload progress'))
	bar.className = 'h-1.5 flex-1'
	const cancel = makeButton(__('Cancel upload'))
	progressRow.append(bar, cancel)

	const status = document.createElement('div')
	status.className = 'text-p-sm text-ink-gray-6'
	status.setAttribute('role', 'status')

	const failure = document.createElement('div')
	failure.className = 'text-p-sm text-ink-red-5'
	failure.setAttribute('role', 'alert')

	element.append(zone, progressRow, status, failure)

	const setBusy = (busy: boolean) => {
		choose.disabled = busy
		progressRow.hidden = !busy
		onBusyChange(busy)
	}

	const report = (state: UploadState) => {
		if (state.phase === 'uploading' && state.percent !== null) {
			bar.value = state.percent
			status.textContent = __('Uploading… {0}%').format(String(state.percent))
			return
		}
		// A progress element without a value draws as indeterminate.
		bar.removeAttribute('value')
		if (state.phase === 'uploading') {
			status.textContent = __('Uploading…')
		} else {
			converting = state.asset
			status.textContent = __(
				'Converting {0}. This can take a while; keep this lesson open.'
			).format(state.asset)
		}
	}

	const reportStopped = () => {
		if (!converting) {
			status.textContent = __('Upload cancelled.')
			return
		}
		status.textContent = __(
			'Stopped waiting. {0} is still converting on the server; you can enter that name later.'
		).format(converting)
	}

	const reportFailure = (error: unknown) => {
		status.textContent = ''
		// fetch reports a dropped connection as a TypeError whose text is the
		// browser's own.
		if (error instanceof TypeError) {
			failure.textContent = __(
				'The server could not be reached. Check your connection.'
			)
			return
		}
		failure.textContent = (error as Error).message
	}

	const start = async (file: File) => {
		if (controller) return
		failure.textContent = ''
		status.textContent = ''
		converting = ''
		if (accepts && !accepts(file)) {
			failure.textContent = __('This file type is not supported.')
			return
		}

		const current = new AbortController()
		controller = current
		setBusy(true)
		try {
			const asset = await run(
				file,
				(state) => {
					if (!current.signal.aborted) report(state)
				},
				current.signal
			)
			status.textContent = __('Upload complete. Asset: {0}').format(asset)
		} catch (error) {
			if (current.signal.aborted) reportStopped()
			else reportFailure(error)
		} finally {
			controller = null
			setBusy(false)
		}
	}

	choose.addEventListener('click', () => input.click())
	input.addEventListener('change', () => {
		const file = input.files?.[0]
		// Cleared so that picking the same file again, after an error, fires.
		input.value = ''
		if (file) start(file)
	})
	cancel.addEventListener('click', () => controller?.abort())

	// EditorJS has its own drop handling on the editor; a file dropped here must
	// not also reach it, or open in the browser.
	for (const type of ['dragenter', 'dragover', 'drop']) {
		zone.addEventListener(type, (event) => {
			event.preventDefault()
			event.stopPropagation()
			if (type !== 'drop') return
			const file = (event as DragEvent).dataTransfer?.files?.[0]
			if (file) start(file)
		})
	}
	// Enter on a button must press it, not add an editor block.
	element.addEventListener('keydown', (event) => event.stopPropagation())

	return { element, destroy: () => controller?.abort() }
}
