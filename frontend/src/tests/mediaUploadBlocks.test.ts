import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ProtectedDocument } from '@/utils/protectedDocument'
import { ProtectedVideo } from '@/utils/protectedVideo'

// The edit forms never mount the learner's player or viewer, and their imports
// (hls.js, pdf.js, the user store) do not belong in these tests.
vi.mock('@/components/ProtectedVideoPlayer.vue', () => ({ default: {} }))
vi.mock('@/components/ProtectedFileViewer.vue', () => ({ default: {} }))
vi.mock('@/utils/blockMount', () => ({ mountBlock: vi.fn() }))

const MIB = 1024 * 1024

// A plain object, not a Response: reading a real body may need a real timer
// tick, which fake timers would hold back.
const reply = (body: unknown, status = 200) => ({
	ok: status < 300,
	status,
	json: async () => body,
})

const fetchMock = vi.fn()

// Let the mocked requests settle; `ms` also advances the poll interval.
const settle = (ms = 0) => vi.advanceTimersByTimeAsync(ms)

const find = <T extends Element>(root: Element, selector: string) =>
	root.querySelector(selector) as T

const parts = (root: HTMLElement) => ({
	file: find<HTMLInputElement>(root, 'input[type="file"]'),
	asset: find<HTMLInputElement>(root, 'input[type="text"]'),
	kind: find<HTMLSelectElement>(root, 'select'),
	zone: find<HTMLElement>(root, '[data-drop-zone]'),
	bar: find<HTMLProgressElement>(root, 'progress'),
	status: find<HTMLElement>(root, '[role="status"]'),
	error: find<HTMLElement>(root, '[role="alert"]'),
	cancel: [...root.querySelectorAll('button')].find(
		(button) => button.textContent === 'Cancel upload'
	) as HTMLButtonElement,
})

const pick = (input: HTMLInputElement, file: File) => {
	Object.defineProperty(input, 'files', { value: [file], configurable: true })
	input.dispatchEvent(new Event('change'))
}

const drop = (zone: HTMLElement, file: File) => {
	const event = new Event('drop', { bubbles: true, cancelable: true })
	Object.defineProperty(event, 'dataTransfer', { value: { files: [file] } })
	zone.dispatchEvent(event)
	return event
}

const mountTool = <T extends ProtectedVideo | ProtectedDocument>(
	Tool: new (options: any) => T,
	data: Record<string, unknown> = {}
) => {
	const block = { dispatchChange: vi.fn() }
	const tool = new Tool({ data, readOnly: false, block })
	const root = tool.render()
	document.body.append(root)
	return { tool, root, block, ...parts(root) }
}

beforeEach(() => {
	vi.useFakeTimers()
	fetchMock.mockReset()
	vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
	vi.useRealTimers()
	document.body.innerHTML = ''
})

describe('Protected video upload', () => {
	const video = new File([new Uint8Array(13 * MIB)], 'a.mp4', {
		type: 'video/mp4',
	})

	// `statuses` answers the status reads in turn; `hold` keeps the second part
	// in flight until the test releases it or the upload aborts it.
	const serve = ({
		statuses = [{ status: 'Ready' }] as object[],
		hold = false,
	} = {}) => {
		let release = () => {}
		let chunks = 0
		fetchMock.mockImplementation((url: string, init: RequestInit) => {
			if (url.includes('init_media_upload'))
				return Promise.resolve(reply({ message: 'MA-2026-00007' }))
			if (url.includes('put_media_chunk')) {
				if (!hold || ++chunks !== 2)
					return Promise.resolve(reply({ message: {} }))
				return new Promise((resolve, reject) => {
					release = () => resolve(reply({ message: {} }))
					init.signal?.addEventListener('abort', () =>
						reject(new DOMException('Aborted', 'AbortError'))
					)
				})
			}
			if (url.includes('complete_media_upload'))
				return Promise.resolve(reply({ message: 'MA-2026-00007' }))
			// The edit form lists the asset's captions when one is named; these
			// tests carry none, and the answer must not eat the scripted statuses.
			if (url.includes('get_media_captions')) return Promise.resolve(reply([]))
			return Promise.resolve(reply({ data: statuses.shift() }))
		})
		return { release: () => release() }
	}

	it('shows a video picker beside the manual asset field', () => {
		const form = mountTool(ProtectedVideo)

		expect(form.file.accept).toBe('video/*')
		expect(form.root.textContent).toContain('Choose a video file…')
		expect(form.asset.disabled).toBe(false)
		expect(form.bar.parentElement?.hidden).toBe(true)
		expect(
			form.root.querySelector('[data-mutation-free="true"]')
		).not.toBeNull()
	})

	it('shows progress, then fills the asset once it is Ready', async () => {
		const server = serve({
			hold: true,
			statuses: [{ status: 'Processing' }, { status: 'Ready' }],
		})
		const form = mountTool(ProtectedVideo)

		pick(form.file, video)
		await settle()
		expect(form.bar.parentElement?.hidden).toBe(false)
		expect(form.bar.value).toBe(46)
		expect(form.status.textContent).toBe('Uploading… 46%')
		expect(form.asset.disabled).toBe(true)

		server.release()
		await settle()
		expect(form.status.textContent).toContain('Converting MA-2026-00007')
		expect(form.bar.hasAttribute('value')).toBe(false)
		expect(form.tool.save()).toEqual({})

		await settle(3000)
		expect(form.asset.value).toBe('MA-2026-00007')
		expect(form.tool.save()).toEqual({ asset: 'MA-2026-00007' })
		expect(form.block.dispatchChange).toHaveBeenCalledTimes(1)
		expect(form.bar.parentElement?.hidden).toBe(true)
		expect(form.asset.disabled).toBe(false)
	})

	it('accepts a dropped file and keeps the drop from the editor', async () => {
		serve()
		const form = mountTool(ProtectedVideo)
		const outer = vi.fn()
		document.body.addEventListener('drop', outer)

		const event = drop(form.zone, video)
		await settle()

		expect(event.defaultPrevented).toBe(true)
		expect(outer).not.toHaveBeenCalled()
		expect(form.asset.value).toBe('MA-2026-00007')
		document.body.removeEventListener('drop', outer)
	})

	it('shows the conversion error and keeps the previous asset', async () => {
		serve({ statuses: [{ status: 'Failed', error: 'No video stream.' }] })
		const form = mountTool(ProtectedVideo, { asset: 'MA-2026-00001' })

		pick(form.file, video)
		await settle()

		expect(form.error.textContent).toBe('No video stream.')
		expect(form.tool.save()).toEqual({ asset: 'MA-2026-00001' })
		expect(form.asset.disabled).toBe(false)
		expect(form.block.dispatchChange).not.toHaveBeenCalled()
	})

	it('aborts the request in flight on cancel', async () => {
		serve({ hold: true })
		const form = mountTool(ProtectedVideo)

		pick(form.file, video)
		await settle()
		form.cancel.click()
		await settle()

		expect(fetchMock.mock.calls.at(-1)?.[1].signal.aborted).toBe(true)
		expect(form.status.textContent).toBe('Upload cancelled.')
		expect(form.error.textContent).toBe('')
		expect(form.asset.disabled).toBe(false)
		expect(form.tool.save()).toEqual({})
	})

	it('names the asset when the wait is cancelled during conversion', async () => {
		serve({ statuses: [{ status: 'Processing' }] })
		const form = mountTool(ProtectedVideo)

		pick(form.file, video)
		await settle()
		form.cancel.click()
		await settle()

		expect(form.status.textContent).toContain(
			'MA-2026-00007 is still converting'
		)
	})

	it('aborts the upload when the block is destroyed', async () => {
		serve({ hold: true })
		const form = mountTool(ProtectedVideo)

		pick(form.file, video)
		await settle()
		form.tool.destroy()
		await settle()

		expect(fetchMock.mock.calls.at(-1)?.[1].signal.aborted).toBe(true)
		expect(form.block.dispatchChange).not.toHaveBeenCalled()
	})

	it('still takes a typed asset name', () => {
		const form = mountTool(ProtectedVideo)

		form.asset.value = ' MA-2026-00042 '
		form.asset.dispatchEvent(new Event('input'))

		expect(form.tool.save()).toEqual({ asset: 'MA-2026-00042' })
		expect(fetchMock).not.toHaveBeenCalled()
	})
})

describe('Protected document upload', () => {
	const serve = () => {
		const statuses = ['Converting', 'Converting', 'Ready']
		fetchMock.mockImplementation(async (url: string) => {
			if (url.includes('upload_file'))
				return reply({ message: { file_url: '/private/files/a.docx' } })
			if (url.includes('create_document_asset'))
				return reply({ message: 'DA-2026-00003' })
			return reply({ data: { status: statuses.shift(), kind: 'office' } })
		})
	}

	it('shows a document picker beside the manual fields', () => {
		const form = mountTool(ProtectedDocument)

		expect(form.file.accept).toBe(
			'.pdf,.docx,.pptx,.xlsx,.html,.png,.jpg,.jpeg'
		)
		expect(form.root.textContent).toContain('Choose a document file…')
		expect(form.asset.disabled).toBe(false)
		expect(form.kind.disabled).toBe(false)
	})

	it('shows progress, then fills the asset and its kind', async () => {
		serve()
		const form = mountTool(ProtectedDocument)

		pick(form.file, new File(['x'], 'a.docx'))
		// No byte count for a single request: the bar is indeterminate.
		expect(form.bar.parentElement?.hidden).toBe(false)
		expect(form.bar.hasAttribute('value')).toBe(false)
		expect(form.status.textContent).toBe('Uploading…')
		expect(form.kind.disabled).toBe(true)

		await settle()
		expect(form.status.textContent).toContain('Converting DA-2026-00003')

		await settle(3000)
		expect(form.asset.value).toBe('DA-2026-00003')
		expect(form.kind.value).toBe('office')
		expect(form.tool.save()).toEqual({
			asset: 'DA-2026-00003',
			kind: 'office',
		})
		expect(form.block.dispatchChange).toHaveBeenCalledTimes(1)
	})

	it('refuses a dropped file of another type without uploading it', async () => {
		const form = mountTool(ProtectedDocument)

		drop(form.zone, new File(['x'], 'a.exe'))
		await settle()

		expect(form.error.textContent).toBe('This file type is not supported.')
		expect(fetchMock).not.toHaveBeenCalled()
	})

	it('shows the server message when the upload is refused', async () => {
		fetchMock.mockResolvedValue(
			reply(
				{
					_server_messages: JSON.stringify([
						JSON.stringify({ message: 'File size exceeded.' }),
					]),
				},
				417
			)
		)
		const form = mountTool(ProtectedDocument)

		pick(form.file, new File(['x'], 'a.pdf'))
		await settle()

		expect(form.error.textContent).toBe('File size exceeded.')
		expect(form.bar.parentElement?.hidden).toBe(true)
	})
})
