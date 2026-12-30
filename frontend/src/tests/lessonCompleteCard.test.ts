/**
 * Task 5 of the Phase 1 continuity plan: the completion surface. After a
 * save_progress that raises the course progress, the lesson page shows the
 * completion card once — a progress ring, a manual Next lesson button (no
 * autoplay) and a certificate prompt that appears only when the membership
 * actually carries a certificate. Navigating to another lesson hides it.
 */
import { flushPromises, mount, type VueWrapper, config, RouterLinkStub } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

/* --- Lesson.vue harness (from protectedVideoResume.test.ts) ------------- */

const pushMock = vi.hoisted(() => vi.fn())
const replaceMock = vi.hoisted(() => vi.fn())
const callMock = vi.hoisted(() =>
	vi.fn((..._args: unknown[]) => Promise.resolve())
)
const socketOnMock = vi.hoisted(() => vi.fn())
const socketOffMock = vi.hoisted(() => vi.fn())
const created = vi.hoisted(() => ({ list: [] as any[] }))
const players = vi.hoisted(() => ({ list: [] as any[] }))
const settings = vi.hoisted(() => ({
	data: {} as Record<string, unknown>,
	promise: Promise.resolve(),
}))
// Reactive, so a param change after the card's Next click can drive the
// page's route watcher the way a real navigation would.
const routeState = vi.hoisted(() => ({
	route: null as null | {
		params: Record<string, string>
		query: Record<string, string | undefined>
	},
}))
const stub = vi.hoisted(
	() => (name: string) => ({
		name,
		template: `<div><slot /></div>`,
	})
)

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
			// `route` declared so a test can read where a button leads.
			props: ['label', 'route', 'variant', 'loading'],
			template: `<button :aria-label="label"><slot name="prefix" /><slot name="icon" /><slot /><slot name="suffix" /></button>`,
		},
		TabButtons: passthrough('TabButtons'),
		Tooltip: { name: 'Tooltip', template: `<span><slot /></span>` },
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
import LessonCompleteCard from '@/components/LessonCompleteCard.vue'
import { Button } from 'frappe-ui'

const LESSON_URL = 'lms.lms.utils.get_lesson'
const SAVE_PROGRESS = 'lms.lms.doctype.course_lesson.course_lesson.save_progress'
const CREATE_CERTIFICATE =
	'lms.lms.doctype.lms_certificate.lms_certificate.create_certificate'
const RING_RADIUS = 26
const RING_CIRCUMFERENCE = 2 * Math.PI * RING_RADIUS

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

const mountCard = (overrides: Record<string, unknown> = {}) => {
	const wrapper = mount(LessonCompleteCard, {
		props: {
			progress: 60,
			certificateReady: false,
			nextLesson: { chapterNumber: 1, lessonNumber: 2 },
			courseName: 'course-1',
			...overrides,
		},
		global: { mocks: { __: translateStub } },
	})
	return wrapper
}

// A plain (non-protected) video: Lesson.vue attaches an ended listener whose
// handler is the page's own markProgress path.
const addEndedVideo = () => {
	const video = document.createElement('video')
	video.src = 'https://example.com/lesson.mp4'
	document.body.appendChild(video)
	return video
}

const mountLesson = async (lessonOverrides: Record<string, unknown> = {}) => {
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
	findResource(LESSON_URL).data = { ...enrolledLesson, ...lessonOverrides }
	await flushPromises()
	return wrapper
}

// Completes the open lesson through the video-ended path and lands the
// save_progress response the card shows on.
const completeLesson = async (
	video: HTMLVideoElement,
	progress = 50
): Promise<void> => {
	findResource(SAVE_PROGRESS).data = progress
	video.dispatchEvent(new Event('ended'))
	await flushPromises()
	await flushPromises()
}

const cardOf = (wrapper: VueWrapper) =>
	wrapper.find('[data-testid="lesson-complete-card"]')

const nextButtonOf = (scope: VueWrapper) =>
	scope.findAll('button').find((button) => button.text().includes('Next lesson'))

const certificateButtonOf = (scope: VueWrapper) =>
	scope
		.findAll('button')
		.find((button) => /certificate/i.test(button.text()))

let wrapper: VueWrapper | undefined

beforeEach(() => {
	created.list.length = 0
	callMock.mockClear()
	pushMock.mockClear()
	replaceMock.mockClear()
	settings.data = {}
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

describe('the lesson completion card', () => {
	it('showsProgressRingAndNextLesson', () => {
		const card = mountCard()
		const arc = card.get('[data-testid="progress-ring-arc"]')
		expect(Number(arc.attributes('stroke-dasharray'))).toBeCloseTo(
			RING_CIRCUMFERENCE,
			5
		)
		// 60% done: 40% of the ring still to draw.
		expect(Number(arc.attributes('stroke-dashoffset'))).toBeCloseTo(
			RING_CIRCUMFERENCE * 0.4,
			5
		)
		expect(card.get('[data-testid="progress-ring-label"]').text()).toBe('60%')

		expect(nextButtonOf(card)).toBeDefined()
		// The certificate prompt is not part of the deal yet.
		expect(certificateButtonOf(card)).toBeUndefined()
		card.unmount()
	})

	it('nextLessonClickEmitsAndNavigates', async () => {
		const video = addEndedVideo()
		wrapper = await mountLesson()
		expect(cardOf(wrapper).exists()).toBe(false)

		await completeLesson(video)
		const card = cardOf(wrapper)
		expect(card.exists()).toBe(true)

		const cardComponent = wrapper.findComponent(LessonCompleteCard)
		expect(cardComponent.emitted('next')).toBeUndefined()
		await nextButtonOf(card)!.trigger('click')
		expect(cardComponent.emitted('next')).toHaveLength(1)
		// The page navigates to the next lesson the nav buttons already know,
		// carrying the student view like every other lesson jump.
		expect(pushMock).toHaveBeenCalledWith({
			name: 'Lesson',
			params: {
				courseName: 'COURSE-1',
				chapterNumber: '1',
				lessonNumber: '2',
			},
			query: undefined,
		})

		// Leaving for the next lesson puts the card away again.
		routeState.route!.params.chapterNumber = '1'
		routeState.route!.params.lessonNumber = '2'
		await flushPromises()
		expect(cardOf(wrapper).exists()).toBe(false)
	})

	it('certificatePromptOnlyWithCertificate', async () => {
		// Without a certificate behind it there is no prompt, whatever the ring shows.
		const withoutCertificate = mountCard()
		expect(certificateButtonOf(withoutCertificate)).toBeUndefined()
		withoutCertificate.unmount()

		const withCertificate = mountCard({ certificateReady: true })
		const button = certificateButtonOf(withCertificate)
		expect(button).toBeDefined()
		expect(button!.text()).toMatch(/certificate/i)
		await button!.trigger('click')
		expect(withCertificate.emitted('certificate')).toHaveLength(1)
		withCertificate.unmount()

		// On the page the gate is the membership itself: no certificate or
		// purchased certificate field, no prompt — even mid-celebration.
		const video = addEndedVideo()
		wrapper = await mountLesson()
		await completeLesson(video)
		expect(cardOf(wrapper).exists()).toBe(true)
		expect(certificateButtonOf(wrapper)).toBeUndefined()

		findResource(LESSON_URL).data = {
			...enrolledLesson,
			membership: { name: 'ENR-1', progress: 50, certificate: 'CERT-1' },
		}
		await flushPromises()

		// Clicking it downloads the certificate PDF through the certificate
		// helper into a new tab — a manual click, never an autoplay.
		const open = vi.spyOn(window, 'open').mockImplementation(() => null)
		findResource(CREATE_CERTIFICATE).data = {
			name: 'CERT-1',
			template: 'LMS Certificate Template',
		}
		const certificateButton = certificateButtonOf(wrapper)!
		expect(certificateButton.text()).toMatch(/certificate/i)
		await certificateButton.trigger('click')
		await flushPromises()
		expect(open).toHaveBeenCalledWith(
			expect.stringContaining('name=CERT-1'),
			'_blank',
			'noopener'
		)
		open.mockRestore()
	})

	it('hiddenWithoutNextLessonShowsCourseLink', () => {
		const card = mountCard({ nextLesson: null, certificateReady: true })
		expect(nextButtonOf(card)).toBeUndefined()

		// The last lesson hands the learner back to the course page.
		const backButtons = card.findAllComponents(Button).filter((button) =>
			button.text().includes('Back to Course')
		)
		expect(backButtons).toHaveLength(1)
		expect(backButtons[0].props('route')).toEqual({
			name: 'CourseDetail',
			params: { courseName: 'course-1' },
		})

		// Finishing the course is exactly when the certificate matters, so the
		// prompt survives the end of the lesson list.
		expect(certificateButtonOf(card)).toBeDefined()
		card.unmount()
	})
})
