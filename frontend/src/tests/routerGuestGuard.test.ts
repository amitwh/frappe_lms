/**
 * The way a guest gets in.
 *
 * A guest has no dashboard, so the dashboard route is not for them — but the
 * course list is not the front door either: the landing page is. The guard
 * sends a guest who lands on the dashboard route to the landing page, and
 * never to the course list.
 *
 * This drives the REAL router (`@/router`), so the guard under test is the one
 * the app runs. Its stores are stubbed: a guest has no user and no session,
 * and the settings the guard reads are the only thing that has to be right.
 */
import { describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'

const state = vi.hoisted(() => ({ allowGuestAccess: true }))

// The router imports frappe-ui for the onboarding call; the guard under test
// never reaches it, but the module still has to load.
vi.mock('frappe-ui', () => ({ call: vi.fn() }))

// The two pages the guard can land on, stubbed so the test does not pull the
// real ones (and their resources) in.
vi.mock('@/pages/LandingPage.vue', () => ({
	default: defineComponent({ render: () => h('div') }),
}))
vi.mock('@/pages/Home/Home.vue', () => ({
	default: defineComponent({ render: () => h('div') }),
}))

vi.mock('@/stores/user', () => ({
	usersStore: () => ({
		userResource: { promise: Promise.resolve(), data: null },
	}),
}))

vi.mock('@/stores/session', () => ({
	sessionStore: () => ({ isLoggedIn: false }),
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

import router from '@/router'

describe('the guest guard', () => {
	it('sends a guest off the dashboard route and onto the landing page', async () => {
		await router.push('/home')

		expect(router.currentRoute.value.name).toBe('Landing')
		expect(router.currentRoute.value.path).toBe('/')
	})

	it('never sends a guest to the course list', async () => {
		await router.push('/home')

		expect(router.currentRoute.value.name).not.toBe('Courses')
	})

	it('leaves a guest who lands on the landing page alone', async () => {
		await router.push('/')

		expect(router.currentRoute.value.name).toBe('Landing')
	})
})
