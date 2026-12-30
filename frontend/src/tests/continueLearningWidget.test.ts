import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, config, RouterLinkStub } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'

type Resource = {
	data: unknown
	loading: boolean
	reload: () => void
	onSuccess?: (data: unknown) => void
}
type Row = {
	course: string
	title: string
	course_image: string | null
	progress: number
	current_lesson: string | null
}

// The mocks are hoisted above the imports, so the reactive state is created
// inside the factories, where `vue` can be imported, and shared through `state`
// — the same arrangement continueCoursePanel.test.ts uses for its resource.
const state = vi.hoisted(() => ({
	resource: null as unknown as Resource,
	push: vi.fn(),
}))

// Links are not under test here; the shared setup fails on an unresolved one.
config.global.stubs = { RouterLink: RouterLinkStub }

vi.mock('frappe-ui', async () => {
	const { reactive } = await import('vue')
	state.resource = reactive({ data: null, loading: false, reload: vi.fn() })
	return {
		createResource: (options: { onSuccess?: (data: unknown) => void }) => {
			state.resource.onSuccess = options.onSuccess
			return state.resource
		},
		// ProgressBar renders inside a Tooltip.
		Tooltip: { template: `<div><slot /></div>` },
	}
})
vi.mock('vue-router', () => ({
	useRouter: () => ({ push: state.push }),
}))

import ContinueLearning from '@/components/ContinueLearning.vue'

const row = (overrides: Partial<Row> = {}): Row => ({
	course: 'marketing-101',
	title: 'Marketing 101',
	course_image: null,
	progress: 40,
	current_lesson: null,
	...overrides,
})

const mounted: VueWrapper[] = []
const mountWidget = () => {
	const wrapper = mount(ContinueLearning, {
		global: { mocks: { __: globalThis.__ } },
	})
	mounted.push(wrapper)
	return wrapper
}

afterEach(() => {
	for (const wrapper of mounted.splice(0)) wrapper.unmount()
})

beforeEach(() => {
	state.resource.data = null
	state.resource.loading = false
	state.push.mockClear()
})

describe('the continue-learning widget on the learner home', () => {
	it('hiddenWhenNothingInProgress', () => {
		// Still loading (data null) and an explicit empty list both hide it.
		expect(mountWidget().find('h2').exists()).toBe(false)

		state.resource.data = []
		const wrapper = mountWidget()
		expect(wrapper.find('h2').exists()).toBe(false)
		expect(wrapper.find('button').exists()).toBe(false)
	})

	it('rendersCardsWithProgressAndResumeTarget', () => {
		state.resource.data = [
			row({
				title: 'Marketing 101',
				course_image: '/files/marketing.png',
				progress: 62.4,
				current_lesson: '2-3',
			}),
			row({ course: 'safety-basics', title: 'Safety Basics', progress: 0 }),
		]
		const wrapper = mountWidget()
		expect(wrapper.find('h2').text()).toBe('Continue learning')

		const cards = wrapper.findAll('button')
		expect(cards).toHaveLength(2)
		expect(cards[0].text()).toContain('Marketing 101')
		expect(cards[0].find('img').attributes('src')).toBe('/files/marketing.png')
		expect(
			cards[0].find('[role="progressbar"]').attributes('aria-valuenow'),
		).toBe('63')
		expect(cards[0].text()).toContain('63% completed')
		expect(cards[0].text()).toContain('Resume')

		// A course without a resolved lesson offers a start instead, and its
		// missing image falls back gracefully rather than a broken src.
		expect(cards[1].text()).toContain('Safety Basics')
		expect(cards[1].find('img').exists()).toBe(false)
		expect(cards[1].text()).toContain('0% completed')
		expect(cards[1].text()).toContain('Start')
	})

	it('navigatesToTheGatedCurrentLesson', async () => {
		state.resource.data = [
			row({ course: 'marketing-101', current_lesson: '2-3' }),
			row({ course: 'safety-basics', current_lesson: null }),
		]
		const wrapper = mountWidget()
		const cards = wrapper.findAll('button')

		await cards[0].trigger('click')
		expect(state.push).toHaveBeenLastCalledWith({
			name: 'Lesson',
			params: {
				courseName: 'marketing-101',
				chapterNumber: '2',
				lessonNumber: '3',
			},
		})

		// Without a lesson to resume, the card lands on the course page.
		await cards[1].trigger('click')
		expect(state.push).toHaveBeenLastCalledWith({
			name: 'CourseDetail',
			params: { courseName: 'safety-basics' },
		})
	})

	it('capAtFourCards', () => {
		// The API promises four, but the widget must not run away if a row
		// ever slips past that.
		state.resource.data = [0, 1, 2, 3, 4].map((i) =>
			row({ course: `course-${i}`, title: `Course ${i}` }),
		)
		const wrapper = mountWidget()
		expect(wrapper.findAll('button')).toHaveLength(4)
	})
})
