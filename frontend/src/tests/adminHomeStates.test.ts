import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, RouterLinkStub } from '@vue/test-utils'
import { nextTick } from 'vue'

const { resources, setFormSource } = vi.hoisted(() => ({
	resources: {} as Record<string, any>,
	setFormSource: vi.fn(),
}))

const COURSES_URL = 'lms.lms.api.get_created_courses'
const BATCHES_URL = 'lms.lms.api.get_created_batches'

vi.mock('frappe-ui', async () => {
	const { defineComponent, h, reactive } = await import('vue')
	return {
		Button: defineComponent({
			props: ['route', 'label'],
			emits: ['click'],
			setup(_, { slots, emit }) {
				return () =>
					h('button', { type: 'button', onClick: () => emit('click') }, [
						slots.prefix?.(),
						slots.default?.(),
					])
			},
		}),
		LoadingIndicator: defineComponent({
			setup: () => () =>
				h('span', {
					class: 'loading-indicator',
					role: 'status',
					'aria-label': 'Loading',
				}),
		}),
		createResource: (options: { url: string }) => {
			const resource = reactive({
				data: null as any[] | null,
				loading: true,
				reload: vi.fn(),
			})
			resources[options.url] = resource
			return resource
		},
	}
})

vi.mock('@/composables/formTracking', () => ({ setFormSource }))
// '@/utils' re-exports the video player, which reaches for window.matchMedia.
vi.mock('@/utils', () => ({ formatTime: (value: string) => value }))

vi.mock('@/components/CourseCard.vue', () => ({
	default: {
		props: ['course'],
		template: `<div data-testid="course-card">{{ course.title }}</div>`,
	},
}))

vi.mock('@/pages/Batches/components/BatchCard.vue', () => ({
	default: {
		props: ['batch'],
		template: `<div data-testid="batch-card">{{ batch.title }}</div>`,
	},
}))

vi.mock('@/pages/Home/LiveClassCard.vue', () => ({
	default: { template: `<div data-testid="live-class-card" />` },
}))

import AdminHome from '@/pages/Home/AdminHome.vue'

const mountHome = () =>
	mount(AdminHome, {
		global: {
			provide: { $user: { data: null }, $dayjs: () => ({}) },
			mocks: { __: (text: string) => text },
			stubs: { RouterLink: RouterLinkStub },
		},
	})

const resolve = async (url: string, data: any[], loading = false) => {
	resources[url].data = data
	resources[url].loading = loading
	await nextTick()
}

beforeEach(() => {
	for (const key of Object.keys(resources)) delete resources[key]
	setFormSource.mockClear()
})

describe('AdminHome empty and loading states', () => {
	it('does not flash the empty panel while resources are loading', () => {
		const wrapper = mountHome()

		expect(wrapper.text()).not.toContain('No courses created')
		expect(wrapper.find('[role="status"]').exists()).toBe(true)
	})

	it('keeps the empty panel hidden until both lists have settled empty', async () => {
		const wrapper = mountHome()
		await resolve(COURSES_URL, [])
		expect(wrapper.text()).not.toContain('No courses created')

		await resolve(BATCHES_URL, [])
		expect(wrapper.find('[role="status"]').exists()).toBe(false)

		expect(wrapper.text()).toContain('No courses created')
		expect(wrapper.text()).toContain(
			'There are no courses currently. Create your first course to get started!',
		)
		const panel = wrapper.get('.border-dashed')
		expect(panel.classes()).toContain('rounded-6')
		expect(panel.classes()).toContain('bg-surface-gray-1')

		const icon = panel.get('.lucide-graduation-cap')
		expect(icon.classes()).toContain('text-ink-gray-6')
		expect(icon.attributes('aria-hidden')).toBe('true')

		const button = panel.get('button')
		expect(button.text()).toContain('New Course')
		expect(button.find('.lucide-plus').exists()).toBe(true)
		await button.trigger('click')
		expect(setFormSource).toHaveBeenCalledWith('admin_home')
	})

	it('omits the empty panel when a created course exists', async () => {
		const wrapper = mountHome()
		await resolve(COURSES_URL, [{ name: 'c1', title: 'Concrete Basics' }])
		await resolve(BATCHES_URL, [])

		expect(wrapper.text()).not.toContain('No courses created')
		expect(wrapper.get('[data-testid="course-card"]').text()).toBe(
			'Concrete Basics',
		)
	})

	it('omits the empty panel when a created batch exists', async () => {
		const wrapper = mountHome()
		await resolve(COURSES_URL, [])
		await resolve(BATCHES_URL, [{ name: 'b1', title: 'Monday Batch' }])

		expect(wrapper.text()).not.toContain('No courses created')
		expect(wrapper.get('[data-testid="batch-card"]').text()).toBe(
			'Monday Batch',
		)
	})
})
