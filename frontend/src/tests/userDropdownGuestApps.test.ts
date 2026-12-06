/**
 * frappe.apps.get_apps is not a guest method: a signed-out visitor gets a
 * 403 from it. The sidebar's user dropdown built that resource with auto, so
 * every public page - the landing page, a course page - asked for the app
 * list on load and carried the refusal in the browser console. The list is
 * only meaningful to a signed-in user anyway (the Apps menu itself is gated
 * behind the system_user cookie), so the fetch waits for a session that
 * names one.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

const mocks = vi.hoisted(() => ({
	sessionUser: null as string | null,
	resources: {} as Record<string, any>,
}))

vi.mock('frappe-ui', () => ({
	Dialog: { template: `<div />` },
	Dropdown: {
		template: `<div><slot :open="false" :close="() => {}" /></div>`,
	},
	call: vi.fn(),
	createResource: (options: any) => {
		const resource = {
			data: null,
			// frappe-ui fetches at once when the resource is created with
			// auto - that eager call is the one a guest cannot make.
			fetched: Boolean(options.auto),
			reload: vi.fn(() => Promise.resolve()),
			submit: vi.fn(() => Promise.resolve()),
			reset: vi.fn(),
			update: vi.fn(),
		}
		mocks.resources[options.url] = resource
		return resource
	},
	toast: { success: vi.fn(), error: vi.fn() },
}))

vi.mock('vue-router', () => ({
	useRouter: () => ({ push: vi.fn() }),
}))

vi.mock('@/stores/session', () => ({
	sessionStore: () => ({
		logout: { submit: vi.fn() },
		branding: {
			data: { app_name: 'ConcreteInfo LMS', banner_image: null },
		},
		get isLoggedIn() {
			return mocks.sessionUser !== null
		},
	}),
}))

vi.mock('@/stores/user', () => ({
	usersStore: () => ({
		userResource: {
			data: {
				username: 'amith',
				full_name: 'amith haridas',
				is_moderator: false,
			},
		},
	}),
}))

vi.mock('@/stores/settings', () => ({
	useSettings: () => ({ settings: { data: null } }),
}))

vi.mock('@/utils', () => ({
	convertToTitleCase: (value: string) => value,
}))

vi.mock('@/components/Settings/settings', () => ({
	canOpenSettings: () => false,
}))

vi.mock('@/components/Settings/Settings.vue', () => ({
	default: { template: `<div />` },
}))

vi.stubGlobal('__', (message: string) => message)

import UserDropdown from '@/components/Sidebar/UserDropdown.vue'

let wrapper: VueWrapper | undefined

beforeEach(() => {
	setActivePinia(createPinia())
	mocks.sessionUser = null
	mocks.resources = {}
})

afterEach(() => {
	wrapper?.unmount()
	wrapper = undefined
})

describe('the apps list behind the user dropdown', () => {
	it('asks for nothing from a signed-out visitor', () => {
		wrapper = mount(UserDropdown, { props: { isCollapsed: false } })

		const apps = mocks.resources['frappe.apps.get_apps']
		expect(apps).toBeDefined()
		// No eager fetch, so no 403 lands in the console of a public page.
		expect(apps.fetched).toBe(false)
		expect(apps.reload).not.toHaveBeenCalled()
	})

	it('fetches the list once a session names a user', () => {
		mocks.sessionUser = 'amith@example.com'

		wrapper = mount(UserDropdown, { props: { isCollapsed: false } })

		const apps = mocks.resources['frappe.apps.get_apps']
		expect(apps.reload).toHaveBeenCalled()
	})
})
