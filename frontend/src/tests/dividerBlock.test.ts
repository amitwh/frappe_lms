import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import { registerDirectives } from '@/directives'
import { sanitizeEditorJs } from '@/utils'
import DividerBlock from '@/components/DividerBlock.vue'
import { Divider, normalizeDividerStyle } from '@/utils/dividerBlock'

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
	mount(DividerBlock, {
		props,
		global: {
			plugins: [{ install: registerDirectives }],
			mocks: { __: (text: string) => text },
		},
	})

describe('DividerBlock', () => {
	it('renders a solid horizontal rule by default', () => {
		const wrapper = mountView({})
		expect(wrapper.element.tagName).toBe('HR')
		expect(wrapper.classes()).toContain('divider-block')
		expect(wrapper.classes()).toContain('not-prose')
		expect(wrapper.classes()).toContain('my-5')
		expect(wrapper.classes()).toContain('border-outline-gray-2')
		expect(wrapper.classes()).not.toContain('border-dashed')
		expect(wrapper.classes()).not.toContain('border-dotted')
	})

	it.each([
		['solid', 'border-dashed', false],
		['dashed', 'border-dashed', true],
		['dotted', 'border-dotted', true],
	])('renders the %s style', (style, variantClass, expected) => {
		const wrapper = mountView({ style })
		expect(wrapper.classes().includes(variantClass)).toBe(expected)
	})

	it('renders an unknown style as solid', () => {
		const wrapper = mountView({ style: 'wavy' })
		expect(wrapper.classes()).not.toContain('border-dashed')
		expect(wrapper.classes()).not.toContain('border-dotted')
	})

	it('normalizes unknown styles to solid', () => {
		expect(normalizeDividerStyle('dashed')).toBe('dashed')
		expect(normalizeDividerStyle('wavy')).toBe('solid')
		expect(normalizeDividerStyle(undefined)).toBe('solid')
	})
})

describe('sanitizeEditorJs and the divider', () => {
	it('normalizes an unknown style and keeps a valid one', () => {
		const clean = sanitizeEditorJs({
			blocks: [
				{ type: 'divider', data: { style: 'wavy' } },
				{ type: 'divider', data: { style: 'dotted' } },
				{ type: 'divider', data: {} },
			],
		})
		expect((clean?.blocks[0].data as { style: string }).style).toBe('solid')
		expect((clean?.blocks[1].data as { style: string }).style).toBe('dotted')
		expect((clean?.blocks[2].data as { style: string }).style).toBe('solid')
	})
})

describe('the divider editor tool', () => {
	beforeEach(() => {
		mountBlockMock.mockClear()
	})

	const makeTool = (data: Record<string, unknown> = {}) => {
		const blockApi = { dispatchChange: vi.fn() }
		const tool = new Divider({ data, readOnly: false, block: blockApi })
		const root = tool.render()
		document.body.append(root)
		return { tool, root, blockApi }
	}

	it('declares the toolbox entry and read-only support', () => {
		expect(Divider.toolbox.title).toBe('Divider')
		expect(Divider.toolbox.icon).toBeTruthy()
		expect(Divider.isReadOnlySupported).toBe(true)
	})

	it('edits the style from three options and refreshes the preview', () => {
		const { tool, root, blockApi } = makeTool()
		const select = root.querySelector('select') as HTMLSelectElement
		expect(select.querySelectorAll('option')).toHaveLength(3)
		select.value = 'dashed'
		select.dispatchEvent(new Event('change'))

		expect(blockApi.dispatchChange).toHaveBeenCalled()
		expect(tool.save()).toEqual({ style: 'dashed' })
		const props = mountBlockMock.mock.calls.at(-1)?.[2] as Record<
			string,
			unknown
		>
		expect(props.style).toBe('dashed')
	})

	it('saves a missing or unknown style as solid', () => {
		expect(makeTool().tool.save()).toEqual({ style: 'solid' })
		expect(makeTool({ style: 'wavy' }).tool.save()).toEqual({ style: 'solid' })
	})

	it('accepts any saved data', () => {
		const { tool } = makeTool()
		expect(tool.validate({})).toBe(true)
		expect(tool.validate({ style: 'solid' })).toBe(true)
	})

	it('renders the learner view through the block mount', () => {
		const tool = new Divider({
			data: { style: 'dotted' },
			readOnly: true,
		})
		tool.render()
		expect(mountBlockMock).toHaveBeenCalled()
		const props = mountBlockMock.mock.calls[0][2] as Record<string, unknown>
		expect(props).toEqual({ style: 'dotted' })
	})

	it('cleans up the mounted preview on destroy', () => {
		const { tool } = makeTool({ style: 'dashed' })
		const unmount = mountBlockMock.mock.results[0]?.value as {
			unmount: ReturnType<typeof vi.fn>
		}
		tool.destroy()
		expect(unmount.unmount).toHaveBeenCalled()
	})
})
