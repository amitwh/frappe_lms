/**
 * Task 8 of the Phase 1 continuity plan: the protected video player grows a
 * CC menu wired to the gated caption endpoints. The list fetch is mocked at
 * the window.fetch boundary (the composable calls fetchMediaCaptions inside
 * itself, so a module-level mock of its own export could not intercept it,
 * and the cookie auth lives at exactly this boundary); the composable's real
 * tracks/active/select logic is exercised whole. hls.js stands in as a fake
 * class, the same harness protectedVideoResume.test.ts uses.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// hls.js is mocked at the class boundary, the stand-in ProtectedVideoPlayer
// tests use: the player only ever touches the default export and instance
// methods, so a fake class exercising exactly those stands in for the
// library. A mount needs a playlist to settle into the ready state the
// transport bar renders in, so the playlist fetch is mocked at its module
// boundary too — which also keeps it away from the window.fetch stub below.
const hlsInstances = vi.hoisted(() => [])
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

vi.mock('@/utils/mediaClient', async (importOriginal) => ({
	...(await importOriginal()),
	fetchMediaPlaylist: vi.fn(
		async () => '#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=800000\nv0.m3u8\n'
	),
}))

// The caption list comes back from window.fetch. A queued stand-in keyed on
// the captions URL: every queue entry is either `{ tracks }` (a 200 body) or
// `{ status }` (a refusal); an empty queue answers `[]`.
const captionFetch = vi.hoisted(() => ({
	calls: [] as string[],
	responses: [] as any[],
}))

vi.stubGlobal(
	'fetch',
	vi.fn(async (input: RequestInfo | URL) => {
		const url = typeof input === 'string' ? input : input.toString()
		if (!url.includes('get_media_captions')) {
			throw new Error(`unexpected fetch in caption test: ${url}`)
		}
		captionFetch.calls.push(url)
		const next = captionFetch.responses.shift()
		const status = next?.status ?? 200
		return {
			ok: status < 400,
			status,
			text: async () =>
				status < 400 ? JSON.stringify(next?.tracks ?? []) : 'refused',
		}
	})
)

// Mirrors src/translation.js: a message with {0}-style placeholders returns a
// formatter object, not a string.
const translateStub = (s: string) =>
	/{\d+}/.test(s)
		? {
				format: (...args: unknown[]) =>
					s.replace(/{(\d+)}/g, (match, index) =>
						args[Number(index)] === undefined
							? match
							: String(args[Number(index)])
					),
		  }
		: s

vi.stubGlobal('__', translateStub)

vi.mock('frappe-ui', () => ({
	Button: {
		name: 'Button',
		props: ['label', 'variant', 'loading', 'disabled'],
		template: `<button :aria-label="label"><slot name="prefix" /><slot name="icon" /><slot /><slot name="suffix" /></button>`,
	},
}))

vi.mock('@/stores/settings', () => ({
	useSettings: () => ({ settings: { data: {} } }),
}))

import ProtectedVideoPlayer from '@/components/ProtectedVideoPlayer.vue'

const TWO_TRACKS = [
	{
		language_code: 'en',
		label: 'English',
		url: '/api/method/lms.lms.api_media.get_media_caption?asset=MA-2026-00001&lang=en&pt=token-1',
	},
	{
		language_code: 'hi',
		label: 'हिन्दी',
		url: '/api/method/lms.lms.api_media.get_media_caption?asset=MA-2026-00001&lang=hi&pt=token-1',
	},
]

const mountPlayer = (props = {}) =>
	mount(ProtectedVideoPlayer, {
		props: { asset: 'MA-2026-00001', ...props },
		global: {
			provide: {
				$user: { data: { full_name: 'Asha', email: 'asha@example.com' } },
			},
			mocks: { __: translateStub },
		},
	})

let wrapper: VueWrapper | undefined

beforeEach(() => {
	captionFetch.calls.length = 0
	captionFetch.responses.length = 0
	URL.createObjectURL = vi.fn(() => 'blob:mock-playlist')
	URL.revokeObjectURL = vi.fn()
})

afterEach(() => {
	wrapper?.unmount()
	wrapper = undefined
	document.body.innerHTML = ''
})

describe('protected player caption menu', () => {
	it('noTrackActiveByDefault', async () => {
		captionFetch.responses = [{ tracks: TWO_TRACKS }]
		wrapper = mountPlayer()
		await flushPromises()
		await flushPromises()

		// The list loaded and the CC button is offered, but nothing is on:
		// captions start off until the learner picks a language.
		expect(captionFetch.calls).toHaveLength(1)
		expect(captionFetch.calls[0]).toContain('asset=MA-2026-00001')
		expect(wrapper.find('[data-cc-toggle]').exists()).toBe(true)
		expect(wrapper.find('video track').exists()).toBe(false)

		// A different asset restarts captions: the selection never carries
		// over, the new list loads, and again nothing is active.
		await wrapper.get('[data-cc-toggle]').trigger('click')
		await wrapper
			.get('[data-cc-menu]')
			.findAll('[role="menuitemradio"]')[1]
			.trigger('click')
		expect(wrapper.find('video track').exists()).toBe(true)

		captionFetch.responses = [
			{
				tracks: [
					{
						language_code: 'ta',
						label: 'தமிழ்',
						url: '/api/method/lms.lms.api_media.get_media_caption?asset=MA-2026-00002&lang=ta&pt=token-2',
					},
				],
			},
		]
		await wrapper.setProps({ asset: 'MA-2026-00002' })
		await flushPromises()
		await flushPromises()
		expect(captionFetch.calls).toHaveLength(2)
		expect(captionFetch.calls[1]).toContain('asset=MA-2026-00002')
		expect(wrapper.find('video track').exists()).toBe(false)
	})

	it('ccButtonHiddenWithoutTracks', async () => {
		captionFetch.responses = [{ tracks: [] }]
		wrapper = mountPlayer()
		await flushPromises()
		await flushPromises()

		// No caption tracks on the asset: no CC button, no menu, no track.
		expect(wrapper.find('[data-cc-toggle]').exists()).toBe(false)
		expect(wrapper.find('[data-cc-menu]').exists()).toBe(false)
		expect(wrapper.find('video track').exists()).toBe(false)
	})

	it('ccMenuListsLanguages', async () => {
		captionFetch.responses = [{ tracks: TWO_TRACKS }]
		wrapper = mountPlayer()
		await flushPromises()
		await flushPromises()

		// Closed until asked.
		expect(wrapper.find('[data-cc-menu]').exists()).toBe(false)
		await wrapper.get('[data-cc-toggle]').trigger('click')

		const items = wrapper
			.get('[data-cc-menu]')
			.findAll('[role="menuitemradio"]')
		expect(items.map((item) => item.text())).toEqual([
			'Off',
			'English',
			'हिन्दी',
		])
		// Off is the checked entry while captions are off.
		expect(items[0].attributes('aria-checked')).toBe('true')
		expect(items[1].attributes('aria-checked')).toBe('false')
	})

	it('selectingLanguageSetsTrackSrc', async () => {
		captionFetch.responses = [{ tracks: TWO_TRACKS }]
		wrapper = mountPlayer()
		await flushPromises()
		await flushPromises()

		await wrapper.get('[data-cc-toggle]').trigger('click')
		const hindi = wrapper
			.get('[data-cc-menu]')
			.findAll('[role="menuitemradio"]')[2]
		expect(hindi.attributes('aria-checked')).toBe('false')
		await hindi.trigger('click')

		// Exactly one track element, carrying the gated URL for the chosen
		// language — the browser fetches the VTT from that src on its own.
		const track = wrapper.get('video track')
		expect(track.attributes('kind')).toBe('subtitles')
		expect(track.attributes('src')).toBe(TWO_TRACKS[1].url)
		expect(track.attributes('srclang')).toBe('hi')
		expect(track.attributes('label')).toBe('हिन्दी')
		expect(wrapper.findAll('video track')).toHaveLength(1)

		// Selection closes the menu.
		expect(wrapper.find('[data-cc-menu]').exists()).toBe(false)

		// Re-opened, the chosen language is the checked entry.
		await wrapper.get('[data-cc-toggle]').trigger('click')
		expect(
			wrapper
				.get('[data-cc-menu]')
				.findAll('[role="menuitemradio"]')[2]
				.attributes('aria-checked')
		).toBe('true')

		// Switching languages re-creates the track with the new src.
		await wrapper
			.get('[data-cc-menu]')
			.findAll('[role="menuitemradio"]')[1]
			.trigger('click')
		expect(wrapper.get('video track').attributes('src')).toBe(TWO_TRACKS[0].url)
		expect(wrapper.get('video track').attributes('srclang')).toBe('en')

		// An outside pointer closes the menu and leaves the selection alone.
		await wrapper.get('[data-cc-toggle]').trigger('click')
		expect(wrapper.find('[data-cc-menu]').exists()).toBe(true)
		// A pointer on the button itself is not an outside click.
		await wrapper.get('[data-cc-toggle]').trigger('pointerdown')
		expect(wrapper.find('[data-cc-menu]').exists()).toBe(true)
		document.body.dispatchEvent(new Event('pointerdown', { bubbles: true }))
		await nextTick()
		expect(wrapper.find('[data-cc-menu]').exists()).toBe(false)
		expect(wrapper.get('video track').attributes('srclang')).toBe('en')

		// Off removes the track element again.
		await wrapper.get('[data-cc-toggle]').trigger('click')
		await wrapper
			.get('[data-cc-menu]')
			.findAll('[role="menuitemradio"]')[0]
			.trigger('click')
		expect(wrapper.find('video track').exists()).toBe(false)
	})

	it('emptyCaptionListFromAssetOmitsMenu', async () => {
		// The endpoint errors (server 500, not an auth refusal): captions fail
		// soft — no CC button, no menu, no error UI — and the player itself
		// stays playable.
		captionFetch.responses = [{ status: 500 }]
		wrapper = mountPlayer()
		await flushPromises()
		await flushPromises()
		expect(captionFetch.calls).toHaveLength(1)
		expect(wrapper.find('[data-cc-toggle]').exists()).toBe(false)
		expect(wrapper.find('[data-cc-menu]').exists()).toBe(false)
		expect(wrapper.find('[role="alert"]').exists()).toBe(false)
		expect(wrapper.find('video').exists()).toBe(true)
		wrapper.unmount()
		wrapper = undefined

		// A 403-class refusal takes the one retry (matching the playlist
		// remint flow) and then fails exactly as soft.
		captionFetch.calls.length = 0
		captionFetch.responses = [{ status: 403 }, { status: 403 }]
		const denied = mountPlayer()
		wrapper = denied
		await flushPromises()
		await flushPromises()
		expect(captionFetch.calls).toHaveLength(2)
		expect(denied.find('[data-cc-toggle]').exists()).toBe(false)
		expect(denied.find('[role="alert"]').exists()).toBe(false)
	})
})
