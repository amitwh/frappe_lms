import { ref, toValue, type Ref } from 'vue'
// The one auth check the playlist fetch uses: a 401/403-shaped error says the
// session or the entitlement refused this fetch, and the player answers the
// same way it answers a refused playlist — one retry, then silence.
import { isAuthFailure } from '@/utils/mediaClient'

const CAPTIONS_ENDPOINT = '/api/method/lms.lms.api_media.get_media_captions'

/** One caption track of a media asset, as the gated listing describes it. */
export interface MediaCaptionTrack {
	language_code: string
	label: string
	/** Fully-qualified gated URL, valid 300 s (the playback token rides in it). */
	url: string
}

/** What `useCaptions` hands the player. */
export interface MediaCaptions {
	tracks: Ref<MediaCaptionTrack[]>
	/** The active language's code, or null while captions are off. */
	active: Ref<string | null>
	/** `select(null)` turns captions off. */
	select: (lang: string | null) => void
	/**
	 * Fetch the asset's caption list. Starts captions off; fails soft — any
	 * endpoint error leaves no tracks (no menu) and never throws.
	 */
	load: () => Promise<void>
	/**
	 * Re-fetch the list so a menu opened late in the video gets URLs minted
	 * now — the ones from `load` die with their 300 s token. A failed
	 * refresh keeps the last-known tracks and the current selection (as
	 * long as its language is still listed); stale entries beat no menu.
	 */
	refresh: () => Promise<void>
}

/**
 * Fetch the asset's caption listing from `get_media_captions`.
 *
 * Plain `fetch` on the session cookie, the way `fetchMediaPlaylist` works:
 * the endpoint is a GET answering a werkzeug Response whose body is the JSON
 * array as text, so the body is read with `response.text()` and parsed here.
 * A non-2xx response throws with the status attached so the caller can tell
 * an auth refusal (401/403) from any other failure.
 */
export async function fetchMediaCaptions(
	asset: string
): Promise<MediaCaptionTrack[]> {
	const url = new URL(CAPTIONS_ENDPOINT, window.location.origin)
	url.searchParams.set('asset', asset)
	const response = await fetch(url, {
		headers: { Accept: 'application/json, */*' },
	})
	if (!response.ok) {
		const error: Error & { status?: number } = new Error(
			`get_media_captions failed with ${response.status}`
		)
		error.status = response.status
		throw error
	}
	const listing: unknown = JSON.parse(await response.text())
	return Array.isArray(listing) ? (listing as MediaCaptionTrack[]) : []
}

/**
 * Caption state for one protected video: the asset's tracks, which language
 * is on (none by default), and the gated listing fetch that feeds them.
 *
 * Standalone mounts (editor previews and other pages without entitlements)
 * are served by the fail-soft contract: the endpoint refusing — even after
 * the one auth-failure retry the player's remint flow uses — simply leaves
 * `tracks` empty, which renders no CC button and no menu anywhere.
 */
export function useCaptions(asset: string | Ref<string>): MediaCaptions {
	const tracks = ref<MediaCaptionTrack[]>([])
	const active = ref<string | null>(null)

	const select = (lang: string | null): void => {
		// A language the listing never offered is not selectable.
		if (lang !== null && !tracks.value.some((t) => t.language_code === lang)) {
			return
		}
		active.value = lang
	}

	// Apply a load's outcome only while its asset is still the one shown: a
	// quick A→B switch leaves A's load in flight, and a slower stale answer
	// must never overwrite B's menu with A's languages.
	const isCurrent = (name: string): boolean => name === toValue(asset)

	const apply = (name: string, listing: MediaCaptionTrack[] | null): void => {
		if (!isCurrent(name)) return
		tracks.value = listing ?? []
	}

	const load = async (): Promise<void> => {
		const name = toValue(asset)
		if (!name) return
		// Every load starts captions off: a reload, like an asset change, is
		// a fresh video from the learner's seat.
		active.value = null
		try {
			apply(name, await fetchMediaCaptions(name))
		} catch (error) {
			if (!isAuthFailure(error)) {
				apply(name, null)
				return
			}
			// One retry for a refused listing — the same once-only budget the
			// player gives a refused playlist — then silence.
			try {
				apply(name, await fetchMediaCaptions(name))
			} catch {
				apply(name, null)
			}
		}
	}

	const refresh = async (): Promise<void> => {
		const name = toValue(asset)
		if (!name) return
		try {
			const listing = await fetchMediaCaptions(name)
			if (!isCurrent(name)) return
			tracks.value = listing
			// The selection survives a refresh only while its language is
			// still listed; a track the asset dropped turns captions off.
			if (
				active.value !== null &&
				!listing.some((t) => t.language_code === active.value)
			) {
				active.value = null
			}
		} catch {
			// Fail soft on the refresh: the learner keeps the last-known
			// entries and the button — only the URLs may lag behind.
		}
	}

	return { tracks, active, select, load, refresh }
}
