import { describe, expect, it, vi } from 'vitest'
import { mount, RouterLinkStub } from '@vue/test-utils'
import SectionHeader from '@/components/SectionHeader.vue'

const translate = vi.fn((text: string) => text)

const mountHeader = (props: Record<string, unknown>) =>
	mount(SectionHeader, {
		props,
		global: {
			mocks: { __: translate },
			stubs: { RouterLink: RouterLinkStub },
		},
	})

describe('SectionHeader', () => {
	it('renders the title as a section heading', () => {
		const wrapper = mountHeader({ title: 'Upcoming Evaluations' })
		const heading = wrapper.get('h2')

		expect(heading.text()).toBe('Upcoming Evaluations')
		expect(heading.classes()).toContain('text-lg-semibold')
		expect(heading.classes()).toContain('text-ink-gray-9')
	})

	it('omits the link when no destination is passed', () => {
		const wrapper = mountHeader({ title: 'Upcoming Live Classes' })

		expect(wrapper.find('a').exists()).toBe(false)
		expect(wrapper.findComponent(RouterLinkStub).exists()).toBe(false)
	})

	it('renders a see-all router link when a destination is passed', () => {
		const wrapper = mountHeader({
			title: 'My Courses',
			to: { name: 'Courses' },
		})
		const link = wrapper.getComponent(RouterLinkStub)

		expect(link.props('to')).toEqual({ name: 'Courses' })
		expect(link.text()).toContain('See all')
	})

	it('uses and translates a custom link label', () => {
		translate.mockClear()
		const wrapper = mountHeader({
			title: 'Courses Created',
			to: { name: 'Courses' },
			linkLabel: 'Browse courses',
		})

		expect(wrapper.getComponent(RouterLinkStub).text()).toContain(
			'Browse courses',
		)
		expect(wrapper.text()).not.toContain('See all')
		expect(translate).toHaveBeenCalledWith('Browse courses')
	})

	it('marks the trailing arrow as decorative and direction-aware', () => {
		const wrapper = mountHeader({
			title: 'My Batches',
			to: { name: 'Batches' },
		})
		const arrow = wrapper.get('.lucide-move-right')

		expect(arrow.classes()).toContain('rtl:rotate-180')
		expect(arrow.attributes('aria-hidden')).toBe('true')
	})
})
