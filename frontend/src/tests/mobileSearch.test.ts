/**
 * Search is reachable on a phone, where there is no sidebar: the home header
 * carries a search button, and the palette itself plus its keyboard shortcut
 * are mounted once in App.vue for every layout.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

const { mobile, route } = vi.hoisted(() => ({
	mobile: { value: false },
	route: { query: {} as Record<string, string>, path: '/' },
}))

vi.mock('frappe-ui', () => ({
	FrappeUIProvider: { template: '<div><slot /></div>' },
	LoadingIndicator: { template: '<div />' },
	call: vi.fn(() => Promise.resolve(0)),
	usePageMeta: vi.fn(),
	createResource: () => ({
		data: null,
		loading: false,
		promise: Promise.resolve(),
		reload: vi.fn(() => Promise.resolve()),
		submit: vi.fn(),
	}),
}))

vi.mock('reka-ui', () => ({
	ConfigProvider: { template: '<div><slot /></div>' },
}))

vi.mock('vue-router', () => ({
	useRoute: () => route,
}))

vi.mock('@/utils/composables', async () => {
	const { computed } = await import('vue')
	return {
		useScreenSize: () => ({ isMobile: computed(() => mobile.value) }),
	}
})

vi.mock('@/utils/textDirection', () => ({ textDirection: () => 'ltr' }))
vi.mock('@/utils/dialogs', () => ({
	Dialogs: { template: '<div data-testid="dialogs" />' },
}))
vi.mock('@/utils/onboarding', () => ({ seesOnboarding: () => false }))
vi.mock('@framework/ui/components/Onboarding/index', () => ({
	showHelpModal: { value: false },
}))
vi.mock('@/stores/user', () => ({
	usersStore: () => ({ userResource: { data: null } }),
}))
vi.mock('@/stores/session', () => ({
	sessionStore: () => ({ brand: { favicon: '' } }),
}))
vi.mock('@/composables/dialogLayering', () => ({
	useDialogLayering: vi.fn(),
}))

vi.mock('@/components/Layouts/DesktopLayout.vue', () => ({
	default: { template: '<div><slot /></div>' },
}))
vi.mock('@/components/Layouts/MobileLayout.vue', () => ({
	default: { template: '<div><slot /></div>' },
}))
vi.mock('@/components/Layouts/NoSidebarLayout.vue', () => ({
	default: { template: '<div><slot /></div>' },
}))
vi.mock('@/components/InstallPrompt.vue', () => ({
	default: { template: '<div />' },
}))
vi.mock('@/components/Notifications/NotificationPanel.vue', () => ({
	default: { template: '<div />' },
}))
vi.mock('@/components/ContinueCoursePanel.vue', () => ({
	default: { template: '<div />' },
}))
vi.mock('@/components/CommandPalette/CommandPalette.vue', () => ({
	default: {
		name: 'CommandPalette',
		props: ['modelValue'],
		emits: ['update:modelValue'],
		template: '<div data-testid="command-palette" />',
	},
}))

vi.mock('@/pages/Home/StudentHome.vue', () => ({
	default: { template: '<div data-testid="student-home" />' },
}))
vi.mock('@/pages/Home/AdminHome.vue', () => ({
	default: { template: '<div data-testid="admin-home" />' },
}))
vi.mock('@/pages/Home/Streak.vue', () => ({
	default: { template: '<div />' },
}))

const translate = (text: string) => {
	const result = new String(text)
	;(result as any).format = (...args: unknown[]) =>
		text.replace(/\{(\d+)\}/g, (_, index) => String(args[Number(index)] ?? ''))
	return result
}
vi.stubGlobal('__', translate)

import App from '@/App.vue'
import Home from '@/pages/Home/Home.vue'
import { useSettings } from '@/stores/settings'

let wrapper: VueWrapper | undefined

beforeEach(() => {
	setActivePinia(createPinia())
	mobile.value = false
	route.query = {}
	route.path = '/'
})

afterEach(() => {
	wrapper?.unmount()
	wrapper = undefined
})

const mountApp = () => {
	wrapper = mount(App, {
		global: {
			stubs: { RouterView: true, 'router-view': true },
			mocks: { __: translate },
		},
	})
	return wrapper
}

const mountHome = (userData: Record<string, unknown> | null) => {
	wrapper = mount(Home, {
		global: {
			provide: {
				$user: { data: userData },
				$dayjs: () => ({ format: () => '2026-12-28' }),
			},
			mocks: { __: translate },
		},
	})
	return wrapper
}

const TEACHER = {
	name: 'teacher@example.com',
	full_name: 'Teacher',
	is_moderator: 1,
}

describe('the command palette in App', () => {
	it('mounts the palette bound to the store', async () => {
		const app = mountApp()
		const palette = app.findComponent({ name: 'CommandPalette' })
		const settings = useSettings()

		expect(palette.exists()).toBe(true)
		expect(palette.props('modelValue')).toBe(false)

		settings.isCommandPaletteOpen = true
		await nextTick()

		expect(palette.props('modelValue')).toBe(true)
	})

	it('mounts the palette on the mobile and no-sidebar layouts too', () => {
		mobile.value = true
		route.path = '/setup'

		const app = mountApp()

		expect(app.findComponent({ name: 'CommandPalette' }).exists()).toBe(true)
	})

	it('opens the palette from Ctrl+K', async () => {
		const app = mountApp()
		const settings = useSettings()

		document.body.dispatchEvent(
			new KeyboardEvent('keydown', {
				key: 'k',
				ctrlKey: true,
				bubbles: true,
				cancelable: true,
			})
		)
		await nextTick()

		expect(settings.isCommandPaletteOpen).toBe(true)
		expect(
			app.findComponent({ name: 'CommandPalette' }).props('modelValue')
		).toBe(true)
	})
})

describe('the search button on the phone home header', () => {
	it('opens the command palette', async () => {
		mobile.value = true
		const home = mountHome(TEACHER)
		const settings = useSettings()

		const button = home.find('button[aria-label="Search"]')
		expect(button.exists()).toBe(true)
		expect(button.attributes('type')).toBe('button')
		expect(button.classes()).toContain('size-11')
		expect(button.find('.lucide-search').exists()).toBe(true)

		await button.trigger('click')

		expect(settings.isCommandPaletteOpen).toBe(true)
	})

	it('is left off the desktop header', () => {
		mobile.value = false
		const home = mountHome(TEACHER)

		expect(home.find('button[aria-label="Search"]').exists()).toBe(false)
	})

	it('is not shown without a signed-in user', async () => {
		mobile.value = true
		const home = mountHome(null)
		await flushPromises()

		expect(home.find('button[aria-label="Search"]').exists()).toBe(false)
	})
})
