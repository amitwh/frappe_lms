/**
 * The leaderboard page: what it draws off `get_leaderboard`, and that a period
 * switch asks again with the new period rather than re-showing the old board.
 *
 * The resource is the mocked one, so the rows here are the API's shape
 * (member_name, points) — the server never returns the member login email,
 * and member_name, not full_name, is the joined name it returns.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { defineComponent, h } from 'vue'

// The state the page's createResource hands back, shared so a test can seed a
// board, an error or an empty response before mounting.
const leaderboardState = {
	data: null,
	loading: false,
	error: null,
	reload: vi.fn(),
}

// The params of every fetch, in order, so a refetch is checkable for carrying
// the new period rather than merely for having happened.
const requestedParams = []

vi.mock('frappe-ui', () => ({
	Button: defineComponent({
		props: ['label'],
		setup:
			(p, { slots }) =>
			() =>
				h('button', p.label ?? slots.default?.()),
	}),
	Badge: defineComponent({
		setup:
			(_, { slots }) =>
			() =>
				h('span', slots.default?.()),
	}),
	Breadcrumbs: defineComponent({ setup: () => () => h('nav') }),
	Tooltip: defineComponent({
		setup:
			(_, { slots }) =>
			() =>
				h('span', slots.default?.()),
	}),
	Avatar: defineComponent({ setup: () => () => h('span') }),
	// One button per option, so a test drives the toggle the way a user does.
	TabButtons: defineComponent({
		props: ['modelValue', 'options'],
		emits: ['update:modelValue'],
		setup:
			(props, { emit }) =>
			() =>
				h(
					'div',
					{ 'data-testid': 'period-toggle' },
					props.options.map((option) =>
						h(
							'button',
							{
								key: option.value,
								'data-testid': `period-${option.value}`,
								onClick: () =>
									emit('update:modelValue', option.value),
							},
							option.label
						)
					)
				),
	}),
	createResource: vi.fn((options) => {
		// reload re-reads makeParams, as frappe-ui does, so each fetch records
		// the period the page was showing when it fired. The creation-time
		// record stands in for the auto fetch.
		const record = () => requestedParams.push(options.makeParams())
		record()
		leaderboardState.reload.mockImplementation(record)
		return leaderboardState
	}),
	usePageMeta: vi.fn(),
}))

// sessionStore imports frappe-ui itself and would bypass the mock above.
vi.mock('@/stores/session', () => ({
	sessionStore: () => ({ brand: { favicon: '' } }),
}))

import Leaderboard from '@/pages/Leaderboard.vue'

const Stub = defineComponent({ render: () => h('div') })

const mountPage = async () => {
	const router = createRouter({
		history: createMemoryHistory(),
		routes: [
			{ path: '/leaderboard', name: 'Leaderboard', component: Stub },
		],
	})
	await router.push('/leaderboard')
	const wrapper = mount(Leaderboard, {
		global: {
			plugins: [router],
			// vi.stubGlobal doesn't reach a template's `_ctx.__`.
			mocks: { __: (text) => text },
		},
	})
	await flushPromises()
	return wrapper
}

beforeEach(() => {
	vi.clearAllMocks()
	requestedParams.length = 0
	leaderboardState.data = null
	leaderboardState.loading = false
	leaderboardState.error = null
})

describe('Leaderboard', () => {
	it('renders the ranked rows with en-IN formatted points', async () => {
		leaderboardState.data = [
			{
				member_name: 'Alpha Learner',
				points: 125000,
			},
			{
				member_name: 'Beta Learner',
				points: 98000,
			},
			{
				member_name: 'Gamma Learner',
				points: 1200,
			},
		]
		const wrapper = await mountPage()

		const rows = wrapper.findAll('[data-testid="leaderboard-row"]')
		expect(rows).toHaveLength(3)

		// Rank and name in arrival order — the server already sorts, highest first.
		expect(rows[0].text()).toContain('1')
		expect(rows[0].text()).toContain('Alpha Learner')
		expect(rows[1].text()).toContain('2')
		expect(rows[1].text()).toContain('Beta Learner')
		expect(rows[2].text()).toContain('Gamma Learner')

		// Indian grouping: 1,25,000 rather than 125,000.
		expect(rows[0].text()).toContain('1,25,000')
		expect(rows[1].text()).toContain('98,000')

		// No login email reaches the page: rows carry names and points only.
		expect(wrapper.text()).not.toContain('@')
	})

	it('says the board is capped, whatever the period', async () => {
		leaderboardState.data = [
			{
				member_name: 'Alpha Learner',
				points: 10,
			},
		]
		const wrapper = await mountPage()

		expect(wrapper.text()).toContain('Top 50')
	})

	it('refetches with the new period when the toggle changes', async () => {
		leaderboardState.data = []
		const wrapper = await mountPage()

		expect(requestedParams).toEqual([{ period: 'all' }])

		await wrapper.find('[data-testid="period-month"]').trigger('click')
		await flushPromises()

		expect(requestedParams).toEqual([
			{ period: 'all' },
			{ period: 'month' },
		])
	})

	it('shows the empty state when nobody has points', async () => {
		leaderboardState.data = []
		const wrapper = await mountPage()

		expect(wrapper.text()).toContain('No points yet')
		expect(wrapper.find('[data-testid="leaderboard-row"]').exists()).toBe(
			false
		)
	})

	it('shows the no-access message when the server refuses with 403', async () => {
		// The global board is LMS Students only; anyone else gets a
		// PermissionError, which the shared error surface words as access.
		leaderboardState.error = {
			status: 403,
			exc_type: 'PermissionError',
			messages: [
				'The global leaderboard is visible to LMS Students only.',
			],
		}
		const wrapper = await mountPage()

		expect(wrapper.text()).toContain('You do not have access to this')
		expect(wrapper.find('[data-testid="leaderboard-row"]').exists()).toBe(
			false
		)
	})
})
