import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import { registerDirectives } from '@/directives'
import { sanitizeEditorJs } from '@/utils'
import QuoteBlock from '@/components/QuoteBlock.vue'
import { Quote } from '@/utils/quoteBlock'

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
	mount(QuoteBlock, {
		props,
		global: {
			plugins: [{ install: registerDirectives }],
			mocks: { __: (text: string) => text },
		},
	})

describe('QuoteBlock', () => {
	it('renders the quote with inline markdown and a caption', () => {
		const wrapper = mountView({
			text: 'Concrete **cures** slowly',
			caption: 'Site note',
		})
		expect(wrapper.element.tagName).toBe('BLOCKQUOTE')
		expect(wrapper.classes()).toContain('quote-block')
		expect(wrapper.classes()).toContain('not-prose')
		expect(wrapper.classes()).toContain('my-5')
		expect(wrapper.find('strong').exists()).toBe(true)
		expect(wrapper.text()).toContain('— Site note')
	})

	it('omits the caption when there is none', () => {
		const wrapper = mountView({ text: 'Just the quote' })
		expect(wrapper.find('footer').exists()).toBe(false)
		expect(wrapper.text()).toBe('Just the quote')
	})

	it('renders pasted html as inert content — no script, no handlers', () => {
		const wrapper = mountView({
			text: 'Quote <script>alert(1)</script><img src=x onerror=alert(1)> done',
			caption: 'Source',
		})
		expect(wrapper.find('script').exists()).toBe(false)
		expect(wrapper.find('[onerror]').exists()).toBe(false)
		expect(wrapper.html()).not.toContain('onerror')
	})

	it('renders nothing when there is no text', () => {
		const wrapper = mountView({ caption: 'Empty' })
		expect(wrapper.find('blockquote').exists()).toBe(false)
	})
})

describe('sanitizeEditorJs and the quote', () => {
	it('cleans html in the quote and caption while keeping mark', () => {
		const clean = sanitizeEditorJs({
			blocks: [
				{
					type: 'quote',
					data: {
						text: 'A <mark>key</mark> <script>alert(1)</script>point',
						caption: '<img src=x onerror=alert(1)>Site',
					},
				},
			],
		})
		const data = clean?.blocks[0].data as { text: string; caption: string }
		expect(data.text).toContain('<mark>key</mark>')
		expect(data.text).not.toContain('script')
		expect(data.text).not.toContain('alert')
		expect(data.caption).not.toContain('onerror')
	})
})

describe('the quote editor tool', () => {
	beforeEach(() => {
		mountBlockMock.mockClear()
	})

	const makeTool = (data: Record<string, unknown> = {}) => {
		const blockApi = { dispatchChange: vi.fn() }
		const tool = new Quote({ data, readOnly: false, block: blockApi })
		const root = tool.render()
		document.body.append(root)
		return { tool, root, blockApi }
	}

	it('declares the toolbox entry and read-only support', () => {
		expect(Quote.toolbox.title).toBe('Quote')
		expect(Quote.toolbox.icon).toBeTruthy()
		expect(Quote.isReadOnlySupported).toBe(true)
	})

	it('edits the quote text and caption and refreshes the preview', () => {
		const { tool, root, blockApi } = makeTool()
		const textarea = root.querySelector('textarea') as HTMLTextAreaElement
		const input = root.querySelector('input[type="text"]') as HTMLInputElement
		expect(textarea).not.toBeNull()
		expect(input).not.toBeNull()

		textarea.value = '  Concrete **matters**  '
		textarea.dispatchEvent(new Event('input'))
		input.value = '  Site note  '
		input.dispatchEvent(new Event('input'))

		expect(blockApi.dispatchChange).toHaveBeenCalled()
		expect(tool.save()).toEqual({
			text: 'Concrete **matters**',
			caption: 'Site note',
		})
		const props = mountBlockMock.mock.calls.at(-1)?.[2] as Record<
			string,
			unknown
		>
		expect(props.text).toBe('Concrete **matters**')
		expect(props.caption).toBe('Site note')
	})

	it('saves an empty caption out of the data', () => {
		const { tool } = makeTool({ text: ' Quote ', caption: '   ' })
		expect(tool.save()).toEqual({ text: 'Quote' })
	})

	it('refuses a quote with no text', () => {
		const { tool } = makeTool()
		expect(tool.validate({ text: '' })).toBe(false)
		expect(tool.validate({ text: '   ' })).toBe(false)
		expect(tool.validate({})).toBe(false)
		expect(tool.validate({ text: 'x' })).toBe(true)
	})

	it('renders the learner view through the block mount', () => {
		const tool = new Quote({
			data: { text: 'A quote', caption: 'Source' },
			readOnly: true,
		})
		tool.render()
		expect(mountBlockMock).toHaveBeenCalled()
		const props = mountBlockMock.mock.calls[0][2] as Record<string, unknown>
		expect(props).toEqual({ text: 'A quote', caption: 'Source' })
	})

	it('cleans up the mounted preview on destroy', () => {
		const { tool } = makeTool({ text: 'A quote' })
		const unmount = mountBlockMock.mock.results[0]?.value as {
			unmount: ReturnType<typeof vi.fn>
		}
		tool.destroy()
		expect(unmount.unmount).toHaveBeenCalled()
	})
})
