import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ProtectedVideo } from '@/utils/protectedVideo'

// The edit form never mounts the learner's player, and its imports (hls.js, the
// user store) do not belong in these tests.
vi.mock('@/components/ProtectedVideoPlayer.vue', () => ({ default: {} }))
vi.mock('@/utils/blockMount', () => ({ mountBlock: vi.fn() }))

const ASSET = 'MA-2026-00001'

// A plain object, not a Response: reading a real body may need a real timer
// tick, which fake timers would hold back.
const reply = (body: unknown, status = 200) => ({
	ok: status < 300,
	status,
	json: async () => body,
})

const track = {
	language_code: 'en',
	label: 'English',
	url: '/api/method/lms.lms.api_media.get_media_caption?asset=MA-2026-00001&lang=en&pt=token',
}

const fetchMock = vi.fn()

// One router for the three calls the form makes: the caption listing, the
// chunked upload of the .vtt, and the add/remove posts.
const serveCaptions = (tracks: object[] = [track]) => {
	fetchMock.mockImplementation((url: string) => {
		if (url.includes('get_media_captions'))
			return Promise.resolve(reply(tracks))
		if (url.includes('uploads.upload_file'))
			return Promise.resolve(reply({ message: { name: 'FILE-1' } }))
		return Promise.resolve(reply({ message: {} }))
	})
}

// Let the mocked requests settle; `ms` also advances any timers in between.
const settle = (ms = 0) => vi.advanceTimersByTimeAsync(ms)

const find = <T extends Element>(root: Element, selector: string) =>
	root.querySelector(selector) as T

const pick = (input: HTMLInputElement, file: File) => {
	Object.defineProperty(input, 'files', { value: [file], configurable: true })
	input.dispatchEvent(new Event('change'))
}

const drop = (zone: HTMLElement, file: File) => {
	const event = new Event('drop', { bubbles: true, cancelable: true })
	Object.defineProperty(event, 'dataTransfer', { value: { files: [file] } })
	zone.dispatchEvent(event)
}

const mountTool = (data: Record<string, unknown> = { asset: ASSET }) => {
	const block = { dispatchChange: vi.fn() }
	// The BlockAPI is stubbed, as in the sibling mediaUploadBlocks suite.
	const tool = new ProtectedVideo({ data, readOnly: false, block } as any)
	const root = tool.render()
	document.body.append(root)
	return { tool, root, block }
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

describe('Protected video captions in the editor', () => {
	it('editViewListsCaptionsFromAsset', async () => {
		serveCaptions()
		const { root } = mountTool()
		await settle()

		expect(fetchMock.mock.calls[0]?.[0]).toBe(
			`/api/method/lms.lms.api_media.get_media_captions?asset=${encodeURIComponent(
				ASSET
			)}`
		)
		const rows = root.querySelectorAll(
			'[data-caption-list] [data-language-code]'
		)
		expect(rows).toHaveLength(1)
		expect(rows[0].getAttribute('data-language-code')).toBe('en')
		expect(rows[0].textContent).toContain('English')

		// Without an asset there is nothing to attach a track to: no section, no
		// fetch minting a playback token for an undefined asset.
		mountTool({})
		await settle()
		expect(fetchMock).toHaveBeenCalledTimes(1)
	})

	it('uploadingVttCallsAddMediaCaption', async () => {
		serveCaptions()
		const { root } = mountTool()
		await settle()
		fetchMock.mockClear()

		const language = find<HTMLInputElement>(root, '[data-caption-language]')
		const label = find<HTMLInputElement>(root, '[data-caption-label]')
		language.value = 'de'
		label.value = 'German'

		const picker = find<HTMLInputElement>(
			root,
			'[data-caption-picker] input[type="file"]'
		)
		pick(
			picker,
			new File([new Uint8Array(12)], 'captions-de.vtt', { type: 'text/vtt' })
		)
		// One settle per leg: upload, then the add post, then the list refresh.
		await settle()

		const upload = fetchMock.mock.calls.find(([url]) =>
			String(url).includes('lms.lms.uploads.upload_file')
		)
		expect(upload).toBeDefined()
		const form = upload![1].body as FormData
		// Private, but attached to nothing: attaching to the asset needs the
		// write role no LMS author holds, and the caption row links the file by
		// URL anyway.
		expect(form.get('doctype')).toBeNull()
		expect(form.get('docname')).toBeNull()
		expect(form.get('is_private')).toBe('1')

		await settle()
		const add = fetchMock.mock.calls.find(([url]) =>
			String(url).includes('add_media_caption')
		)
		expect(add).toBeDefined()
		expect(JSON.parse(add![1].body as string)).toEqual({
			asset: ASSET,
			language_code: 'de',
			label: 'German',
			file_name: 'FILE-1',
		})

		// The inputs are cleared for the next track once it is on the asset.
		await settle()
		expect(language.value).toBe('')
		expect(label.value).toBe('')
	})

	it('vttFilesAcceptedByPicker', async () => {
		serveCaptions([])
		const { root } = mountTool()
		await settle()

		const picker = find<HTMLInputElement>(
			root,
			'[data-caption-picker] input[type="file"]'
		)
		expect(picker.accept).toBe('.vtt')

		// A dropped file skips the picker's filter, so the field refuses a non
		// WebVTT one itself, before any byte reaches the server.
		const zone = find<HTMLElement>(
			root,
			'[data-caption-picker] [data-drop-zone]'
		)
		drop(zone, new File([new Uint8Array(4)], 'captions.srt'))
		await settle()

		expect(find(root, '[data-caption-picker] [role="alert"]').textContent).toBe(
			'This file type is not supported.'
		)
		expect(
			fetchMock.mock.calls.some(([url]) => String(url).includes('upload_file'))
		).toBe(false)

		// A WebVTT pick goes through: the language and label name the track the
		// run sends to the asset once the upload lands.
		const language = find<HTMLInputElement>(root, '[data-caption-language]')
		const label = find<HTMLInputElement>(root, '[data-caption-label]')
		language.value = 'de'
		label.value = 'German'
		pick(
			picker,
			new File([new Uint8Array(12)], 'captions-de.vtt', { type: 'text/vtt' })
		)
		await settle()
		expect(
			fetchMock.mock.calls.some(([url]) => String(url).includes('upload_file'))
		).toBe(true)
	})

	it('removeCaptionCallsRemoveEndpoint', async () => {
		serveCaptions()
		const { root } = mountTool()
		await settle()

		const remove = find<HTMLButtonElement>(
			root,
			'[data-caption-list] [data-remove-caption]'
		)
		remove.click()
		await settle()

		const call = fetchMock.mock.calls.find(([url]) =>
			String(url).includes('remove_media_caption')
		)
		expect(call).toBeDefined()
		expect(JSON.parse(call![1].body as string)).toEqual({
			asset: ASSET,
			language_code: 'en',
		})
		expect(
			root.querySelectorAll('[data-caption-list] [data-language-code]')
		).toHaveLength(0)
	})
})
