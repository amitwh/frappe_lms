/**
 * How a sponsor reaches the certificate verification page.
 *
 * The page is for someone who has no account on the site, so the guard must
 * not send a guest to the sign-in page when the site is closed to guests. The
 * route says so itself, with `meta.guestAccess`, so the exemption is declared
 * next to the route rather than hard-coded in the guard.
 *
 * This drives the REAL router (`@/router`) and the REAL route table
 * (`@/routes`), so a route that lost its exemption, or a guard that stopped
 * honouring it, fails here.
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { defineComponent, h } from 'vue'

const state = vi.hoisted(() => ({ allowGuestAccess: true, isLoggedIn: false }))

// The router imports frappe-ui for the onboarding call; the guard under test
// never reaches it, but the module still has to load.
vi.mock('frappe-ui', () => ({ call: vi.fn() }))

// The page the guard can land on, stubbed so the test does not pull the real
// one (and its resources) in.
vi.mock('@/pages/CertificateVerify.vue', () => ({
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

describe('the certificate verification route', () => {
	beforeEach(() => {
		state.isLoggedIn = false
		state.allowGuestAccess = true
	})

	it('is in the route table, open to guests', async () => {
		const { routes } = await import('@/routes')
		const route = routes.find((r) => r.name === 'CertificateVerify')

		expect(route?.path).toBe('/certificates/verify/:code')
		expect(route?.meta?.guestAccess).toBe(true)
	})

	it('lets a guest reach it when the site is closed to guests', async () => {
		state.allowGuestAccess = false
		const router = await freshRouter()
		await router.push('/certificates/verify/abc123')

		expect(router.currentRoute.value.name).toBe('CertificateVerify')
	})

	it('still sends a guest away from a route that is not open to guests', async () => {
		state.allowGuestAccess = false
		const router = await freshRouter()
		await router.push('/quizzes')

		expect(router.currentRoute.value.name).not.toBe('Quizzes')
	})

	it('lets a signed-in user reach it too', async () => {
		state.isLoggedIn = true
		const router = await freshRouter()
		await router.push('/certificates/verify/abc123')

		expect(router.currentRoute.value.name).toBe('CertificateVerify')
	})
})
