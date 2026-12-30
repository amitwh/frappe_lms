/**
 * Task 9 of the Phase 1 continuity plan: the bounded mobile fixes at 360px.
 *
 * (a) Lesson prev/next buttons and the player's control hit targets reach
 *     44px on phone widths.
 * (b) The lesson pager sticks to the bottom of the viewport, in thumb reach,
 *     instead of scrolling away with the lesson.
 * (c) The protected player's control bar wraps within 360px instead of
 *     clipping its trailing controls.
 * (d) The quiz-in-video overlay stays usable in landscape (740×360): the form
 *     controls and the quiz list share a short viewport without overlap.
 *
 * jsdom lays nothing out, so every assertion pins the classes that produce
 * the behavior — the responsive utilities and the sticky/wrap markers —
 * rather than measured geometry. Task 10's Playwright gate verifies the
 * rendered result at 360×740 and 740×360.
 *
 * The Lesson.vue harness is copied from lessonCompleteCard.test.ts, the
 * repo's convention for mounting the page in isolation.
 */
import { flushPromises, mount, type VueWrapper, config, RouterLinkStub } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { MOBILE_BREAKPOINT } from '@/utils/composables'

/* --- Lesson.vue harness (from lessonCompleteCard.test.ts) --------------- */

const pushMock = vi.hoisted(() => vi.fn())
const replaceMock = vi.hoisted(() => vi.fn())
const callMock = vi.hoisted(() =>
	vi.fn((..._args: unknown[]) => Promise.resolve()),
)
const socketOnMock = vi.hoisted(() => vi.fn())
const socketOffMock = vi.hoisted(() => vi.fn())
const created = vi.hoisted(() => ({ list: [] as any[] }))
const players = vi.hoisted(() => ({ list: [] as any[] }))
const settings = vi.hoisted(() => ({
	data: {} as Record<string, unknown>,
	promise: Promise.resolve(),
}))
const routeState = vi.hoisted(() => ({
	route: null as null | {
		params: Record<string, string>
		query: Record<string, string | undefined>
	},
}))
const stub = vi.hoisted(() => (name: string) => ({
	name,
	template: `<div><slot /></div>`,
}))

vi.mock('vue-router', async () => {
	const { reactive } = await import('vue')
	routeState.route = reactive({
		params: { chapterNumber: '1', lessonNumber: '1' },
		query: {} as Record<string, string | undefined>,
	})
	return {
		useRoute: () => routeState.route,
		useRouter: () => ({ push: pushMock, replace: replaceMock }),
	}
})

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
			props: ['label', 'route', 'variant', 'loading', 'disabled'],
			template: `<button :aria-label="label"><slot name="prefix" /><slot name="icon" /><slot /><slot name="suffix" /></button>`,
		},
		TabButtons: passthrough('TabButtons'),
		Tooltip: { name: 'Tooltip', template: `<span><slot /></span>` },
		Dialog: {
			props: ['modelValue', 'title', 'size'],
			template: `<div><slot /></div>`,
		},
		FormControl: {
			props: ['modelValue', 'label', 'type', 'placeholder'],
			emits: ['update:modelValue'],
			template: `<div><label>{{ label }}</label><input /></div>`,
		},
	}
})

vi.mock('@/stores/settings', () => ({ useSettings: () => ({ settings }) }))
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
vi.mock('@/stores/session', () => ({ sessionStore: () => ({ brand: {} }) }))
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

/* --- ProtectedVideoPlayer harness (from ProtectedVideoPlayer.test.js) --- */

// hls.js is mocked at the class boundary: the player only touches the default
// export and instance methods, and loadSource fires MANIFEST_PARSED
// synchronously so a mount lands in the ready state without timers.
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

/* --- QuizInVideo harness ------------------------------------------------- */

// The quiz link control reaches for the doctypes API; a stub keeps the mount
// offline. The responsive list renders its cell slots through a plain frame.
vi.mock('@/components/Controls/Link.vue', () => ({
	default: {
		name: 'Link',
		props: ['modelValue', 'label', 'doctype'],
		template: `<div><label>{{ label }}</label></div>`,
	},
}))
vi.mock('@/components/ResponsiveListView.vue', () => ({
	default: {
		name: 'ResponsiveListView',
		props: ['columns', 'rows', 'rowKey', 'options'],
		template: `<div><slot name="cell" /><slot name="selection-actions" /></div>`,
	},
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
							: String(args[Number(index)]),
					),
			}
		: s

import Lesson from '@/pages/Lesson.vue'
import LessonNavButtons from '@/components/LessonNavButtons.vue'
import ProtectedVideoPlayer from '@/components/ProtectedVideoPlayer.vue'
import QuizInVideo from '@/components/Modals/QuizInVideo.vue'

const LESSON_URL = 'lms.lms.utils.get_lesson'
const OUTLINE_URL = 'lms.lms.utils.get_course_outline'

const findResource = (url: string) =>
	created.list.find((resource) => resource._config.url === url)

const enrolledLesson = {
	name: 'L1',
	title: 'Lesson 1',
	course_title: 'Course 1',
	chapter_title: 'Chapter 1',
	prev: null,
	next: '1.2',
	instructors: [],
	membership: { name: 'ENR-1', progress: 0 },
	progress: 0,
}

// useScreenSize() reads window.innerWidth at setup, so this must be set
// BEFORE mount, not after.
const setViewport = (width: number, height = 800): void => {
	Object.defineProperty(window, 'innerWidth', {
		value: width,
		writable: true,
		configurable: true,
	})
	Object.defineProperty(window, 'innerHeight', {
		value: height,
		writable: true,
		configurable: true,
	})
}

const mountLessonAt = async () => {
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
	findResource(LESSON_URL).data = { ...enrolledLesson }
	// The pager needs an outline: two lessons, both unlocked.
	findResource(OUTLINE_URL).data = [
		{ lessons: [{ number: '1-1' }, { number: '1-2' }] },
	]
	await flushPromises()
	return wrapper
}

const mountPlayer = async () => {
	const wrapper = mount(ProtectedVideoPlayer, {
		props: { asset: 'MA-2026-00001' },
		global: { mocks: { __: translateStub } },
	})
	// One flush for the playlist fetch, one for the attach promise; the mock
	// hls.js parses synchronously inside the second, so the bar is rendered.
	await flushPromises()
	await flushPromises()
	return wrapper
}

const mountQuizInVideo = (props: Record<string, unknown> = {}) =>
	mount(QuizInVideo, {
		props: {
			modelValue: true,
			saveQuizzes: vi.fn(),
			duration: 135,
			...props,
		},
		global: { mocks: { __: translateStub } },
	})

let wrapper: VueWrapper | undefined
let blobCount = 0

beforeEach(() => {
	created.list.length = 0
	callMock.mockClear()
	pushMock.mockClear()
	replaceMock.mockClear()
	settings.data = {}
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
	window.history.pushState({}, '', '/lms/courses/COURSE-1/learn/1-1')
	if (routeState.route) {
		routeState.route.params = { chapterNumber: '1', lessonNumber: '1' }
		routeState.route.query = {}
	}
})

afterEach(() => {
	wrapper?.unmount()
	wrapper = undefined
	document.body.innerHTML = ''
})

describe('mobile lesson polish at 360px', () => {
	it('lessonNavHits44pxOnMobile', async () => {
		setViewport(360)
		expect(window.innerWidth).toBeLessThan(MOBILE_BREAKPOINT)

		// The shared prev/next buttons (desktop header row, zen mode) grow to a
		// 44px target below the phone breakpoint and keep their desktop size
		// above it — the classes are max-sm so desktop never changes.
		const nav = mount(LessonNavButtons, {
			props: { hasPrev: true, hasNext: true, courseName: 'course-1' },
			global: { mocks: { __: translateStub } },
		})
		const navButtons = nav.findAll('button')
		expect(navButtons).toHaveLength(2)
		for (const button of navButtons) {
			expect(button.classes()).toContain('max-sm:!h-11')
		}
		nav.unmount()

		// The pager the phone actually renders is Lesson.vue's own bar (the
		// shared buttons are hidden there). Its icon buttons go from a 36px
		// square to the full 44px.
		wrapper = await mountLessonAt()
		const bar = wrapper.get('div.sticky.bottom-0')
		const pagerButtons = bar.findAll('button')
		expect(pagerButtons).toHaveLength(2)
		for (const button of pagerButtons) {
			expect(button.classes()).toContain('!size-11')
		}
	})

	it('lessonNavSticksToBottomOnMobile', async () => {
		setViewport(360)
		wrapper = await mountLessonAt()

		// Pinned to the viewport bottom, above the content scrolling under it,
		// on an opaque surface with the hairline on the correct edge.
		const bar = wrapper.get('div.sticky.bottom-0')
		expect(bar.classes()).toContain('z-20')
		expect(bar.classes()).toContain('bg-surface-base')
		expect(bar.classes()).toContain('border-t')

		// Sticky-bottom only pins while the bar's natural position is BELOW the
		// content, so it must follow the lesson grid — with the Chapters pill
		// riding above the bar rather than colliding with it.
		const grid = wrapper.get('[data-testid="lesson-row"]').element
		const pill = wrapper.get('div.pointer-events-none').element
		expect(pill.previousElementSibling).toBe(grid)
		expect(bar.element.previousElementSibling).toBe(pill)
		expect(pill.className).toContain(
			'bottom-[calc(5rem_+_env(safe-area-inset-bottom))]',
		)

		// Desktop never sees the pager at all.
		wrapper.unmount()
		wrapper = undefined
		setViewport(1024)
		wrapper = await mountLessonAt()
		expect(wrapper.find('div.sticky.bottom-0').exists()).toBe(false)
	})

	it('playerControlsWrapAt360', async () => {
		setViewport(360)
		wrapper = await mountPlayer()
		expect(wrapper.vm.status).toBe('ready')

		const bar = wrapper.get('div.absolute.bottom-0')
		// The bar wraps on phone widths, with rows separated for knuckle room.
		expect(bar.classes()).toContain('max-sm:flex-wrap')
		expect(bar.classes()).toContain('max-sm:gap-y-2')

		// The seek slider takes the first row to itself (ordered ahead of the
		// play button and filling it), freeing the second row for the transport
		// controls instead of squeezing everything onto one 360px line.
		const seek = bar.get('input[type="range"]')
		const seekRow = seek.element.parentElement as HTMLElement
		expect(seekRow.className).toContain('max-sm:order-first')
		expect(seekRow.className).toContain('max-sm:min-w-full')

		// Every icon button clears 44px below the breakpoint; the speed select
		// grows with them. The slot between the select and fullscreen stays
		// free for the CC button another task adds there.
		const buttons = bar.findAll('button')
		expect(buttons).toHaveLength(3)
		for (const button of buttons) {
			expect(button.classes()).toContain('max-sm:!h-11')
			expect(button.classes()).toContain('max-sm:!w-11')
		}
		expect(bar.get('select').element.className).toContain('max-sm:min-h-11')
	})

	it('quizInVideoLandscapeNoOverlap', () => {
		// Landscape phone: wide and short. jsdom renders no geometry, so the
		// assertion pins the classes that keep the overlay usable at 740×360:
		// a height-media cap scrolls the body inside the dialog frame (the
		// form row and the quiz list share the short viewport without the
		// dialog overflowing it), and desktop heights — above 500px — are
		// untouched.
		setViewport(740, 360)
		const quiz = mountQuizInVideo()

		const body = quiz.get('[data-testid="quiz-in-video-body"]')
		expect(body.classes()).toContain('[@media(max-height:500px)]:max-h-[60vh]')
		expect(body.classes()).toContain(
			'[@media(max-height:500px)]:overflow-y-auto',
		)

		// The time/quiz/Add row wraps instead of squeezing its controls into
		// each other on a narrow width.
		const form = quiz.get('[data-testid="quiz-in-video-form"]')
		expect(form.classes()).toContain('flex-wrap')

		quiz.unmount()
	})
})
