import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import PaperImportDialog from '@/components/PaperImportDialog.vue'

const { callMock, toastMock, routerPushMock, closeMock } = vi.hoisted(() => ({
	callMock: vi.fn(),
	toastMock: { error: vi.fn(), success: vi.fn(), warning: vi.fn() },
	routerPushMock: vi.fn(),
	closeMock: vi.fn(),
}))

// Fully stubbed, documentImportDialog.test.ts style: the stubs mirror the real
// components' contract (v-model:open Dialog with footer actions, v-model
// textarea, a Checkbox whose checked state reads off the DOM) without pulling
// frappe-ui's whole barrel into every mount.
vi.mock('frappe-ui', () => ({
	Dialog: {
		name: 'DialogStub',
		props: ['open', 'title', 'message', 'actions'],
		setup() {
			return { closeMock }
		},
		template: `
			<div v-if="open" data-testid="dialog">
				<div data-testid="dialog-title">{{ title }}</div>
				<slot />
				<button
					v-for="a in actions"
					:key="a.label"
					:data-testid="'action-' + a.label"
					:disabled="Boolean(a.disabled)"
					@click="a.onClick({ close: closeMock })"
				>{{ a.label }}</button>
			</div>
		`,
	},
	Button: {
		name: 'ButtonStub',
		props: ['label', 'disabled', 'variant', 'loading'],
		emits: ['click'],
		template: `<button :disabled="disabled" @click="$emit('click')"><slot name="prefix" /><slot>{{ label }}</slot></button>`,
	},
	Textarea: {
		name: 'TextareaStub',
		props: ['modelValue', 'label', 'placeholder', 'rows'],
		emits: ['update:modelValue'],
		template: `<textarea data-testid="paper-source" :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" />`,
	},
	Checkbox: {
		name: 'CheckboxStub',
		props: ['modelValue', 'size', 'ariaLabel'],
		template: `<input type="checkbox" data-testid="option-check" :checked="Boolean(modelValue)" />`,
	},
	Badge: {
		name: 'BadgeStub',
		template: '<span><slot name="prefix" /><slot /></span>',
	},
	call: callMock,
	toast: toastMock,
}))

vi.mock('vue-router', () => ({
	useRouter: () => ({ push: routerPushMock }),
}))

enableAutoUnmount(afterEach)

// What the server's parse_question_paper_preview returns, in its own shape:
// types as the backend stores them and correct options as 1-based indices.
const PARSED_PAPER = {
	title: 'Plant Science Basics',
	passing_percentage: 60,
	questions: [
		{
			question: 'Which part of the plant conducts photosynthesis?',
			type: 'Choices',
			multiple: false,
			marks: 2,
			options: ['Root', 'Leaf'],
			correct: [2],
			answers: [],
			explanation: null,
		},
		{
			question: 'Name the pigment that absorbs light.',
			type: 'User Input',
			multiple: false,
			marks: 1,
			options: [],
			correct: [],
			answers: ['chlorophyll'],
			explanation: null,
		},
	],
}

const PAPER_TEXT = [
	'# Quiz: Plant Science Basics',
	'passing: 60',
	'',
	'## Q1. Which part of the plant conducts photosynthesis? (marks: 2)',
	'- [ ] Root',
	'- [x] Leaf',
	'',
	'## Q2. Name the pigment that absorbs light. (type: input)',
	'ans: chlorophyll',
].join('\n')

// Mirrors the real `__` contract (see tests/setup.ts): a message carrying {0}
// comes back as a { format } object, because templates call .format on it.
const translate = (message: string) =>
	/{\d+}/.test(message)
		? {
				format: (...args: unknown[]) =>
					message.replace(/{(\d+)}/g, (match, index) =>
						args[Number(index)] === undefined
							? match
							: String(args[Number(index)])
					),
		  }
		: message

const mountDialog = async (props: Record<string, unknown> = {}) => {
	const wrapper = mount(PaperImportDialog, {
		props: { quiz: 'quiz-1', course: 'course-1', ...props },
		// `__` is a bare global in scripts but resolves off the instance in
		// templates, so a mock is needed here on top of the stubGlobal.
		global: { mocks: { __: translate } },
	})
	// The dialog opens itself one tick after mount.
	await flushPromises()
	return wrapper
}

const previewPaper = async (wrapper: ReturnType<typeof mount>) => {
	await wrapper.find('[data-testid="paper-source"]').setValue(PAPER_TEXT)
	await wrapper.find('[data-testid="action-Preview"]').trigger('click')
	await flushPromises()
}

describe('PaperImportDialog', () => {
	beforeEach(() => {
		callMock.mockReset()
		callMock.mockResolvedValue(PARSED_PAPER)
		toastMock.error.mockClear()
		toastMock.success.mockClear()
		routerPushMock.mockReset()
		closeMock.mockClear()
	})

	it('renders question cards with type chips, marks and the correct options checked', async () => {
		const wrapper = await mountDialog()
		await previewPaper(wrapper)

		expect(callMock).toHaveBeenCalledTimes(1)
		expect(callMock).toHaveBeenCalledWith(
			'lms.lms.api_authoring.parse_question_paper_preview',
			{ paper: PAPER_TEXT }
		)

		const cards = wrapper.findAll('[data-testid="paper-question"]')
		expect(cards).toHaveLength(2)

		// The choices card wears the same type chip the question bank uses, the
		// marks badge, and exactly the one correct option checked.
		expect(cards[0].text()).toContain('Single choice')
		expect(cards[0].text()).toContain('2 marks')
		const checks = cards[0].findAll('input[type="checkbox"]')
		expect(checks).toHaveLength(2)
		expect((checks[0].element as HTMLInputElement).checked).toBe(false)
		expect((checks[1].element as HTMLInputElement).checked).toBe(true)

		// The input card shows its accepted answer as the checked row.
		expect(cards[1].text()).toContain('User input')
		expect(cards[1].text()).toContain('1 mark')
		expect(
			(cards[1].find('input[type="checkbox"]').element as HTMLInputElement)
				.checked
		).toBe(true)
	})

	it('shows a malformed paper error verbatim in the dialog', async () => {
		const message = 'Q1: no option is marked correct with "- [x]"'
		callMock.mockRejectedValueOnce({ messages: [message] })
		const wrapper = await mountDialog()
		await wrapper
			.find('[data-testid="paper-source"]')
			.setValue('## Q1. Broken question?')
		await wrapper.find('[data-testid="action-Preview"]').trigger('click')
		await flushPromises()

		expect(wrapper.find('[data-testid="paper-error"]').text()).toBe(message)
		expect(toastMock.error).toHaveBeenCalledWith(message)
		// A failed parse leaves nothing to apply.
		expect(
			wrapper.find('[data-testid="action-Create new quiz"]').exists()
		).toBe(false)
		expect(wrapper.emitted('imported')).toBeFalsy()
	})

	it('adds the questions to the quiz and emits imported with the count', async () => {
		callMock
			.mockResolvedValueOnce(PARSED_PAPER)
			.mockResolvedValueOnce({ quiz: 'quiz-1', added: 2 })
		const wrapper = await mountDialog()
		await previewPaper(wrapper)
		await wrapper
			.find('[data-testid="action-Add 2 questions to this quiz"]')
			.trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenLastCalledWith(
			'lms.lms.api_authoring.import_paper_into_quiz',
			{ quiz: 'quiz-1', paper: PAPER_TEXT }
		)
		expect(wrapper.emitted('imported')).toEqual([
			[{ quiz: 'quiz-1', added: 2 }],
		])
		expect(wrapper.emitted('close')).toBeTruthy()
	})

	it('creates a quiz from the paper and routes to its form', async () => {
		callMock
			.mockResolvedValueOnce(PARSED_PAPER)
			.mockResolvedValueOnce('new-quiz-1')
		const wrapper = await mountDialog()
		await previewPaper(wrapper)
		await wrapper
			.find('[data-testid="action-Create new quiz"]')
			.trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenLastCalledWith(
			'lms.lms.api_authoring.create_quiz_from_paper',
			{ paper: PAPER_TEXT, course: 'course-1' }
		)
		expect(routerPushMock).toHaveBeenCalledWith({
			name: 'QuizForm',
			params: { quizID: 'new-quiz-1' },
		})
		expect(wrapper.emitted('close')).toBeTruthy()
	})

	it('disables Create new quiz with a hint when the paper has no title', async () => {
		callMock.mockResolvedValueOnce({ ...PARSED_PAPER, title: null })
		const wrapper = await mountDialog()
		await previewPaper(wrapper)

		expect(
			wrapper
				.find('[data-testid="action-Create new quiz"]')
				.attributes('disabled')
		).toBeDefined()
		expect(wrapper.find('[data-testid="create-hint"]').text()).toContain(
			'# Quiz:'
		)
	})

	it('refuses an oversized paper client-side, with no endpoint call', async () => {
		const wrapper = await mountDialog()
		await wrapper
			.find('[data-testid="paper-source"]')
			.setValue('x'.repeat(100_001))

		expect(wrapper.find('[data-testid="paper-too-long"]').exists()).toBe(true)
		expect(wrapper.find('[data-testid="paper-too-long"]').text()).toContain(
			'100000'
		)

		await wrapper.find('[data-testid="action-Preview"]').trigger('click')
		await flushPromises()
		expect(callMock).not.toHaveBeenCalled()
	})

	it('shows no apply buttons before a preview', async () => {
		const wrapper = await mountDialog()

		expect(wrapper.find('[data-testid="action-Preview"]').exists()).toBe(true)
		const labels = wrapper.findAll('button').map((button) => button.text())
		expect(
			labels.some((label) => label.includes('Add') || label.includes('Create'))
		).toBe(false)
	})
})
