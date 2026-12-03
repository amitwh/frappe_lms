import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
	CHUNK_BYTES,
	pollAsset,
	uploadDocument,
	uploadVideo,
	videoContentType,
} from '@/utils/mediaUpload'

const MIB = 1024 * 1024

const reply = (body: unknown, status = 200) =>
	new Response(JSON.stringify(body), { status })

const refusal = (text: string, status = 417) =>
	reply(
		{ _server_messages: JSON.stringify([JSON.stringify({ message: text })]) },
		status
	)

const fetchMock = vi.fn()

// Answer each request by the endpoint it names.
const serve = (routes: Record<string, (init: RequestInit) => Response>) => {
	fetchMock.mockImplementation(async (url: string, init: RequestInit) => {
		const path = decodeURIComponent(url)
		const route = Object.keys(routes).find((key) => path.endsWith(key))
		if (!route) throw new Error(`unexpected request ${path}`)
		return routes[route](init)
	})
}

const calls = (suffix: string): RequestInit[] =>
	fetchMock.mock.calls
		.filter(([url]) => decodeURIComponent(url).endsWith(suffix))
		.map(([, init]) => init)

const videoFile = (size: number) =>
	new File([new Uint8Array(size)], 'lecture.mp4', { type: 'video/mp4' })

const videoRoutes = {
	init_media_upload: () => reply({ message: 'MA-2026-00001' }),
	put_media_chunk: () => reply({ message: { received_seqs: [] } }),
	complete_media_upload: () => reply({ message: 'MA-2026-00001' }),
}

beforeEach(() => {
	fetchMock.mockReset()
	vi.stubGlobal('fetch', fetchMock)
	window.csrf_token = 'token-1'
})

afterEach(() => {
	delete window.csrf_token
})

describe('uploadVideo', () => {
	it('sends 13 MiB as parts of 6, 6 and 1 MiB, numbered from 0', async () => {
		serve(videoRoutes)
		const sent: number[] = []

		const result = await uploadVideo(videoFile(13 * MIB), ({ sentBytes }) =>
			sent.push(sentBytes)
		)

		expect(result).toEqual({ asset: 'MA-2026-00001' })
		expect(CHUNK_BYTES).toBe(6 * MIB)
		const forms = calls('put_media_chunk').map((init) => init.body as FormData)
		expect(forms.map((form) => form.get('seq'))).toEqual(['0', '1', '2'])
		expect(forms.map((form) => (form.get('file') as File).size)).toEqual([
			6 * MIB,
			6 * MIB,
			MIB,
		])
		expect(forms.map((form) => form.get('asset'))).toEqual(
			Array(3).fill('MA-2026-00001')
		)
		expect(sent).toEqual([0, 6 * MIB, 12 * MIB, 13 * MIB])
		expect(calls('complete_media_upload')).toHaveLength(1)
	})

	it('sends no empty part when the size is a multiple of the part size', async () => {
		serve(videoRoutes)

		await uploadVideo(videoFile(12 * MIB), () => {})

		expect(calls('put_media_chunk')).toHaveLength(2)
	})

	it('posts on the session cookie with the CSRF token', async () => {
		serve(videoRoutes)

		await uploadVideo(videoFile(10), () => {})

		const [init] = calls('init_media_upload')
		expect(init.method).toBe('POST')
		expect(init.credentials).toBe('include')
		expect(init.headers).toMatchObject({ 'X-Frappe-CSRF-Token': 'token-1' })
		expect(JSON.parse(init.body as string)).toEqual({
			file_name: 'lecture.mp4',
			total_size: 10,
			content_type: 'video/mp4',
		})
		// The browser has to write the multipart boundary itself.
		expect(calls('put_media_chunk')[0].headers).not.toHaveProperty(
			'Content-Type'
		)
	})

	it('rejects with the server message and sends nothing further', async () => {
		serve({
			...videoRoutes,
			put_media_chunk: () => refusal('A chunk may be at most <b>6</b> bytes.'),
		})

		await expect(uploadVideo(videoFile(13 * MIB), () => {})).rejects.toThrow(
			'A chunk may be at most 6 bytes.'
		)
		expect(calls('put_media_chunk')).toHaveLength(1)
		expect(calls('complete_media_upload')).toHaveLength(0)
	})

	it('reads the exception line when there are no server messages', async () => {
		serve({
			init_media_upload: () =>
				reply(
					{ exception: 'frappe.PermissionError: You may not upload media.' },
					403
				),
		})

		await expect(uploadVideo(videoFile(10), () => {})).rejects.toMatchObject({
			message: 'You may not upload media.',
			status: 403,
		})
	})

	it('explains a refusal that carries no JSON', async () => {
		serve({
			init_media_upload: () => new Response('<html>', { status: 413 }),
		})

		await expect(uploadVideo(videoFile(10), () => {})).rejects.toThrow(
			'This file is larger than the server accepts.'
		)
	})

	it('hands the abort signal to every request', async () => {
		serve(videoRoutes)
		const controller = new AbortController()

		await uploadVideo(videoFile(10), () => {}, { signal: controller.signal })

		expect(fetchMock.mock.calls.map(([, init]) => init.signal)).toEqual(
			Array(3).fill(controller.signal)
		)
	})
})

describe('videoContentType', () => {
	it.each([
		['a.mp4', 'video/mp4', 'video/mp4'],
		['a.mkv', '', 'video/x-matroska'],
		['a.M4V', 'video/x-m4v', 'video/mp4'],
		['a.mov', '', 'video/quicktime'],
		['a.webm', 'video/webm', 'video/webm'],
	])('names %s (%s) as %s', (name, type, expected) => {
		expect(videoContentType({ name, type })).toBe(expected)
	})
})

describe('uploadDocument', () => {
	const routes = {
		upload_file: () =>
			reply({ message: { file_url: '/private/files/a.docx' } }),
		create_document_asset: () => reply({ message: 'DA-2026-00001' }),
		'LMS Document Asset/DA-2026-00001': () =>
			reply({ data: { status: 'Converting', kind: 'office' } }),
	}
	const file = new File(['x'], 'a.docx')

	it('uploads a private file, wraps it and reads back its kind', async () => {
		serve(routes)

		await expect(uploadDocument(file)).resolves.toEqual({
			asset: 'DA-2026-00001',
			kind: 'office',
		})

		const form = calls('upload_file')[0].body as FormData
		expect(form.get('is_private')).toBe('1')
		expect((form.get('file') as File).name).toBe('a.docx')
		expect(
			JSON.parse(calls('create_document_asset')[0].body as string)
		).toEqual({ file_url: '/private/files/a.docx', allow_download: 0 })
	})

	it('passes allow_download when asked to', async () => {
		serve(routes)

		await uploadDocument(file, true)

		expect(
			JSON.parse(calls('create_document_asset')[0].body as string)
		).toMatchObject({ allow_download: 1 })
	})

	it('rejects with the server message when the file is refused', async () => {
		serve({
			...routes,
			create_document_asset: () => refusal('Not a supported document.'),
		})

		await expect(uploadDocument(file)).rejects.toThrow(
			'Not a supported document.'
		)
	})
})

describe('pollAsset', () => {
	const states = (...answers: (Response | Error)[]) => {
		for (const answer of answers) {
			if (answer instanceof Error) fetchMock.mockRejectedValueOnce(answer)
			else fetchMock.mockResolvedValueOnce(answer)
		}
	}
	const row = (status: string, error?: string) =>
		reply({ data: { status, error } })
	const poll = (signal?: AbortSignal) =>
		pollAsset('LMS Media Asset', 'MA-2026-00001', { intervalMs: 0, signal })

	it('reads the resource until it is Ready', async () => {
		states(row('Uploaded'), row('Processing'), row('Ready'))

		await expect(poll()).resolves.toMatchObject({ status: 'Ready' })

		expect(fetchMock).toHaveBeenCalledTimes(3)
		expect(fetchMock.mock.calls[0][0]).toBe(
			'/api/resource/LMS%20Media%20Asset/MA-2026-00001'
		)
		expect(fetchMock.mock.calls[0][1].credentials).toBe('include')
	})

	it('rejects with the asset error when the conversion Failed', async () => {
		states(row('Processing'), row('Failed', 'ffmpeg exited with 1'))

		await expect(poll()).rejects.toThrow('ffmpeg exited with 1')
		expect(fetchMock).toHaveBeenCalledTimes(2)
	})

	it('rides out a dropped connection and a gateway error', async () => {
		states(
			new TypeError('Failed to fetch'),
			new Response('', { status: 502 }),
			row('Ready')
		)

		await expect(poll()).resolves.toMatchObject({ status: 'Ready' })
	})

	it('gives up after five failures in a row', async () => {
		fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))

		await expect(poll()).rejects.toThrow('Failed to fetch')
		expect(fetchMock).toHaveBeenCalledTimes(5)
	})

	it('does not retry a refused read', async () => {
		states(refusal('Not permitted.', 403))

		await expect(poll()).rejects.toThrow('Not permitted.')
		expect(fetchMock).toHaveBeenCalledTimes(1)
	})

	it('stops waiting when aborted between reads', async () => {
		const controller = new AbortController()
		fetchMock.mockImplementation(async () => {
			setTimeout(() => controller.abort())
			return row('Processing')
		})

		await expect(
			pollAsset('LMS Media Asset', 'MA-2026-00001', {
				signal: controller.signal,
				intervalMs: 60_000,
			})
		).rejects.toMatchObject({ name: 'AbortError' })
		expect(fetchMock).toHaveBeenCalledTimes(1)
	})
})
