/**
 * The sidebar's brand row is the UserDropdown trigger. Expanded, it must render
 * the rectangular ConcreteInfo lockup (the bundled 200x56 asset) — the wordmark
 * in the lockup replaces the app-name text line, so the round banner_image mark
 * and the duplicate name text are both gone. Collapsed, the rail is 56px wide —
 * under the brand kit's 120px minimum for the lockup — so the round emblem mark
 * (Website Settings banner_image, LMSLogo fallback) stands in there.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

const branding = {
	data: {
		app_name: 'ConcreteInfo LMS',
		banner_image: { file_url: '/files/Logo-concreteinfo.png' },
	},
}

const mocks = vi.hoisted(() => ({
	sidebarCollapsed: false,
}))

vi.mock('@/stores/sidebar', () => ({
	useSidebar: () => ({
		get isSidebarCollapsed() {
			return mocks.sidebarCollapsed
		},
	}),
}))

vi.mock('frappe-ui', () => ({
	Dialog: { template: `<div />` },
	Dropdown: {
		// Renders the trigger slot the way frappe-ui's Dropdown does.
		template: `<div><slot :open="false" :close="() => {}" /></div>`,
	},
	call: vi.fn(),
	// The component builds its own `apps` resource with this; appMenuItems
	// reads `.data` during render, so the stub must be an object.
	createResource: () => ({
		data: null,
		reload: vi.fn(() => Promise.resolve()),
		submit: vi.fn(() => Promise.resolve()),
	}),
	toast: { success: vi.fn(), error: vi.fn() },
}))

vi.mock('vue-router', () => ({
	useRouter: () => ({ push: vi.fn() }),
}))

vi.mock('@/stores/session', () => ({
	sessionStore: () => ({
		logout: { submit: vi.fn() },
		branding,
		isLoggedIn: true,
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
import LMSLogo from '@/components/Icons/LMSLogo.vue'
import lockupUrl from '@/assets/brand/logo.png'

let wrapper: VueWrapper | undefined

beforeEach(() => {
	setActivePinia(createPinia())
	mocks.sidebarCollapsed = false
})

afterEach(() => {
	wrapper?.unmount()
	wrapper = undefined
})

// AppSidebar passes no prop — upstream's composition dropped it — so collapse
// state reaches this component only through the sidebar store.
function build(isCollapsed = false) {
	mocks.sidebarCollapsed = isCollapsed
	wrapper = mount(UserDropdown)
	return wrapper
}

describe('the sidebar brand row', () => {
	it('renders the rectangular ConcreteInfo lockup when expanded', () => {
		const row = build()

		const logo = row.find('img')
		expect(logo.exists()).toBe(true)
		expect(logo.attributes('src')).toBe(lockupUrl)
		// No stretching: fixed height, natural width, letterboxed if ever boxed.
		expect(logo.classes()).toContain('h-8')
		expect(logo.classes()).toContain('object-contain')
		// The wordmark carries the brand name, so alt speaks it for screen
		// readers now that the text line is gone.
		expect(logo.attributes('alt')).toBe('ConcreteInfo LMS')
	})

	it('drops the round banner_image mark and the duplicate app-name text when expanded', () => {
		const row = build()

		expect(row.html()).not.toContain('/files/Logo-concreteinfo.png')
		// The user's name stays — this row is the user-menu trigger.
		expect(row.text()).toContain('amith haridas')
		// The lockup's own wordmark is the brand name now; no second copy.
		expect(row.text()).not.toContain('ConcreteInfo LMS')
	})

	it('falls back to the round emblem mark in the collapsed rail', () => {
		const row = build(true)

		const mark = row.find('img')
		expect(mark.exists()).toBe(true)
		expect(mark.attributes('src')).toBe('/files/Logo-concreteinfo.png')
		expect(row.html()).not.toContain(lockupUrl)
	})

	it('keeps the LMSLogo fallback in the collapsed rail without a banner image', () => {
		branding.data.banner_image = null

		const row = build(true)

		expect(row.find('img').exists()).toBe(false)
		expect(row.findComponent(LMSLogo).exists()).toBe(true)

		branding.data.banner_image = { file_url: '/files/Logo-concreteinfo.png' }
	})
})
