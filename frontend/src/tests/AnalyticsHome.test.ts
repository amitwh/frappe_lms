/**
 * The analytics page: the stat cards it draws off `get_admin_overview`, and who
 * is offered which view. The server is what refuses; this is only what is drawn.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { defineComponent, h } from 'vue'

const { state, user, requested, download } = vi.hoisted(() => ({
	state: {} as Record<string, unknown>,
	user: { data: null as Record<string, unknown> | null },
	requested: [] as string[],
	download: vi.fn(() => Promise.resolve()),
}))

vi.mock('frappe-ui', () => ({
	Button: defineComponent({
		props: ['label'],
		setup: (props) => () => h('button', props.label),
	}),
	TabButtons: defineComponent({
		props: ['modelValue', 'options'],
		emits: ['update:modelValue'],
		setup:
			(props, { emit }) =>
			() =>
				h(
					'div',
					props.options.map((option: { label: string; value: string }) =>
						h(
							'button',
							{
								'data-testid': `view-${option.value}`,
								onClick: () => emit('update:modelValue', option.value),
							},
							option.label
						)
					)
				),
	}),
	createResource: vi.fn((options: { url: string }) => {
		requested.push(options.url)
		return {
			data: state[options.url] ?? null,
			loading: false,
			error: null,
			reload: vi.fn(),
		}
	}),
	toast: { error: vi.fn() },
	usePageMeta: vi.fn(),
}))

vi.mock('frappe-ui/charts', () => ({
	// Prints what the real card would: the title and the formatted value.
	NumberCard: defineComponent({
		props: ['title', 'value', 'format'],
		setup: (props) => () =>
			h('div', `${props.title}: ${props.format(props.value)}`),
	}),
	ChartCard: defineComponent({
		setup:
			(_, { slots }) =>
			() =>
				h('div', slots.default?.()),
	}),
	BarChart: defineComponent({
		props: ['data', 'title'],
		setup: (props) => () => h('figure', props.title),
	}),
}))

vi.mock('@/stores/session', () => ({
	sessionStore: () => ({ brand: { favicon: '' } }),
}))
vi.mock('@/stores/user', () => ({
	usersStore: () => ({ userResource: user }),
}))
vi.mock('@/components/Layouts/PageHeader.vue', () => ({
	default: defineComponent({
		setup:
			(_, { slots }) =>
			() =>
				h('header', slots.actions?.()),
	}),
}))
vi.mock('@/utils/dashboard/export', () => ({ downloadCourseReport: download }))

import AnalyticsHome from '@/pages/AnalyticsHome.vue'

const ADMIN_URL = 'lms.lms.api_analytics.get_admin_overview'
const INSTRUCTOR_URL = 'lms.lms.api_analytics.get_instructor_overview'

const COURSE = {
	course: 'concrete-basics',
	title: 'Concrete Basics',
	enrollments: 40,
	completions: 10,
	completion_rate: 25,
	average_progress: 55.5,
}

const OVERVIEW = {
	totals: {
		courses: 12,
		published_courses: 9,
		enrollments: 125000,
		completions: 340,
		certificates: 210,
		revenue: [{ currency: 'INR', amount: 150000 }],
	},
	monthly_enrollments: [{ month: '2026-01', enrollments: 4 }],
	monthly_revenue: [],
	top_courses: [COURSE],
	at_risk: {
		after_days: 30,
		below_percent: 20,
		total: 1,
		learners: [
			{
				enrollment: 'ENR-1',
				member: 'stalled@example.com',
				member_name: 'Stalled Learner',
				course: 'concrete-basics',
				course_title: 'Concrete Basics',
				enrolled_on: '2026-03-05 10:00:00',
				days_enrolled: 90,
				completion_percent: 0,
			},
		],
	},
}

const Blank = defineComponent({ render: () => h('div') })

const mountPage = async () => {
	const router = createRouter({
		history: createMemoryHistory(),
		routes: [
			{ path: '/analytics', name: 'Analytics', component: Blank },
			{ path: '/courses/:courseName', name: 'CourseDetail', component: Blank },
		],
	})
	await router.push('/analytics')
	const wrapper = mount(AnalyticsHome, {
		// The setup file sets the script's `__`; a template reads it off the instance.
		global: { plugins: [router], mocks: { __: (text: string) => text } },
	})
	await flushPromises()
	return wrapper
}

beforeEach(() => {
	vi.clearAllMocks()
	requested.length = 0
	state[ADMIN_URL] = OVERVIEW
	state[INSTRUCTOR_URL] = { courses: [COURSE] }
	user.data = { is_moderator: true }
})

describe('AnalyticsHome', () => {
	it('renders a stat card per total, in Indian digit grouping', async () => {
		const wrapper = await mountPage()

		const cards = wrapper
			.findAll('[data-testid="stat-card"]')
			.map((card) => card.text())
		expect(cards).toEqual([
			'Courses: 12',
			'Published: 9',
			'Enrollments: 1,25,000',
			'Completions: 340',
			'Certificates issued: 210',
			'Revenue: ₹1,50,000.00',
		])
	})

	it('lists at-risk learners with the rule and a DD/MM/YYYY date', async () => {
		const wrapper = await mountPage()

		const row = wrapper.get('[data-testid="at-risk-row"]').text()
		expect(row).toContain('Stalled Learner')
		expect(row).toContain('05/03/2026')
		expect(wrapper.text()).toContain(
			'Enrolled more than 30 days ago with less than 20% of lessons completed.'
		)
	})

	it('exports the course whose button was pressed', async () => {
		const wrapper = await mountPage()

		await wrapper.get('[data-testid="export-course"]').trigger('click')
		await flushPromises()

		expect(download).toHaveBeenCalledWith('concrete-basics')
	})

	it('offers a System Manager no export, which the server would refuse', async () => {
		user.data = { is_system_manager: true }
		const wrapper = await mountPage()

		expect(wrapper.findAll('[data-testid="stat-card"]')).toHaveLength(6)
		expect(wrapper.find('[data-testid="export-course"]').exists()).toBe(false)
	})

	it('switches an admin to the courses they instruct', async () => {
		const wrapper = await mountPage()

		await wrapper.get('[data-testid="view-courses"]').trigger('click')
		await flushPromises()

		expect(requested).toContain(INSTRUCTOR_URL)
		expect(wrapper.find('[data-testid="stat-card"]').exists()).toBe(false)
		expect(
			wrapper.findAll('[data-testid="course-metrics-row"]')
		).toHaveLength(1)
	})

	it('shows an instructor their courses without asking for site totals', async () => {
		user.data = { is_instructor: true }
		const wrapper = await mountPage()

		expect(requested).toEqual([INSTRUCTOR_URL])
		expect(wrapper.text()).toContain('Concrete Basics')
		expect(wrapper.find('[data-testid="export-course"]').exists()).toBe(true)
	})
})
