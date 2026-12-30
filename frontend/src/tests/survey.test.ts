import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { resultSummary } from '@/utils/survey'

const { call } = vi.hoisted(() => ({ call: vi.fn() }))
vi.mock('frappe-ui', () => ({
	call,
	toast: { success: vi.fn(), error: vi.fn() },
	Button: {
		props: ['disabled'],
		emits: ['click'],
		template: `<button :disabled="disabled" @click="$emit('click')"><slot name="prefix" /><slot /></button>`,
	},
	Dialog: {
		props: ['open'],
		template: '<div v-if="open"><slot /><slot name="actions" /></div>',
	},
	FormControl: { template: '<input />' },
}))

import CourseSurvey from '@/components/Courses/CourseSurvey.vue'

const translate = (window as unknown as { __: unknown }).__
const global = { mocks: { __: translate } }

describe('course feedback', () => {
	it('sends the chosen rating once and then offers nothing', async () => {
		call.mockResolvedValueOnce({
			can_answer: true,
			questions: [{ name: 'q1', question: 'Useful?', kind: 'Rating' }],
		})
		const wrapper = mount(CourseSurvey, { props: { course: 'c' }, global })
		await flushPromises()
		const button = (text: string) =>
			wrapper.findAll('button').find((b) => b.text() === text)!

		await button('Give feedback').trigger('click')
		expect(button('Send feedback').attributes('disabled')).toBeDefined()
		await button('4').trigger('click')
		call.mockResolvedValueOnce(null)
		await button('Send feedback').trigger('click')
		await flushPromises()

		expect(call).toHaveBeenLastCalledWith('lms.lms.surveys.submit_survey', {
			course: 'c',
			answers: { q1: 4 },
		})
		expect(wrapper.text()).toBe('')
	})

	it('words each kind of result', () => {
		expect(
			resultSummary({
				question: 'q',
				kind: 'Rating',
				answers: 3,
				average: 4.3,
			}),
		).toContain('4.3 out of 5')
		expect(
			resultSummary({ question: 'q', kind: 'Yes or No', answers: 4, yes: 3 }),
		).toContain('3 of 4')
		expect(resultSummary({ question: 'q', kind: 'Text', answers: 0 })).toBe(
			'No answers yet',
		)
	})
})
