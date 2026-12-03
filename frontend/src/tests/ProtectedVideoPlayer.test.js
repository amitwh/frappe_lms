import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// hls.js is mocked at the class boundary: the player only ever touches the
// default export (constructor, isSupported, Events, ErrorTypes) and instance
// methods, so a fake class exercising exactly those stands in for the library.
const hlsInstances = vi.hoisted(() => [])
// Tests for Safari's native engine flip this to false (no MSE on iOS); tests
// for a fatal error before the first parse flip autoParse to false so
// loadSource stays silent and the attach promise has nothing to settle on.
const hlsState = vi.hoisted(() => ({ mseSupported: true, autoParse: true }))

vi.mock('hls.js', () => {
	class MockHls {
		constructor(config) {
			this.config = config
			this.handlers = {}
			this.source = null
			this.media = null
			this.destroyed = false
			hlsInstances.push(this)
		}

		static isSupported() {
			return hlsState.mseSupported
		}

		static get Events() {
			return { ERROR: 'error', MANIFEST_PARSED: 'manifestParsed' }
		}

		static get ErrorTypes() {
			return { NETWORK_ERROR: 'networkError', MEDIA_ERROR: 'mediaError' }
		}

		on(event, handler) {
			this.handlers[event] ||= []
			this.handlers[event].push(handler)
		}

		once(event, handler) {
			this.on(event, handler)
		}

		off() {}

		emit(event, data) {
			this.handlers[event].forEach((handler) => handler(event, data))
		}

		attachMedia(media) {
			this.media = media
		}

		loadSource(url) {
			this.source = url
			// The real library parses a master playlist asynchronously; firing
			// this synchronously lets tests observe the attached source without
			// timers. autoParse=false simulates a source that never parses
			// (e.g. codecs the browser cannot decode).
			if (hlsState.autoParse !== false) this.emit('manifestParsed', {})
		}

		stopLoad() {}

		startLoad() {}

		recoverMediaError() {}

		destroy() {
			this.destroyed = true
		}
	}
	return { default: MockHls }
})

// The playlist fetch is mocked at the module boundary, one queued outcome per
// call; entries without an `ok` succeed with `text`. The vi.fn handle is kept
// on the hoisted object so a test can override one call with a promise it
// settles by hand (the unmount race).
const playlistMock = vi.hoisted(() => ({
	text: '#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=800000\n/api/method/lms.lms.api_media.get_media_playlist_file?asset=MA-2026-00001&name=v0.m3u8&pt=token-one\n',
	queue: [],
	calls: [],
	fetch: null,
}))

vi.mock('@/utils/mediaClient', async (importOriginal) => ({
	...(await importOriginal()),
	fetchMediaPlaylist: (playlistMock.fetch = vi.fn(async (asset) => {
		playlistMock.calls.push(asset)
		const next = playlistMock.queue.shift() ?? {
			ok: true,
			text: playlistMock.text,
		}
		if (!next.ok) {
			const error = new Error('playback denied')
			error.status = next.status
			throw error
		}
		return next.text
	})),
}))

import ProtectedVideoPlayer from '@/components/ProtectedVideoPlayer.vue'

const PLAYLIST_MASTER = playlistMock.text

const userResource = {
	data: { full_name: 'Asha Kamath', email: 'asha@example.com' },
}

let blobCount = 0

// Mirrors setup.ts's global __ (with the {0} format contract) for template
// expressions, the way translation.js provides it app-wide in production.
const translate = (message) =>
	!/{\d+}/.test(message)
		? message
		: {
				format: (...args) =>
					message.replace(/{(\d+)}/g, (match, index) =>
						args[Number(index)] === undefined
							? match
							: String(args[Number(index)])
					),
		  }

const mountPlayer = (props = {}, options = {}) =>
	mount(ProtectedVideoPlayer, {
		props: { asset: 'MA-2026-00001', ...props },
		global: {
			provide: { $user: userResource },
			mocks: { __: translate },
			...options.global,
		},
	})

// Safari's answers: no MSE, but native HLS support. jsdom reports neither —
// canPlayType returns '' — so the test supplies both signals itself.
const forceNativeHls = () => ({
	canPlayType: vi
		.spyOn(HTMLMediaElement.prototype, 'canPlayType')
		.mockReturnValue('maybe'),
	load: vi
		.spyOn(HTMLMediaElement.prototype, 'load')
		.mockImplementation(() => {}),
})

beforeEach(() => {
	playlistMock.queue = []
	playlistMock.calls = []
	hlsInstances.length = 0
	hlsState.mseSupported = true
	hlsState.autoParse = true
	blobCount = 0
	// jsdom does not implement the object-URL factory; the player only needs
	// opaque unique strings it can hand to hls.js and later revoke.
	URL.createObjectURL = vi.fn(() => `blob:mock-${++blobCount}`)
	URL.revokeObjectURL = vi.fn()
})

afterEach(() => {
	vi.useRealTimers()
	document.body.innerHTML = ''
})

describe('ProtectedVideoPlayer', () => {
	it('test_watermark_renders_identity_and_aria_hidden', async () => {
		vi.useFakeTimers()
		const wrapper = mountPlayer()
		await flushPromises()
		await flushPromises()

		const watermark = wrapper.get('[data-wm]')
		expect(watermark.attributes('aria-hidden')).toBe('true')
		expect(watermark.classes()).toContain('pointer-events-none')
		expect(watermark.text()).toContain('Asha Kamath')
		expect(watermark.text()).toContain('asha@example.com')
		// Visible but faint: the overlay sits near the ceiling of "legible in a
		// screen recording, unobtrusive live".
		expect(Number(watermark.element.style.opacity)).toBeLessThanOrEqual(
			0.081
		)
		expect(Number(watermark.element.style.opacity)).toBeGreaterThan(0.05)

		// The watermark drifts among the five anchored positions on a timer and
		// never repeats the anchor it currently occupies.
		const anchors = new Set([watermark.attributes('data-wm-pos')])
		for (let tick = 0; tick < 4; tick++) {
			const before = watermark.attributes('data-wm-pos')
			await vi.advanceTimersByTimeAsync(30_000)
			const after = watermark.attributes('data-wm-pos')
			expect(Number(after)).toBeGreaterThanOrEqual(0)
			expect(Number(after)).toBeLessThanOrEqual(4)
			expect(after).not.toBe(before)
			anchors.add(after)
		}
		wrapper.unmount()
	})

	it('test_no_native_controls', async () => {
		const wrapper = mountPlayer()
		await flushPromises()
		await flushPromises()

		const video = wrapper.get('video').element
		expect(video.hasAttribute('controls')).toBe(false)
		expect(video.hasAttribute('disablepictureinpicture')).toBe(true)

		const event = new Event('contextmenu', {
			bubbles: true,
			cancelable: true,
		})
		video.dispatchEvent(event)
		expect(event.defaultPrevented).toBe(true)

		// Right-clicking the control bar is covered too: the handler sits on
		// the player root as well as the video.
		const rootEvent = new Event('contextmenu', { cancelable: true })
		wrapper.get('[data-protected-video]').element.dispatchEvent(rootEvent)
		expect(rootEvent.defaultPrevented).toBe(true)
		wrapper.unmount()
	})

	it('test_speed_cap_enforced', async () => {
		const wrapper = mountPlayer()
		await flushPromises()
		await flushPromises()

		const select = wrapper.get('select')
		const options = [...select.element.options].map((option) =>
			Number(option.value)
		)
		expect(options.length).toBeGreaterThan(0)
		for (const value of options) {
			expect(value).toBeGreaterThanOrEqual(0.75)
			expect(value).toBeLessThanOrEqual(2)
		}

		wrapper.vm.setSpeed(4)
		await nextTick()
		expect(wrapper.vm.playbackRate).toBe(2)
		expect(Number(select.element.value)).toBe(2)

		wrapper.vm.setSpeed(0.25)
		await nextTick()
		expect(wrapper.vm.playbackRate).toBe(0.75)
		expect(Number(select.element.value)).toBe(0.75)
		wrapper.unmount()
	})

	it('test_remint_on_401', async () => {
		// The minted token has expired (or the playlist fetch itself was
		// refused): one re-mint, then the fresh source is swapped in.
		playlistMock.queue = [
			{ ok: false, status: 401 },
			{
				ok: true,
				text: PLAYLIST_MASTER.replace('token-one', 'token-two'),
			},
		]
		const wrapper = mountPlayer()
		await flushPromises()
		await flushPromises()

		expect(playlistMock.calls).toEqual(['MA-2026-00001', 'MA-2026-00001'])
		expect(hlsInstances).toHaveLength(1)
		expect(hlsInstances[0].source).toContain('blob:mock-')
		// The second fetch's playlist text (with the fresh token) is what got
		// blobbed and handed to hls.js.
		const blobText = URL.createObjectURL.mock.calls[0][0]
		await expect(blobText.text()).resolves.toContain('token-two')
		expect(wrapper.vm.status).toBe('ready')
		wrapper.unmount()
	})

	it('test_remint_exhausted_surfaces_error_state', async () => {
		playlistMock.queue = [
			{ ok: false, status: 403 },
			{ ok: false, status: 403 },
		]
		const wrapper = mountPlayer()
		await flushPromises()
		await flushPromises()

		// One re-mint, never a third mint attempt.
		expect(playlistMock.calls).toHaveLength(2)
		expect(wrapper.vm.status).toBe('error')
		expect(wrapper.get('[role="alert"]').text()).not.toBe('')
		wrapper.unmount()
	})

	it('test_remint_on_hls_fatal_auth_error', async () => {
		playlistMock.queue = [{ ok: true, text: PLAYLIST_MASTER }]
		const wrapper = mountPlayer()
		await flushPromises()
		await flushPromises()

		// Mid-playback token expiry: a variant/segment fetch comes back 403.
		playlistMock.queue = [
			{
				ok: true,
				text: PLAYLIST_MASTER.replace('token-one', 'token-three'),
			},
		]
		hlsInstances[0].emit('error', {
			fatal: true,
			type: 'networkError',
			response: { code: 403 },
		})
		await flushPromises()
		await flushPromises()

		expect(playlistMock.calls).toHaveLength(2)
		expect(hlsInstances).toHaveLength(1)
		// The swap kept the same hls instance and loaded the re-minted source.
		const blobs = URL.createObjectURL.mock.calls.map(([blob]) => blob)
		expect(blobs).toHaveLength(2)
		await expect(blobs[1].text()).resolves.toContain('token-three')
		expect(wrapper.vm.status).toBe('ready')
		wrapper.unmount()
	})

	it('test_hls_fatal_before_parse_rejects_attach_and_try_again_works', async () => {
		// Chromium without H.264: the manifest never parses and hls.js raises
		// a fatal error while the attach promise — and `minting` — are still
		// held. The rejection must release them so the error state renders and
		// Try again can mint again (a stuck `minting` would make its
		// mintAndAttach return at the first line, forever).
		hlsState.autoParse = false
		playlistMock.queue = [{ ok: true, text: PLAYLIST_MASTER }]
		const wrapper = mountPlayer()
		await flushPromises()
		await flushPromises()

		hlsInstances[0].emit('error', {
			fatal: true,
			type: 'mediaError',
			details: 'manifestIncompatibleCodecsError',
		})
		await flushPromises()
		await flushPromises()

		expect(wrapper.vm.status).toBe('error')
		expect(wrapper.get('[role="alert"]').text()).not.toBe('')

		// Try again mints a second time — only possible because the rejected
		// attach released `minting` — and this source parses.
		hlsState.autoParse = true
		playlistMock.queue = [{ ok: true, text: PLAYLIST_MASTER }]
		wrapper.get('[role="alert"] button').trigger('click')
		await flushPromises()
		await flushPromises()

		expect(playlistMock.calls).toHaveLength(2)
		expect(wrapper.vm.status).toBe('ready')
		expect(hlsInstances).toHaveLength(1)
		wrapper.unmount()
	})

	it('test_hls_auth_fatal_before_parse_remints_once', async () => {
		// A refused playlist fetch (expired token) before the first parse: the
		// attach rejection carries the 403, so the once-only re-mint budget in
		// mintAndAttach applies on the hls.js path exactly as on the native
		// one, and the re-minted source swaps in on the same instance.
		hlsState.autoParse = false
		playlistMock.queue = [
			{ ok: true, text: PLAYLIST_MASTER },
			{
				ok: true,
				text: PLAYLIST_MASTER.replace('token-one', 'token-two'),
			},
		]
		const wrapper = mountPlayer()
		await flushPromises()
		await flushPromises()

		hlsInstances[0].emit('error', {
			fatal: true,
			type: 'networkError',
			response: { code: 403 },
		})
		// The re-mint's attach runs on the next microtasks; its source parses.
		hlsState.autoParse = true
		await flushPromises()
		await flushPromises()

		expect(playlistMock.calls).toHaveLength(2)
		expect(hlsInstances).toHaveLength(1)
		const blobs = URL.createObjectURL.mock.calls.map(([blob]) => blob)
		expect(blobs).toHaveLength(2)
		await expect(blobs[1].text()).resolves.toContain('token-two')
		expect(wrapper.vm.status).toBe('ready')
		wrapper.unmount()
	})

	it('test_remint_on_native_hls_attach_error', async () => {
		// iOS Safari: no MSE, so the blob plays through the native engine and
		// a refused segment (expired token) surfaces only as the video's
		// error event — here before the first frame, while the attach promise
		// is still settling and `minting` is held.
		const spies = forceNativeHls()
		hlsState.mseSupported = false
		playlistMock.queue = [
			{ ok: true, text: PLAYLIST_MASTER },
			{
				ok: true,
				text: PLAYLIST_MASTER.replace('token-one', 'token-two'),
			},
		]
		const wrapper = mountPlayer()
		await flushPromises()
		await flushPromises()

		wrapper.get('video').element.dispatchEvent(new Event('error'))
		await flushPromises()
		await flushPromises()

		// The rejection released the attach, one re-mint fired and its fresh
		// playlist became the new native source (still no hls.js instance).
		expect(playlistMock.calls).toHaveLength(2)
		const blobs = URL.createObjectURL.mock.calls.map(([blob]) => blob)
		expect(blobs).toHaveLength(2)
		await expect(blobs[1].text()).resolves.toContain('token-two')
		expect(hlsInstances).toHaveLength(0)

		// A second failure exhausts the once-only budget: the error state
		// renders and `minting` released, so Try again is not deadlocked.
		wrapper.get('video').element.dispatchEvent(new Event('error'))
		await flushPromises()
		await flushPromises()
		expect(wrapper.vm.status).toBe('error')
		expect(wrapper.get('[role="alert"]').text()).not.toBe('')

		wrapper.get('[role="alert"] button').trigger('click')
		await flushPromises()
		expect(playlistMock.calls).toHaveLength(3)

		wrapper.unmount()
		spies.canPlayType.mockRestore()
		spies.load.mockRestore()
	})

	it('test_remint_on_native_hls_playback_error', async () => {
		// Same engine, later failure: the attach had settled (metadata fired)
		// and playback was running when the token expired. The video's error
		// handler must run the same re-mint-once flow mid-playback.
		const spies = forceNativeHls()
		hlsState.mseSupported = false
		playlistMock.queue = [
			{ ok: true, text: PLAYLIST_MASTER },
			{
				ok: true,
				text: PLAYLIST_MASTER.replace('token-one', 'token-two'),
			},
		]
		const wrapper = mountPlayer()
		await flushPromises()
		await flushPromises()

		wrapper.get('video').element.dispatchEvent(new Event('loadedmetadata'))
		await flushPromises()
		expect(wrapper.vm.status).toBe('ready')

		wrapper.get('video').element.dispatchEvent(new Event('error'))
		await flushPromises()
		await flushPromises()

		expect(playlistMock.calls).toHaveLength(2)
		const blobs = URL.createObjectURL.mock.calls.map(([blob]) => blob)
		await expect(blobs[1].text()).resolves.toContain('token-two')

		// The budget is shared with the attach path: a second error during
		// the re-minted attach surfaces the error state, never a third mint.
		wrapper.get('video').element.dispatchEvent(new Event('error'))
		await flushPromises()
		await flushPromises()
		expect(playlistMock.calls).toHaveLength(2)
		expect(wrapper.vm.status).toBe('error')

		wrapper.unmount()
		spies.canPlayType.mockRestore()
		spies.load.mockRestore()
	})

	it('test_unmount_during_mint_does_not_construct_hls', async () => {
		// The mint fetch is still pending when the component unmounts (the
		// destroy hook sees a null hlsInstance); resolving it later must not
		// attach a source — the instance built against the detached video
		// would download the VOD with nothing left to destroy it.
		let resolveFetch
		playlistMock.fetch.mockImplementationOnce(
			() =>
				new Promise((resolve) => {
					resolveFetch = resolve
				})
		)
		const wrapper = mountPlayer()
		await flushPromises()

		wrapper.unmount()
		resolveFetch(PLAYLIST_MASTER)
		await flushPromises()
		await flushPromises()

		expect(hlsInstances).toHaveLength(0)
		expect(URL.createObjectURL.mock.calls).toHaveLength(0)
	})

	it('test_lessoncontent_renders_protected_video_block', async () => {
		// doMock (not the hoisted vi.mock) so the player's own tests above
		// keep the real component; the stub only replaces it for this render,
		// the way LessonContent's other child components are stubbed.
		vi.doMock('@/components/ProtectedVideoPlayer.vue', () => ({
			default: {
				props: ['asset', 'poster'],
				template:
					'<div data-testid="protected-video">{{ asset }}</div>',
			},
		}))
		const { default: LessonContent } = await import(
			'@/components/LessonContent.vue'
		)
		const wrapper = mount(LessonContent, {
			props: {
				content: '{{ ProtectedVideo("MA-2026-00042") }}',
			},
			global: {
				stubs: { Quiz: true },
			},
		})
		const player = wrapper.get('[data-testid="protected-video"]')
		expect(player.text()).toBe('MA-2026-00042')
		wrapper.unmount()
		vi.doUnmock('@/components/ProtectedVideoPlayer.vue')
	})
})
