/**
 * The lesson Discussion section: what it draws off `get_questions_for_lesson`,
 * what it sends when a learner asks or answers, and who is offered the
 * accept button.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

const resources = vi.hoisted(() => ({ byUrl: {} as Record<string, any> }))

vi.mock('frappe-ui', async () => {
	const { reactive } = await import('vue')
	return {
		createResource: (config: any) => {
			const resource: any = reactive({
				data: null,
				error: null,
				loading: false,
				_config: config,
				reload: vi.fn(),
				submit: vi.fn((_params: unknown, handlers: any) => {
					handlers?.onSuccess?.('NEW-ROW')
					return Promise.resolve('NEW-ROW')
				}),
			})
			resources.byUrl[config.url] = resource
			return resource
		},
		Button: {
			name: 'Button',
			props: ['label', 'loading'],
			template: `<button><slot name="prefix" />{{ label }}<slot /></button>`,
		},
		Badge: { name: 'Badge', template: `<span><slot /></span>` },
		toast: { success: vi.fn(), error: vi.fn() },
	}
})

// The real editor is tiptap; the component only needs content out and `change` back.
// LessonDiscussion loads the editor lazily (`defineAsyncComponent`), and Vue
// unwraps a dynamic import's `.default` only when the module reports
// `__esModule` (runtime-core's async loader). Vitest's factory mock does not
// report it on its own, so without the flag Vue treats the mock's namespace as
// the component and the editor never renders.
vi.mock('@/components/RichTextEditor.vue', () => ({
	__esModule: true,
	default: {
		name: 'RichTextEditor',
		props: ['content', 'ariaLabel'],
		emits: ['change'],
		template: `<textarea :aria-label="ariaLabel" :value="content" @input="$emit('change', $event.target.value)" />`,
	},
}))

vi.mock('@/utils', () => ({ timeAgo: () => '2 hours ago' }))

import LessonDiscussion from '@/components/LessonDiscussion.vue'

const API = 'lms.lms.api_lesson_qa'
const LIST = `${API}.get_questions_for_lesson`

// Mirrors src/translation.js: a string with {0} returns a { format } object.
const translate = (text: string) =>
	/{\d+}/.test(text)
		? {
				format: (...args: unknown[]) =>
					text.replace(/{(\d+)}/g, (_, i) => String(args[Number(i)])),
		  }
		: text
vi.stubGlobal('__', translate)

const board = (canAccept: boolean) => ({
	can_accept: canAccept,
	questions: [
		{
			name: 'Q1',
			question: '<p>Why does the slump drop?</p>',
			author_name: 'Asha Asker',
			creation: '2026-12-01 10:00:00',
			answers: [
				{
					name: 'A1',
					answer: '<p>Check the admixture dose.</p>',
					author_name: 'Ira Instructor',
					creation: '2026-12-01 11:00:00',
					accepted: 1,
				},
				{
					name: 'A2',
					answer: '<p>Look at the haul time.</p>',
					author_name: 'Pavan Peer',
					creation: '2026-12-01 12:00:00',
					accepted: 0,
				},
			],
		},
	],
})

const open = async (data: unknown, props: Record<string, unknown> = {}) => {
	const wrapper = mount(LessonDiscussion, {
		props: { lesson: 'LESSON-1', ...props },
		global: { mocks: { __: translate } },
	})
	resources.byUrl[LIST].data = data
	await flushPromises()
	return wrapper
}

const button = (wrapper: any, text: string) =>
	wrapper.findAll('button').find((b: any) => b.text() === text)

// The editor loads lazily, so wait for it before typing.
const type = async (wrapper: any, text: string) => {
	await vi.dynamicImportSettled()
	await flushPromises()
	await wrapper.find('textarea').setValue(text)
}

beforeEach(() => {
	resources.byUrl = {}
	delete (window as any).read_only_mode
})

describe('LessonDiscussion', () => {
	it('asks for the questions of its lesson', async () => {
		await open(board(false))

		const config = resources.byUrl[LIST]._config
		expect(config.makeParams()).toEqual({ lesson: 'LESSON-1' })
		expect(config.auto).toBe(true)
	})

	it('lists questions and answers with names and marks the accepted one', async () => {
		const wrapper = await open(board(false))

		expect(wrapper.text()).toContain('Why does the slump drop?')
		expect(wrapper.text()).toContain('Check the admixture dose.')
		expect(wrapper.text()).toContain('Asha Asker')
		expect(wrapper.text()).toContain('Pavan Peer')
		const answers = wrapper.findAll('[data-testid="qa-answer"]')
		expect(answers[0].text()).toContain('Accepted')
		expect(answers[1].text()).not.toContain('Accepted')
	})

	it('says so when nobody has asked yet', async () => {
		const wrapper = await open({ can_accept: false, questions: [] })

		expect(wrapper.text()).toContain('No questions yet')
	})

	it('shows why the list failed and offers a retry, not a form', async () => {
		const wrapper = await open(null)
		resources.byUrl[LIST].error = { messages: ['No access to this discussion.'] }
		await flushPromises()

		expect(wrapper.text()).toContain('No access to this discussion.')
		expect(button(wrapper, 'Ask a question')).toBeUndefined()
		await button(wrapper, 'Reload')!.trigger('click')

		expect(resources.byUrl[LIST].reload).toHaveBeenCalled()
	})

	it('posts a question and reloads the list', async () => {
		const wrapper = await open({ can_accept: false, questions: [] })

		await button(wrapper, 'Ask a question')!.trigger('click')
		await type(wrapper, '<p>How long to cure?</p>')
		await button(wrapper, 'Post question')!.trigger('click')
		await flushPromises()

		expect(
			resources.byUrl[`${API}.create_question`].submit.mock.calls[0][0]
		).toEqual({ lesson: 'LESSON-1', question: '<p>How long to cure?</p>' })
		expect(resources.byUrl[LIST].reload).toHaveBeenCalled()
		expect(wrapper.find('textarea').exists()).toBe(false)
	})

	it('does not post empty editor markup', async () => {
		const wrapper = await open({ can_accept: false, questions: [] })

		await button(wrapper, 'Ask a question')!.trigger('click')
		await type(wrapper, '<p></p>')
		await button(wrapper, 'Post question')!.trigger('click')
		await flushPromises()

		expect(
			resources.byUrl[`${API}.create_question`].submit
		).not.toHaveBeenCalled()
	})

	it('posts an answer against its question', async () => {
		const wrapper = await open(board(false))

		await button(wrapper, 'Answer')!.trigger('click')
		await type(wrapper, '<p>Add water at site? No.</p>')
		await button(wrapper, 'Post answer')!.trigger('click')
		await flushPromises()

		expect(
			resources.byUrl[`${API}.create_answer`].submit.mock.calls[0][0]
		).toEqual({ question: 'Q1', answer: '<p>Add water at site? No.</p>' })
	})

	it('hides the accept button from those who may not accept', async () => {
		const wrapper = await open(board(false))

		expect(button(wrapper, 'Accept answer')).toBeUndefined()
		expect(button(wrapper, 'Remove acceptance')).toBeUndefined()
	})

	it('lets a moderator toggle acceptance', async () => {
		const wrapper = await open(board(true))

		expect(button(wrapper, 'Remove acceptance')).toBeDefined()
		await button(wrapper, 'Accept answer')!.trigger('click')

		expect(
			resources.byUrl[`${API}.toggle_accepted`].submit.mock.calls[0][0]
		).toEqual({ answer: 'A2' })
	})

	it('hides the accept button in student view', async () => {
		const wrapper = await open(board(true), { studentView: true })

		expect(button(wrapper, 'Accept answer')).toBeUndefined()
	})

	it('offers no writing controls on a read-only site', async () => {
		;(window as any).read_only_mode = true
		const wrapper = await open(board(true))

		expect(button(wrapper, 'Ask a question')).toBeUndefined()
		expect(button(wrapper, 'Answer')).toBeUndefined()
		expect(button(wrapper, 'Accept answer')).toBeUndefined()
	})
})
