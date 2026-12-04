/**
 * The public landing page: what a guest is shown, and what it asks the server
 * for.
 *
 * The page is public, so every request it makes has to be one a guest is
 * allowed to make. The catalogue list, the two counts and the category list are
 * all whitelisted with `allow_guest`; the test pins the filters the page sends
 * so a draft course cannot reach a guest through it.
 *
 * The course card is mocked: the card is the catalogue's own component and is
 * covered there. What this file is about is the landing page — that it hands
 * each course from the mocked resource to a card, and that it links where it
 * says it links.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { defineComponent, h } from 'vue'

// What the mocked resources answer with. Seeded before mounting, the way the
// resource reads it: the resources here are plain objects, so a value written
// after the mount would not repaint the page.
const state = vi.hoisted(() => ({
	list: { data: null },
	resources: {},
	requests: [],
	loggedIn: false,
}))

vi.mock('frappe-ui', () => ({
	usePageMeta: vi.fn(),
	createListResource: (options) => {
		state.requests.push({
			url: options.url,
			filters: options.filters ?? null,
			pageLength: options.pageLength ?? null,
		})
		// Simulate frappe-ui's real lifecycle: without `auto: true` (or an
		// explicit reload()) the resource never fetches, so data stays null —
		// this is what guards against the fetch-never-fires regression.
		const willFetch = Boolean(options.auto)
		return {
			get data() {
				return willFetch ? state.list.data : null
			},
			list: { loading: false },
			hasNextPage: false,
			reload: vi.fn(),
			next: vi.fn(),
		}
	},
	createResource: (options) => {
		state.requests.push({
			url: options.url,
			params: options.makeParams ? options.makeParams() : null,
		})
		return {
			get data() {
				return state.resources[options.url]?.data ?? null
			},
			loading: false,
			error: null,
			reload: vi.fn(),
		}
	},
}))

// The session store reads the cookie and would reach for the user resource; a
// guest has neither, and the page must not need either.
vi.mock('@/stores/session', () => ({
	sessionStore: () => ({
		brand: { favicon: '' },
		isLoggedIn: state.loggedIn,
	}),
}))

// The card itself is the catalogue's component; the mock keeps this file about
// the landing page and still proves the course reached a card.
vi.mock('@/components/CourseCard.vue', () => ({
	default: defineComponent({
		props: ['course', 'to'],
		setup: (props) => () =>
			h('article', { 'data-testid': 'course-card' }, props.course?.title),
	}),
}))

import LandingPage from '@/pages/LandingPage.vue'

const Stub = defineComponent({ render: () => h('div') })

// The app's own `__`: a plain string, or an object with `format` when the
// message carries a numbered argument.
const translate = (message) => {
	if (!/{\d+}/.test(message)) return message
	return {
		format: (...args) =>
			message.replace(/{(\d+)}/g, (match, index) =>
				args[Number(index)] === undefined
					? match
					: String(args[Number(index)])
			),
	}
}

const mountPage = async () => {
	const router = createRouter({
		// The app serves the SPA under /lms, so a link to the catalogue reads
		// /lms/courses in the address bar.
		history: createMemoryHistory('/lms'),
		routes: [
			{ path: '/landing', name: 'Landing', component: LandingPage },
			{ path: '/courses', name: 'Courses', component: Stub },
			{ path: '/batches', name: 'Batches', component: Stub },
			{ path: '/programs', name: 'Programs', component: Stub },
			{ path: '/job-openings', name: 'Jobs', component: Stub },
			{ path: '/home', name: 'Home', component: Stub },
			{
				path: '/courses/:courseName',
				name: 'CourseDetail',
				component: Stub,
			},
		],
	})
	await router.push('/landing')
	const wrapper = mount(LandingPage, {
		global: {
			plugins: [router],
			mocks: { __: translate },
		},
	})
	await flushPromises()
	return wrapper
}

beforeEach(() => {
	vi.clearAllMocks()
	state.list.data = null
	state.resources = {}
	state.requests = []
	state.loggedIn = false
})

describe('LandingPage', () => {
	it('renders the hero for a guest', async () => {
		const wrapper = await mountPage()

		expect(wrapper.find('h1').text()).toBe('ConcreteInfo LMS')
		expect(wrapper.text()).toContain('Courses, quizzes and live batches')
		// The wordmark is in the header, so the product name appears twice.
		expect(wrapper.text()).toContain('Browse courses')
	})

	it('points the call to action at the catalogue and at the login page', async () => {
		const wrapper = await mountPage()

		const courses = wrapper.get('[data-testid="landing-cta-courses"]')
		expect(courses.attributes('href')).toBe('/lms/courses')

		const signIn = wrapper.get('[data-testid="landing-cta-signin"]')
		expect(signIn.attributes('href')).toContain('/login')

		// The header carries the same way in.
		const headerSignIn = wrapper.get(
			'[data-testid="landing-header-signin"]'
		)
		expect(headerSignIn.attributes('href')).toContain('/login')
		// The navbar is the public face of the site, so it says "Login" there.
		expect(headerSignIn.text()).toBe('Login')
	})

	it('renders a card for every course the catalogue returned', async () => {
		state.list.data = [
			{ name: 'concrete-basics', title: 'Concrete Basics' },
			{ name: 'mix-design', title: 'Mix Design' },
			{ name: 'site-qa', title: 'Site Quality Control' },
		]
		const wrapper = await mountPage()

		const cards = wrapper.findAll('[data-testid="landing-course"]')
		expect(cards).toHaveLength(3)
		expect(cards[0].text()).toContain('Concrete Basics')
		expect(cards[1].text()).toContain('Mix Design')
		expect(cards[2].text()).toContain('Site Quality Control')
	})

	it('asks for published courses, and for nothing a guest may not see', async () => {
		await mountPage()

		const list = state.requests.find(
			(request) => request.url === 'lms.lms.utils.get_courses'
		)
		expect(list).toBeTruthy()
		expect(list.filters).toMatchObject({ published: 1 })
		// `live` is what puts the instructor's featured courses first.
		expect(list.filters).toMatchObject({ live: 1 })

		const count = state.requests.find(
			(request) => request.url === 'lms.lms.utils.get_course_count'
		)
		expect(count.params.filters).toMatchObject({ published: 1 })

		// Nothing the page asks for is a guest-forbidden endpoint.
		for (const request of state.requests) {
			expect(request.url).toMatch(
				/^lms\.lms\.utils\.(get_courses|get_course_count|get_batch_count|get_course_categories)$/
			)
		}
	})

	it('shows the counts the server returned', async () => {
		state.resources['lms.lms.utils.get_course_count'] = { data: 24 }
		state.resources['lms.lms.utils.get_batch_count'] = { data: 3 }
		state.resources['lms.lms.utils.get_course_categories'] = {
			// The category list opens with an empty option, which is not a subject.
			data: [
				{ label: '', value: null },
				{ label: 'Civil', value: 'Civil' },
			],
		}
		const wrapper = await mountPage()

		const stats = wrapper.findAll('[data-testid="landing-stat"]')
		expect(stats).toHaveLength(3)
		expect(stats[0].text()).toContain('24')
		expect(stats[0].text()).toContain('Published courses')
		expect(stats[1].text()).toContain('3')
		expect(stats[1].text()).toContain('Live batches')
		expect(stats[2].text()).toContain('1')
		expect(stats[2].text()).toContain('Subject areas')
	})

	it('leaves the counts out when the server has not answered', async () => {
		const wrapper = await mountPage()

		const strip = wrapper.find('[data-testid="landing-stats"]')
		expect(strip.exists()).toBe(false)
	})

	it('says so when there is nothing published yet', async () => {
		state.list.data = []
		const wrapper = await mountPage()

		const empty = wrapper.find('[data-testid="landing-courses-empty"]')
		expect(empty.exists()).toBe(true)
		expect(wrapper.findAll('[data-testid="landing-course"]')).toHaveLength(
			0
		)
	})

	it('offers the dashboard to a signed-in visitor instead of the login', async () => {
		state.loggedIn = true
		const wrapper = await mountPage()

		const dashboard = wrapper.get(
			'[data-testid="landing-header-dashboard"]'
		)
		// The dashboard moved to /home; the link goes by route name, so it
		// followed it there.
		expect(dashboard.attributes('href')).toContain('/lms/home')

		const headerSignIn = wrapper.find(
			'[data-testid="landing-header-signin"]'
		)
		expect(headerSignIn.exists()).toBe(false)

		const signIn = wrapper.find('[data-testid="landing-cta-signin"]')
		expect(signIn.exists()).toBe(false)

		const dashboardCta = wrapper.find(
			'[data-testid="landing-cta-dashboard"]'
		)
		expect(dashboardCta.exists()).toBe(true)

		expect(wrapper.text()).toContain('My dashboard')
	})
})
