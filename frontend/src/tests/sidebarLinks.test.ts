/**
 * The sidebar's own gates: which entries a role earns. The global
 * Leaderboard's API is LMS Students only (it 403s everyone else), so the nav
 * entry mirrors that exact server check — the roles list get_user_info ships —
 * instead of offering every logged-in user a link that dead-ends on the error
 * page.
 */
import { describe, expect, it, vi } from 'vitest'

vi.hoisted(() => {
	// @/utils pulls in plyr, which touches matchMedia at import time.
	if (!window.matchMedia)
		Object.assign(window, {
			matchMedia: () => ({
				matches: false,
				addEventListener: () => {},
				removeEventListener: () => {},
			}),
		})
})

// The session user getSidebarLinks reads; seeded per test below.
const user = { data: null as Record<string, unknown> | null }
vi.mock('@/stores/user', () => ({ usersStore: () => ({ userResource: user }) }))

// getSidebarItems reads the settings resource for Contact Us and the
// programs resource through checkIfCanAddProgram; neither is loaded here.
vi.mock('@/stores/settings', () => ({
	useSettings: () => ({ settings: { data: null }, programs: { data: null } }),
}))

import { getSidebarLinks } from '@/utils'

const labels = () =>
	getSidebarLinks().flatMap((section) => section.items.map((item) => item.label))

describe('getSidebarLinks', () => {
	it('shows Leaderboard to an LMS Student', () => {
		user.data = {
			email: 'learner@example.com',
			roles: ['LMS Student'],
		}
		expect(labels()).toContain('Leaderboard')
	})

	it('hides Leaderboard from a logged-in user without the role', () => {
		// An instructor is logged in (Home and Courses show), but the global
		// board 403s them server-side — the entry must not be offered.
		user.data = {
			email: 'author@example.com',
			roles: ['Course Creator'],
		}
		const shown = labels()
		expect(shown).not.toContain('Leaderboard')
		expect(shown).toContain('Courses')
	})

	it('hides Leaderboard from a guest', () => {
		user.data = null
		expect(labels()).not.toContain('Leaderboard')
	})

	it('shows Analytics to a Moderator and to a System Manager', () => {
		user.data = { email: 'mod@example.com', is_moderator: true }
		expect(labels()).toContain('Analytics')

		user.data = { email: 'admin@example.com', is_system_manager: true }
		expect(labels()).toContain('Analytics')
	})

	it('hides Analytics from instructors, learners and guests', () => {
		user.data = { email: 'author@example.com', is_instructor: true }
		expect(labels()).not.toContain('Analytics')

		user.data = { email: 'learner@example.com', roles: ['LMS Student'] }
		expect(labels()).not.toContain('Analytics')

		user.data = null
		expect(labels()).not.toContain('Analytics')
	})
})
