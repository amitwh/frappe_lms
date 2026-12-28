import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import { registerDirectives } from '@/directives'
import { sanitizeEditorJs } from '@/utils'
import ToggleBlock from '@/components/ToggleBlock.vue'
import { Toggle } from '@/utils/toggleBlock'

vi.hoisted(() => {
	window.matchMedia ??= (() => ({
		matches: false,
		addEventListener: () => {},
		removeEventListener: () => {},
	})) as unknown as typeof window.matchMedia
})

vi.stubGlobal('__', (text: string) => text)
enableAutoUnmount(afterEach)

const { mountBlockMock } = vi.hoisted(() => ({
	mountBlockMock: vi.fn(() => ({ unmount: vi.fn() })),
}))

vi.mock('@/utils/blockMount', () => ({ mountBlock: mountBlockMock }))

const mountView = (props: Record<string, unknown>) =>
	mount(ToggleBlock, {
		props,
		global: {
			plugins: [{ install: registerDirectives }],
			mocks: { __: (text: string) => text },
		},
	})

describe('ToggleBlock', () => {
	it('renders a native details accordion with summary and markdown content', () => {
		const wrapper = mountView({
			summary: 'Why **cure** concrete?',
			content: 'It gains strength.\n\n- Water\n- Cement',
		})
		const details = wrapper.find('details')
		expect(details.exists()).toBe(true)
		expect(details.classes()).toContain('lms-toggle')
		expect(details.classes()).toContain('not-prose')
		expect(details.classes()).toContain('my-5')
		expect(details.find('summary strong').exists()).toBe(true)
		const body = details.find('.lms-toggle-body')
		expect(body.exists()).toBe(true)
		expect(body.classes()).toContain('prose-base')
		expect(body.find('p').exists()).toBe(true)
		expect(body.find('li').exists()).toBe(true)
		expect(details.find('.lms-toggle-chevron').exists()).toBe(true)
	})

	it('omits the body when there is no content', () => {
		const wrapper = mountView({ summary: 'Question' })
		expect(wrapper.find('details').exists()).toBe(true)
		expect(wrapper.find('.lms-toggle-body').exists()).toBe(false)
	})

	it('renders pasted html as inert content — no script, no handlers', () => {
		const wrapper = mountView({
			summary: 'Q <script>alert(1)</script>',
			content: '<img src=x onerror=alert(1)> and <script>alert(2)</script>',
		})
		expect(wrapper.find('script').exists()).toBe(false)
		expect(wrapper.find('[onerror]').exists()).toBe(false)
		expect(wrapper.html()).not.toContain('onerror')
	})

	it('renders nothing when there is no summary', () => {
		const wrapper = mountView({ content: 'Orphan content' })
		expect(wrapper.find('details').exists()).toBe(false)
	})
})

describe('sanitizeEditorJs and the toggle', () => {
	it('cleans html in the summary and content while keeping mark', () => {
		const clean = sanitizeEditorJs({
			blocks: [
				{
					type: 'toggle',
					data: {
						summary: 'A <mark>key</mark> <script>alert(1)</script>point',
						content: 'Body <mark>highlight</mark><img src=x onerror=alert(1)>',
					},
				},
			],
		})
		const data = clean?.blocks[0].data as {
			summary: string
			content: string
		}
		expect(data.summary).toContain('<mark>key</mark>')
		expect(data.summary).not.toContain('script')
		expect(data.content).toContain('<mark>highlight</mark>')
		expect(data.content).not.toContain('onerror')
	})
})

describe('the toggle editor tool', () => {
	beforeEach(() => {
		mountBlockMock.mockClear()
	})

	const makeTool = (data: Record<string, unknown> = {}) => {
		const blockApi = { dispatchChange: vi.fn() }
		const tool = new Toggle({ data, readOnly: false, block: blockApi })
		const root = tool.render()
		document.body.append(root)
		return { tool, root, blockApi }
	}

	it('declares the toolbox entry and read-only support', () => {
		expect(Toggle.toolbox.title).toBe('Toggle')
		expect(Toggle.toolbox.icon).toBeTruthy()
		expect(Toggle.isReadOnlySupported).toBe(true)
	})

	it('edits the summary and content and refreshes the preview', () => {
		const { tool, root, blockApi } = makeTool()
		const input = root.querySelector('input[type="text"]') as HTMLInputElement
		const textarea = root.querySelector('textarea') as HTMLTextAreaElement
		expect(input).not.toBeNull()
		expect(textarea).not.toBeNull()

		input.value = '  What is curing?  '
		input.dispatchEvent(new Event('input'))
		textarea.value = '  Keeping it **wet**  '
		textarea.dispatchEvent(new Event('input'))

		expect(blockApi.dispatchChange).toHaveBeenCalled()
		expect(tool.save()).toEqual({
			summary: 'What is curing?',
			content: 'Keeping it **wet**',
		})
		const props = mountBlockMock.mock.calls.at(-1)?.[2] as Record<
			string,
			unknown
		>
		expect(props.summary).toBe('What is curing?')
		expect(props.content).toBe('Keeping it **wet**')
	})

	it('saves an empty content out of the data', () => {
		const { tool } = makeTool({ summary: ' Question ', content: '   ' })
		expect(tool.save()).toEqual({ summary: 'Question' })
	})

	it('refuses a toggle with no summary', () => {
		const { tool } = makeTool()
		expect(tool.validate({ summary: '' })).toBe(false)
		expect(tool.validate({ summary: '   ' })).toBe(false)
		expect(tool.validate({ content: 'Body' })).toBe(false)
		expect(tool.validate({ summary: 'Question' })).toBe(true)
	})

	it('renders the learner view through the block mount', () => {
		const tool = new Toggle({
			data: { summary: 'Question', content: 'Answer' },
			readOnly: true,
		})
		tool.render()
		expect(mountBlockMock).toHaveBeenCalled()
		const props = mountBlockMock.mock.calls[0][2] as Record<string, unknown>
		expect(props).toEqual({ summary: 'Question', content: 'Answer' })
	})

	it('cleans up the mounted preview on destroy', () => {
		const { tool } = makeTool({ summary: 'Question' })
		const unmount = mountBlockMock.mock.results[0]?.value as {
			unmount: ReturnType<typeof vi.fn>
		}
		tool.destroy()
		expect(unmount.unmount).toHaveBeenCalled()
	})
})
