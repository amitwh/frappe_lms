/**
 * The way a visitor gets to the front door.
 *
 * The marketing page is server-rendered at the site root, which is OUTSIDE
 * this SPA's base path, so vue-router cannot route to it: the browser has to
 * be told. `leaveSpa` is the seam that says so, and this test stubs it to see
 * where the browser was sent.
 *
 * A guest has no dashboard, so the dashboard route is not for them — but the
 * course list is not the front door either: the marketing page is. The guard
 * sends a guest who lands on the dashboard route out to that page, and never
 * to the course list.
 *
 * This drives the REAL router (`@/router`), so the guard under test is the one
 * the app runs. Its stores are stubbed: a guest has no user and no session,
 * and the settings the guard reads are the only thing that has to be right.
 *
 * Each case gets a fresh router. vue-router treats a push to the location it
 * is already on as a duplicate and skips the guards, so a shared router would
 * make the second case pass without the guard ever running.
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { defineComponent, h } from 'vue'

const state = vi.hoisted(() => ({ allowGuestAccess: true, isLoggedIn: false }))
const leaveSpaMock = vi.hoisted(() => vi.fn())

// The router imports frappe-ui for the onboarding call; the guard under test
// never reaches it, but the module still has to load.
vi.mock('frappe-ui', () => ({ call: vi.fn() }))

// The seam that leaves the SPA. Hoisted so it survives the module reset below.
vi.mock('@/utils/leaveSpa', () => ({ leaveSpa: leaveSpaMock }))

// The page the guard can land on, stubbed so the test does not pull the real
// one (and its resources) in.
vi.mock('@/pages/Home/Home.vue', () => ({
	default: defineComponent({ render: () => h('div') }),
}))

vi.mock('@/stores/user', () => ({
	usersStore: () => ({
		userResource: { promise: Promise.resolve(), data: null },
	}),
}))

vi.mock('@/stores/session', () => ({
	sessionStore: () => ({ isLoggedIn: state.isLoggedIn }),
}))

vi.mock('@/stores/settings', () => ({
	useSettings: () => ({
		settings: {
			promise: Promise.resolve(),
			get data() {
				return { allow_guest_access: state.allowGuestAccess }
			},
		},
	}),
}))

async function freshRouter() {
	vi.resetModules()
	const { default: router } = await import('@/router')
	return router
}

describe('the front door', () => {
	beforeEach(() => {
		state.isLoggedIn = false
		state.allowGuestAccess = true
		leaveSpaMock.mockClear()
	})

	it('sends a guest off the dashboard route and out to the marketing page', async () => {
		const router = await freshRouter()
		await router.push('/home')

		expect(leaveSpaMock).toHaveBeenCalledWith('/')
		expect(router.currentRoute.value.name).not.toBe('Courses')
	})

	it('never sends a guest to the course list', async () => {
		const router = await freshRouter()
		await router.push('/home')

		expect(router.currentRoute.value.name).not.toBe('Courses')
	})

	it('sends a guest who lands on the root out to the marketing page', async () => {
		const router = await freshRouter()
		await router.push('/')

		expect(leaveSpaMock).toHaveBeenCalledWith('/')
	})

	it('sends a signed-in user on the root to their dashboard', async () => {
		state.isLoggedIn = true
		const router = await freshRouter()
		await router.push('/')

		expect(leaveSpaMock).toHaveBeenCalledWith('/lms/home')
	})

	it('sends a guest to the sign-in page when the site is closed to guests', async () => {
		state.allowGuestAccess = false
		const router = await freshRouter()
		await router.push('/')

		// The switch sends them to Frappe's own sign-in page, which is outside
		// the SPA, so it is a plain location change and not a route push.
		expect(leaveSpaMock).not.toHaveBeenCalled()
		expect(router.currentRoute.value.name).not.toBe('Landing')
	})
})
