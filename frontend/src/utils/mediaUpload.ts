// Browser side of the protected media pipeline: send a picked file to the
// upload endpoints (lms/lms/api_media.py, lms/lms/api_documents.py) and wait for
// the server to finish converting it. Same-origin `fetch` on the session cookie,
// like utils/mediaClient.

// One part of a chunked video upload; MAX_CHUNK_BYTES on the server.
export const CHUNK_BYTES = 6 * 1024 * 1024
export const POLL_INTERVAL_MS = 3000
// Consecutive status reads that may fail before the wait is given up.
const MAX_POLL_FAILURES = 5

export type DocumentKind = 'pdf' | 'image' | 'office' | 'html'
export type AssetDoctype = 'LMS Media Asset' | 'LMS Document Asset'

export type AssetRow = {
	status: string
	error?: string | null
	kind?: DocumentKind
}

export type UploadProgress = {
	sentBytes: number
	totalBytes: number
	asset: string
}

type RequestOptions = { signal?: AbortSignal }
type PollOptions = RequestOptions & { intervalMs?: number }
type HttpError = Error & { status?: number }

// The three containers init_media_upload accepts. Browsers often report no MIME
// type, or a vendor one, for .mkv and .m4v, so the extension decides then.
const VIDEO_TYPES: Record<string, string> = {
	mp4: 'video/mp4',
	m4v: 'video/mp4',
	mov: 'video/quicktime',
	mkv: 'video/x-matroska',
}

export const fileExtension = (name: string): string =>
	name.includes('.') ? name.slice(name.lastIndexOf('.') + 1).toLowerCase() : ''

export function videoContentType(file: { name: string; type: string }): string {
	if (Object.values(VIDEO_TYPES).includes(file.type)) return file.type
	// An unsupported type goes through as it is: the server names it when it
	// refuses, before any bytes are sent.
	return VIDEO_TYPES[fileExtension(file.name)] ?? file.type
}

const plainText = (html: string): string =>
	html
		.replace(/<br\s*\/?>/gi, ' ')
		.replace(/<[^>]*>/g, '')
		.trim()

// Frappe answers a failed call with `_server_messages`, a JSON list of JSON
// strings, or only `exception` ("module.ErrorClass: message").
function messageFrom(body: {
	_server_messages?: string
	exception?: string
}): string {
	try {
		const messages = (JSON.parse(body._server_messages || '[]') as string[])
			.map((entry) => plainText(JSON.parse(entry).message || ''))
			.filter(Boolean)
		if (messages.length) return messages.join(' ')
	} catch {
		// A malformed list leaves `exception` as the next best description.
	}
	const exception = body.exception ?? ''
	const colon = exception.indexOf(':')
	return colon === -1 ? '' : plainText(exception.slice(colon + 1))
}

const statusMessage = (status: number): string => {
	if (status === 413) return __('This file is larger than the server accepts.')
	return __('The server answered {0}. Try again.').format(String(status))
}

async function serverError(response: Response): Promise<HttpError> {
	let message = ''
	try {
		message = messageFrom(await response.json())
	} catch {
		// A proxy's HTML error page: the status is all there is to report.
	}
	return Object.assign(
		new Error(message || statusMessage(response.status)),
		{ status: response.status }
	)
}

async function request<T>(url: string, init: RequestInit): Promise<T> {
	const response = await fetch(url, {
		...init,
		credentials: 'include',
		headers: {
			Accept: 'application/json',
			'X-Frappe-CSRF-Token': window.csrf_token || '',
			...(init.headers as Record<string, string> | undefined),
		},
	})
	if (!response.ok) throw await serverError(response)
	return (await response.json()) as T
}

// A FormData body sets its own multipart Content-Type; anything else is JSON.
async function post<T>(
	method: string,
	body: FormData | Record<string, unknown>,
	signal?: AbortSignal
): Promise<T> {
	const isForm = body instanceof FormData
	const { message } = await request<{ message: T }>(`/api/method/${method}`, {
		method: 'POST',
		body: isForm ? body : JSON.stringify(body),
		headers: isForm ? {} : { 'Content-Type': 'application/json' },
		signal,
	})
	return message
}

async function readAsset(
	doctype: AssetDoctype,
	asset: string,
	signal?: AbortSignal
): Promise<AssetRow> {
	const url = `/api/resource/${encodeURIComponent(
		doctype
	)}/${encodeURIComponent(asset)}`
	const { data } = await request<{ data: AssetRow }>(url, {
		method: 'GET',
		signal,
	})
	return data
}

/**
 * Upload a video in CHUNK_BYTES parts and start its HLS conversion. Resolves
 * once the server has the whole file; `pollAsset` waits for the conversion.
 */
export async function uploadVideo(
	file: File,
	onProgress: (progress: UploadProgress) => void,
	{ signal }: RequestOptions = {}
): Promise<{ asset: string }> {
	const asset = await post<string>(
		'lms.lms.api_media.init_media_upload',
		{
			file_name: file.name,
			total_size: file.size,
			content_type: videoContentType(file),
		},
		signal
	)
	onProgress({ sentBytes: 0, totalBytes: file.size, asset })

	for (let seq = 0; seq * CHUNK_BYTES < file.size; seq++) {
		const start = seq * CHUNK_BYTES
		const end = Math.min(start + CHUNK_BYTES, file.size)
		const form = new FormData()
		form.append('asset', asset)
		form.append('seq', String(seq))
		form.append('file', file.slice(start, end), file.name)
		await post('lms.lms.api_media.put_media_chunk', form, signal)
		onProgress({ sentBytes: end, totalBytes: file.size, asset })
	}

	await post('lms.lms.api_media.complete_media_upload', { asset }, signal)
	return { asset }
}

/**
 * Upload a document as a private File and wrap it into a protected asset. The
 * server decides the kind from the file's content, not its name.
 */
export async function uploadDocument(
	file: File,
	allowDownload = false,
	{ signal }: RequestOptions = {}
): Promise<{ asset: string; kind: DocumentKind }> {
	const form = new FormData()
	form.append('file', file, file.name)
	form.append('is_private', '1')
	const { file_url } = await post<{ file_url: string }>(
		'upload_file',
		form,
		signal
	)

	const asset = await post<string>(
		'lms.lms.api_documents.create_document_asset',
		{ file_url, allow_download: allowDownload ? 1 : 0 },
		signal
	)
	// create_document_asset returns only the name; the kind is on the row.
	const { kind } = await readAsset('LMS Document Asset', asset, signal)
	return { asset, kind: kind as DocumentKind }
}

const wait = (ms: number, signal?: AbortSignal): Promise<void> =>
	new Promise((resolve, reject) => {
		const abort = () => {
			clearTimeout(timer)
			reject(new DOMException('Aborted', 'AbortError'))
		}
		const timer = setTimeout(() => {
			signal?.removeEventListener('abort', abort)
			resolve()
		}, ms)
		if (signal?.aborted) abort()
		else signal?.addEventListener('abort', abort, { once: true })
	})

// A dropped connection (fetch rejects with TypeError), a restarting server or a
// rate limit says nothing about the conversion itself.
const isTransient = (error: unknown): boolean => {
	if (error instanceof TypeError) return true
	const status = (error as HttpError | null)?.status
	return status !== undefined && (status === 429 || status >= 500)
}

/**
 * Wait until the asset is Ready; reject with the asset's error text if its
 * conversion Failed. No deadline: transcoding a long lecture takes hours, and
 * the caller's `signal` is how the wait is given up.
 */
export async function pollAsset(
	doctype: AssetDoctype,
	asset: string,
	{ signal, intervalMs = POLL_INTERVAL_MS }: PollOptions = {}
): Promise<AssetRow> {
	let failures = 0
	for (;;) {
		let row: AssetRow | null = null
		try {
			row = await readAsset(doctype, asset, signal)
			failures = 0
		} catch (error) {
			if (!isTransient(error) || ++failures >= MAX_POLL_FAILURES) throw error
		}
		if (row?.status === 'Ready') return row
		if (row?.status === 'Failed') {
			throw new Error(row.error || __('The file could not be converted.'))
		}
		await wait(intervalMs, signal)
	}
}
