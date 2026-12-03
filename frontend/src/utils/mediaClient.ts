const PLAYLIST_ENDPOINT =
	'/api/method/lms.lms.api_media.get_media_playlist'

// The rewritten master playlist names every variant/key/segment as a
// root-relative /api/method URL. A blob URL has no usable base for resolving
// those, so absolutize them against the site origin before the blob is handed
// to hls.js.
const ABSOLUTE_PREFIX = `${window.location.origin}/api/method/lms.lms.api_media.`
const ROOT_RELATIVE_PREFIX = '/api/method/lms.lms.api_media.'

export const HLS_MIME = 'application/vnd.apple.mpegurl'

export const isAuthFailure = (error: unknown): boolean =>
	!!error &&
	typeof error === 'object' &&
	((error as { status?: unknown }).status === 401 ||
		(error as { status?: unknown }).status === 403)

export const errorMessage = (error: unknown): string => {
	if (isAuthFailure(error)) {
		return __(
			'You do not have permission to play this video. Reload the page and try again.'
		)
	}
	return __('This video could not be loaded. Try again in a moment.')
}

/**
 * Fetch the asset's master playlist text from `get_media_playlist`.
 *
 * Not frappe-ui's `call`: that posts and parses JSON, while this endpoint is a
 * GET returning raw m3u8 text, and preview assets must work for anonymous
 * visitors on the same session cookie. A non-2xx frappe response carries the
 * status (401/403 for expired-or-refused playback) on the thrown error so the
 * caller can decide to re-mint exactly once.
 */
export async function fetchMediaPlaylist(
	asset: string,
	{ bust = '' }: { bust?: string } = {}
): Promise<string> {
	const url = new URL(PLAYLIST_ENDPOINT, window.location.origin)
	url.searchParams.set('asset', asset)
	if (bust) url.searchParams.set('r', bust)

	const response = await fetch(url, {
		headers: { Accept: `${HLS_MIME}, text/plain, */*` },
	})
	if (!response.ok) {
		const error: Error & { status?: number } = new Error(
			`get_media_playlist failed with ${response.status}`
		)
		error.status = response.status
		throw error
	}
	const text = await response.text()
	if (!text.trimStart().startsWith('#EXTM3U')) {
		throw new Error('get_media_playlist did not return a playlist')
	}
	return text
}

/**
 * Absolutize a rewritten playlist's root-relative endpoint URLs and wrap the
 * text in an object URL hls.js (or a native HLS <video>) can load as its
 * source.
 */
export function playlistObjectUrl(playlistText: string): string {
	const absolute = playlistText.split(ROOT_RELATIVE_PREFIX).join(ABSOLUTE_PREFIX)
	return URL.createObjectURL(new Blob([absolute], { type: HLS_MIME }))
}
