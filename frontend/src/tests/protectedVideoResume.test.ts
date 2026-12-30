/**
 * Task 2 of the Phase 1 continuity plan: the protected video player reports
 * watch progress to the tracker Lesson.vue provides (throttled to five
 * seconds, forced on pause and end) and resumes once at the stored pause
 * point, while Lesson.vue's DOM scan no longer mistakes the player's
 * ephemeral blob: source for a trackable video.
 */
import { flushPromises, mount, type VueWrapper, config, RouterLinkStub } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// hls.js is mocked at the class boundary, the same stand-in
// ProtectedVideoPlayer.test.js uses: the player only ever touches the default
// export and instance methods, so a fake class exercising exactly those
// stands in for the library. Tests for Safari's native engine flip
// mseSupported to false.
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

// The playlist fetch is mocked at the module boundary; the player only ever
// blobs this text and hands it to hls.js, so a minimal master stands in.
const playlistMock = vi.hoisted(() => ({
	text: '#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=800000\nv0.m3u8\n',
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

// The real skip guard stays wired in: the resume must pass through its
// seeding rather than around it. Only its settings source is mocked.
const settings = vi.hoisted(() => ({
	data: {} as Record<string, unknown>,
	promise: Promise.resolve(),
}))
vi.mock('@/stores/settings', () => ({ useSettings: () => ({ settings }) }))

// Every tracker Lesson.vue creates is recorded, so tests can report through
// the exact instance the page provides — the same handle its players inject.
const trackers = vi.hoisted(() => ({ created: [] as any[] }))
vi.mock('@/utils/lessonVideoTracking', async (importOriginal) => {
	const actual = await importOriginal<
		typeof import('@/utils/lessonVideoTracking')
	>()
	return {
		...actual,
		createLessonVideoTracking: (...args: any[]) => {
			const tracker = actual.createLessonVideoTracking(...(args as [any]))
			trackers.created.push(tracker)
			return tracker
		},
	}
})

/* --- Lesson.vue harness (from lessonVideoCompletionHold.test.ts) ------- */

const pushMock = vi.hoisted(() => vi.fn())
const callMock = vi.hoisted(() =>
	vi.fn((..._args: unknown[]) => Promise.resolve())
)
const replaceMock = vi.hoisted(() => vi.fn())
const socketOnMock = vi.hoisted(() => vi.fn())
const socketOffMock = vi.hoisted(() => vi.fn())
const created = vi.hoisted(() => ({ list: [] as any[] }))
const players = vi.hoisted(() => ({ list: [] as any[] }))
const stub = vi.hoisted(() => (name: string) => ({
	name,
	template: `<div><slot /></div>`,
}))

vi.mock('vue-router', () => ({
	useRoute: () => ({
		params: { chapterNumber: '1', lessonNumber: '1' },
		query: {},
	}),
	useRouter: () => ({ push: pushMock, replace: replaceMock }),
}))

// Links are not under test here; the shared setup fails on an unresolved one.
config.global.stubs = { RouterLink: RouterLinkStub }

vi.mock('frappe-ui', async () => {
	const { reactive } = await import('vue')
	const passthrough = (name: string) => ({
		name,
		template: `<div><slot name="prefix" /><slot name="icon" /><slot /><slot name="suffix" /></div>`,
	})
	return {
		Breadcrumbs: passthrough('Breadcrumbs'),
		createResource: (config: any) => {
			const resource: any = reactive({
				data: null,
				loading: false,
				_config: config,
				submit: vi.fn((_params: any, handlers: any) => {
					config?.onSuccess?.(resource.data)
					handlers?.onSuccess?.(resource.data)
					return Promise.resolve()
				}),
				reload: vi.fn(),
				fetch: vi.fn(),
			})
			created.list.push(resource)
			return resource
		},
		createListResource: () =>
			reactive({
				data: [],
				loading: false,
				update: vi.fn(),
				reload: vi.fn(),
				fetch: vi.fn(),
			}),
		call: callMock,
		usePageMeta: vi.fn(),
		toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() },
		Badge: passthrough('Badge'),
		Button: {
			name: 'Button',
			template: `<button><slot name="prefix" /><slot name="icon" /><slot /><slot name="suffix" /></button>`,
		},
		TabButtons: passthrough('TabButtons'),
		Tooltip: { name: 'Tooltip', template: `<span><slot /></span>` },
	}
})

vi.mock('@editorjs/editorjs', () => ({
	default: class {
		isReady = Promise.resolve()
		destroy = vi.fn()
	},
}))

vi.mock('@/utils', () => ({
	getEditorTools: () => ({}),
	enablePlyr: () => Promise.resolve(players.list),
	highlightText: vi.fn(),
	sanitizeEditorJs: (x: any) => x,
}))

vi.mock('@/stores/session', () => ({
	sessionStore: () => ({ brand: {} }),
}))
vi.mock('@/stores/sidebar', () => ({
	useSidebar: () => ({ isSidebarCollapsed: false }),
}))

vi.mock('@/components/LessonContent.vue', () => ({
	default: stub('LessonContent'),
}))
vi.mock('@/components/CourseInstructors.vue', () => ({
	default: stub('CourseInstructors'),
}))
vi.mock('@/components/ProgressBar.vue', () => ({
	default: stub('ProgressBar'),
}))
vi.mock('@/components/Discussions.vue', () => ({
	default: stub('Discussions'),
}))
vi.mock('@/components/CertificationLinks.vue', () => ({
	default: stub('CertificationLinks'),
}))
vi.mock('@/components/CourseOutline.vue', () => ({
	default: stub('CourseOutline'),
}))
vi.mock('@/components/StudentLessonSidebar.vue', () => ({
	default: stub('StudentLessonSidebar'),
}))
vi.mock('@/components/BottomSheet.vue', () => ({
	default: stub('BottomSheet'),
}))
vi.mock('@/components/Layouts/PageHeader.vue', () => ({
	default: stub('PageHeader'),
}))
vi.mock('@/components/HeaderButton.vue', () => ({
	default: stub('HeaderButton'),
}))
vi.mock('@/components/UserAvatar.vue', () => ({
	default: stub('UserAvatar'),
}))
vi.mock('@/components/Notes/Notes.vue', () => ({ default: stub('Notes') }))
vi.mock('@/components/Notes/InlineLessonMenu.vue', () => ({
	default: stub('InlineLessonMenu'),
}))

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

import Lesson from '@/pages/Lesson.vue'
import ProtectedVideoPlayer from '@/components/ProtectedVideoPlayer.vue'
import { guardVideoElementSkips } from '@/utils/videoSkipGuard'
import {
	LESSON_VIDEO_TRACKING,
	type LessonVideoTracking,
} from '@/utils/lessonVideoTracking'

const findResource = (url: string) =>
	created.list.find((resource) => resource._config.url === url)

const enrolledLesson = {
	name: 'L1',
	title: 'Lesson 1',
	course_title: 'Course 1',
	chapter_title: 'Chapter 1',
	prev: null,
	next: null,
	instructors: [],
	membership: { name: 'ENR-1', progress: 0 },
	progress: 0,
}

async function mountLesson() {
	const wrapper = mount(Lesson, {
		props: { courseName: 'COURSE-1', chapterNumber: '1', lessonNumber: '1' },
		global: {
			mocks: { __: translateStub },
			provide: {
				$user: { data: { name: 'student@example.com' } },
				$socket: { on: socketOnMock, off: socketOffMock },
			},
		},
	})
	await flushPromises()
	return wrapper
}

/* --- player helpers ---------------------------------------------------- */

let blobCount = 0

const makeTracker = (
	overrides: Partial<LessonVideoTracking> = {}
): LessonVideoTracking => ({
	report: vi.fn(),
	resumeFor: vi.fn(() => 0),
	watchedFor: vi.fn(() => 0),
	...overrides,
})

const mountPlayer = (tracker: LessonVideoTracking, props = {}) =>
	mount(ProtectedVideoPlayer, {
		props: { asset: 'MA-2026-00001', ...props },
		global: {
			provide: {
				$user: { data: { full_name: 'Asha', email: 'asha@example.com' } },
				[LESSON_VIDEO_TRACKING]: tracker,
			},
			mocks: { __: translateStub },
		},
	})

const videoOf = (wrapper: VueWrapper) =>
	wrapper.get('video').element as HTMLVideoElement

const withVideoDuration = (video: HTMLVideoElement, seconds: number) =>
	Object.defineProperty(video, 'duration', {
		value: seconds,
		configurable: true,
	})

let wrapper: VueWrapper | undefined

beforeEach(() => {
	created.list.length = 0
	callMock.mockClear()
	trackers.created.length = 0
	playlistMock.queue = []
	playlistMock.calls = []
	hlsInstances.length = 0
	hlsState.mseSupported = true
	hlsState.autoParse = true
	settings.data = {}
	blobCount = 0
	// jsdom does not implement the object-URL factory; the player only needs
	// opaque unique strings it can hand to hls.js and later revoke.
	URL.createObjectURL = vi.fn(() => `blob:mock-${++blobCount}`)
	URL.revokeObjectURL = vi.fn()
	window.history.pushState({}, '', '/lms/courses/COURSE-1/learn/1-1')
})

afterEach(() => {
	vi.useRealTimers()
	wrapper?.unmount()
	wrapper = undefined
	document.body.innerHTML = ''
})

describe('protected video resume and watch reporting', () => {
	it('playerReportsToTheTrackerOnTimeupdate', async () => {
		const tracker = makeTracker()
		const player = mountPlayer(tracker)
		await flushPromises()
		await flushPromises()

		// Mounting alone reports nothing; playback does.
		expect(tracker.report).not.toHaveBeenCalled()

		const video = videoOf(player)
		withVideoDuration(video, 600)
		video.currentTime = 30
		video.dispatchEvent(new Event('timeupdate'))

		expect(tracker.report).toHaveBeenCalledTimes(1)
		expect(tracker.report).toHaveBeenCalledWith('MA-2026-00001', 30, 600)
		player.unmount()
	})

	it('reportIsThrottledToFiveSeconds', async () => {
		vi.useFakeTimers()
		const tracker = makeTracker()
		const player = mountPlayer(tracker)
		await flushPromises()
		await flushPromises()

		const video = videoOf(player)
		withVideoDuration(video, 600)
		const fireTimeupdate = () => video.dispatchEvent(new Event('timeupdate'))

		video.currentTime = 10
		fireTimeupdate()
		expect(tracker.report).toHaveBeenCalledTimes(1)

		// Inside the five-second window the next timeupdate reports nothing.
		vi.advanceTimersByTime(4_999)
		video.currentTime = 11
		fireTimeupdate()
		expect(tracker.report).toHaveBeenCalledTimes(1)

		// The window has elapsed: playback reports again.
		vi.advanceTimersByTime(1)
		video.currentTime = 12
		fireTimeupdate()
		expect(tracker.report).toHaveBeenCalledTimes(2)
		expect(tracker.report).toHaveBeenLastCalledWith('MA-2026-00001', 12, 600)

		// Pausing and ending always report, even inside the window.
		vi.advanceTimersByTime(1)
		video.dispatchEvent(new Event('pause'))
		expect(tracker.report).toHaveBeenCalledTimes(3)
		expect(tracker.report).toHaveBeenLastCalledWith('MA-2026-00001', 12, 600)

		video.dispatchEvent(new Event('ended'))
		expect(tracker.report).toHaveBeenCalledTimes(4)
		expect(tracker.report).toHaveBeenLastCalledWith('MA-2026-00001', 12, 600)
		player.unmount()
	})

	it('playerResumesAtLastPositionAfterManifest', async () => {
		const tracker = makeTracker({
			resumeFor: vi.fn((asset: string) => (asset === 'MA-2026-00001' ? 95 : 0)),
			watchedFor: vi.fn(() => 120),
		})
		const player = mountPlayer(tracker)
		await flushPromises()
		await flushPromises()

		const video = videoOf(player)
		expect(tracker.resumeFor).toHaveBeenCalledWith('MA-2026-00001')
		expect(video.currentTime).toBe(95)

		// Playback moves on; a mid-play re-mint (expired token) re-attaches on
		// the same instance and must keep the playing position — the resume
		// seek happens once per asset, never again on re-mints.
		video.currentTime = 120
		playlistMock.queue = [{ ok: true, text: playlistMock.text }]
		hlsInstances[0].emit('error', {
			fatal: true,
			type: 'networkError',
			response: { code: 403 },
		})
		await flushPromises()
		await flushPromises()
		expect(playlistMock.calls).toHaveLength(2)
		expect(video.currentTime).toBe(120)
		player.unmount()

		// Safari's native engine resumes through loadedmetadata the same way.
		hlsState.mseSupported = false
		const canPlayType = vi
			.spyOn(HTMLMediaElement.prototype, 'canPlayType')
			.mockReturnValue('maybe')
		const load = vi
			.spyOn(HTMLMediaElement.prototype, 'load')
			.mockImplementation(() => {})
		const nativeTracker = makeTracker({
			resumeFor: () => 95,
			watchedFor: () => 120,
		})
		const native = mountPlayer(nativeTracker)
		await flushPromises()
		await flushPromises()
		const nativeVideo = videoOf(native)
		expect(nativeVideo.currentTime).toBe(0)
		nativeVideo.dispatchEvent(new Event('loadedmetadata'))
		expect(nativeVideo.currentTime).toBe(95)
		native.unmount()
		canPlayType.mockRestore()
		load.mockRestore()
	})

	it('blobSourcesAreNotTrackedDirectly', async () => {
		// The protected player's <video> carries an ephemeral blob: URL; a
		// tracking row must never be built from it.
		const video = document.createElement('video')
		video.src = 'blob:mock-player-source'
		document.body.appendChild(video)

		wrapper = await mountLesson()
		findResource('lms.lms.utils.get_lesson').data = {
			...enrolledLesson,
			videos: [{ source: 'MA-2026-00042', watch_time: 120, last_position: 95 }],
		}
		await flushPromises()

		// The player reports through the tracker the page provides: first the
		// current playhead, then the pause point before the learner left.
		const tracker = trackers.created.at(-1)
		tracker.report('MA-2026-00042', 30, 600)
		tracker.report('MA-2026-00042', 95, 600)

		video.dispatchEvent(new Event('ended'))
		await flushPromises()

		const trackCalls = callMock.mock.calls.filter(
			([method]) => method === 'lms.lms.api.track_video_watch_duration'
		)
		expect(trackCalls.length).toBeGreaterThan(0)
		const videos = trackCalls.at(-1)[1].videos
		// No row from the blob: DOM source; exactly the player-reported row,
		// keyed by the stable asset name with the pause point alongside the
		// monotonic watch time (the seed's 120, never the later 95).
		expect(videos).toEqual([
			{
				source: 'MA-2026-00042',
				asset: 'MA-2026-00042',
				watch_time: 120,
				last_position: 95,
			},
		])
	})

	it('resumeSeeksToLastPositionWithoutGuardTrip', async () => {
		settings.data = { prevent_skipping_videos: 1 }
		const tracker = makeTracker({
			resumeFor: () => 95,
			watchedFor: () => 120,
		})
		const player = mountPlayer(tracker)
		// A skip guard watches the element — as it does wherever skip
		// prevention is enforced. Seeding the guard with the furthest watched
		// point must let the automatic resume through the clamp.
		const video = videoOf(player)
		guardVideoElementSkips(video)
		await flushPromises()
		await flushPromises()

		expect(video.currentTime).toBe(95)

		// The guard still trips for a manual seek beyond what was watched: the
		// resume was not smuggled past it, it was seeded into it.
		video.currentTime = 300
		video.dispatchEvent(new Event('seeking'))
		expect(video.currentTime).toBe(120)
		player.unmount()
	})
})
