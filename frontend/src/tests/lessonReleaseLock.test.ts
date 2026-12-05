/**
 * A locked lesson has to say WHY it is locked: the lesson the learner has to
 * finish first, or the moment the lesson opens. The reason travels with the
 * outline (lock_reason, blocked_by, release_at), so this mounts the real
 * sidebar against a real outline and reads what it renders.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import StudentLessonSidebar from '@/components/StudentLessonSidebar.vue'
import { translate } from './helpers/translate'

const outline = vi.hoisted(() => [
	{
		name: 'CH-1',
		title: 'Chapter 1',
		idx: 1,
		lessons: [
			{ name: 'L1', title: 'Site Safety', number: '1-1', locked: 0 },
			{
				name: 'L2',
				title: 'Scaffolding',
				number: '1-2',
				locked: 1,
				lock_reason: 'complete_first',
				blocked_by: 'Site Safety',
			},
			{
				name: 'L3',
				title: 'Concrete Mix',
				number: '1-3',
				locked: 1,
				lock_reason: 'releases_at',
				release_at: '2026-12-06 09:00:00',
			},
			{
				name: 'L4',
				title: 'Site Visit',
				number: '1-4',
				locked: 1,
			},
		],
	},
])

vi.mock('vue-router', () => ({
	useRoute: () => ({ params: {}, query: {} }),
	useRouter: () => ({ push: vi.fn() }),
}))

vi.mock('frappe-ui', () => ({
	createResource: () => ({ data: outline, reload: vi.fn() }),
	Tooltip: {
		props: ['text'],
		template: '<span :data-tooltip="text"><slot /></span>',
	},
}))

vi.stubGlobal('__', translate)

const mountSidebar = () =>
	mount(StudentLessonSidebar, {
		props: { courseName: 'COURSE-1', courseTitle: 'Course 1' },
		global: {
			mocks: { __: translate },
			stubs: {
				'router-link': {
					template: '<a><slot /></a>',
				},
			},
		},
	})

describe('StudentLessonSidebar lock labels', () => {
	it('names the lesson to finish first', () => {
		const rows = mountSidebar().findAll('li li')

		expect(rows[1].text()).toContain('Finish Site Safety first')
	})

	it('names the moment the lesson opens', () => {
		const rows = mountSidebar().findAll('li li')

		expect(rows[2].text()).toContain('Opens on 06/12/2026')
	})

	it('keeps the lock announced for a screen reader', () => {
		const rows = mountSidebar().findAll('li li')

		expect(rows[1].find('.sr-only').text()).toBe('Locked')
		expect(rows[2].find('.sr-only').text()).toBe('Locked')
	})

	it('falls back to the generic reason when the server sends none', () => {
		const rows = mountSidebar().findAll('li li')

		expect(rows[3].text()).toContain(
			'Complete the previous lessons to unlock this one'
		)
	})

	it('does not label a lesson that is open', () => {
		const rows = mountSidebar().findAll('li li')

		expect(rows[0].text()).not.toContain('Finish')
		expect(rows[0].text()).not.toContain('Opens on')
	})
})
