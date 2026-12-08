import { describe, expect, it, vi } from 'vitest'
import type { SettingsGroup } from '@/types/settingsSchema'

// The settings tree imports components that touch matchMedia at import time.
window.matchMedia ??= (() => ({
	matches: false,
	media: '',
	onchange: null,
	addListener: () => {},
	removeListener: () => {},
	addEventListener: () => {},
	removeEventListener: () => {},
	dispatchEvent: () => false,
})) as unknown as typeof window.matchMedia

// The session's user, as the user store hands it to the settings tree.
const session = { data: {} as Record<string, unknown> }
vi.mock('@/stores/user', () => ({
	usersStore: () => ({ userResource: session }),
}))

const { canOpenSettings, hasOrganisationRole, settingsTree } = await import(
	'@/components/Settings/settings'
)

const groupWithOrganisation = (): SettingsGroup => {
	const group = settingsTree.find((item) => item.items.some((i) => i.slug === 'organisation-progress'))
	if (!group) throw new Error('no group holds the organisation screens')
	return group
}

const slugsOffered = () =>
	groupWithOrganisation()
		.items.filter((item) => !item.condition || item.condition())
		.map((item) => item.slug)

describe('who may open Settings', () => {
	it('is closed to a plain learner', () => {
		session.data = { is_moderator: 0 }
		expect(canOpenSettings()).toBe(false)
		expect(hasOrganisationRole()).toBe(false)
	})

	it('is open to a Moderator, with the whole User Management group', () => {
		session.data = { is_moderator: 1 }
		expect(canOpenSettings()).toBe(true)
		expect(slugsOffered()).toEqual([
			'members',
			'organisation',
			'organisation-progress',
			'invites',
		])
	})

	it('offers an organisation Admin who is not a Moderator the two organisation screens and nothing else', () => {
		session.data = { is_moderator: 0, is_organisation_admin: 1 }
		expect(canOpenSettings()).toBe(true)
		expect(hasOrganisationRole()).toBe(true)
		expect(slugsOffered()).toEqual(['organisation', 'organisation-progress'])
	})

	it('offers an organisation Supervisor the same two, read-only', () => {
		session.data = { is_moderator: 0, is_organisation_supervisor: 1 }
		expect(canOpenSettings()).toBe(true)
		expect(slugsOffered()).toEqual(['organisation', 'organisation-progress'])
	})

	it('hides every other group from such a person', () => {
		session.data = { is_moderator: 0, is_organisation_admin: 1 }
		const visible = settingsTree
			.filter((group) => (group.audience ? group.audience() : false))
			.map((group) => group.label)
		expect(visible).toEqual([groupWithOrganisation().label])
	})
})
