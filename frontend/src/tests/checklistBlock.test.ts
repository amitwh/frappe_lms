import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import { registerDirectives } from '@/directives'
import { sanitizeEditorJs } from '@/utils'
import ChecklistBlock from '@/components/ChecklistBlock.vue'
import { Checklist } from '@/utils/checklistBlock'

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
	mount(ChecklistBlock, {
		props,
		global: {
			plugins: [{ install: registerDirectives }],
			mocks: { __: (text: string) => text },
		},
	})

const CHECKBOXES = (wrapper: ReturnType<typeof mountView>) =>
	wrapper.findAll('input[type="checkbox"]')

describe('ChecklistBlock', () => {
	it('renders each item with its checked state and inline markdown', () => {
		const wrapper = mountView({
			items: [
				{ text: 'Mix the **cement**', checked: false },
				{ text: 'Cure the cube', checked: true },
			],
		})
		expect(wrapper.classes()).toContain('checklist-block')
		expect(wrapper.findAll('li')).toHaveLength(2)
		expect(wrapper.find('strong').exists()).toBe(true)
		const boxes = CHECKBOXES(wrapper)
		expect(boxes[0].attributes('disabled')).toBeDefined()
		expect(boxes[0].attributes('aria-label')).toBe('Not completed')
		expect((boxes[0].element as HTMLInputElement).checked).toBe(false)
		expect(boxes[1].attributes('aria-label')).toBe('Completed')
		expect((boxes[1].element as HTMLInputElement).checked).toBe(true)
		expect(wrapper.findAll('li')[1].find('span').classes()).toContain(
			'line-through'
		)
	})

	it('renders pasted html as inert content — no script, no handlers', () => {
		const wrapper = mountView({
			items: [
				{
					text: 'Item <script>alert(1)</script><img src=x onerror=alert(1)>',
					checked: false,
				},
			],
		})
		expect(wrapper.find('script').exists()).toBe(false)
		expect(wrapper.find('[onerror]').exists()).toBe(false)
		expect(wrapper.html()).not.toContain('onerror')
	})

	it('renders nothing when there are no usable items', () => {
		const empty = mountView({})
		expect(empty.find('.checklist-block').exists()).toBe(false)
		const blank = mountView({
			items: [{ text: '   ', checked: false }, null],
		})
		expect(blank.find('.checklist-block').exists()).toBe(false)
	})
})

describe('sanitizeEditorJs and the checklist', () => {
	it('coerces items, drops malformed or empty rows and cleans html', () => {
		const clean = sanitizeEditorJs({
			blocks: [
				{
					type: 'checklist',
					data: {
						items: [
							{ text: '  Plain <b>bold</b>  ', checked: 1 },
							{ text: 42, checked: true },
							null,
							{ text: '<script>alert(1)</script>', checked: false },
							{ text: '   ', checked: false },
							{ text: 'Second', checked: 'yes' },
						],
					},
				},
			],
		})
		const data = clean?.blocks[0].data as {
			items: { text: string; checked: boolean }[]
		}
		expect(data.items).toEqual([
			{ text: 'Plain <b>bold</b>', checked: true },
			{ text: 'Second', checked: true },
		])
	})

	it('defaults a missing or non-array items list to an empty array', () => {
		const clean = sanitizeEditorJs({
			blocks: [
				{ type: 'checklist', data: {} },
				{ type: 'checklist', data: { items: 'nope' } },
			],
		})
		expect((clean?.blocks[0].data as { items: unknown[] }).items).toEqual([])
		expect((clean?.blocks[1].data as { items: unknown[] }).items).toEqual([])
	})

	it('leaves other block types on their own passes', () => {
		const clean = sanitizeEditorJs({
			blocks: [
				{ type: 'checklist', data: { items: [{ text: 'ok' }] } },
				{ type: 'code', data: { code: '<script>x</script>' } },
			],
		})
		expect((clean?.blocks[1].data as { code: string }).code).toBe(
			'<script>x</script>'
		)
	})
})

describe('the checklist editor tool', () => {
	beforeEach(() => {
		mountBlockMock.mockClear()
	})

	const makeTool = (data: Record<string, unknown> = {}) => {
		const blockApi = { dispatchChange: vi.fn() }
		const tool = new Checklist({ data, readOnly: false, block: blockApi })
		const root = tool.render()
		document.body.append(root)
		return { tool, root, blockApi }
	}

	const textInputs = (root: HTMLElement) =>
		Array.from(root.querySelectorAll<HTMLInputElement>('input[type="text"]'))

	const buttons = (root: HTMLElement) =>
		Array.from(root.querySelectorAll<HTMLButtonElement>('button'))

	const buttonByText = (root: HTMLElement, text: string) => {
		const button = buttons(root).find((b) => b.textContent === text)
		expect(button).toBeDefined()
		return button as HTMLButtonElement
	}

	it('declares the toolbox entry and read-only support', () => {
		expect(Checklist.toolbox.title).toBe('Checklist')
		expect(Checklist.toolbox.icon).toBeTruthy()
		expect(Checklist.isReadOnlySupported).toBe(true)
	})

	it('starts with one empty row when there are no items', () => {
		const { root } = makeTool()
		expect(textInputs(root)).toHaveLength(1)
		expect(textInputs(root)[0].value).toBe('')
		expect(
			root.querySelectorAll<HTMLInputElement>('input[type="checkbox"]')
		).toHaveLength(1)
	})

	it('adds and removes rows, updating the saved data', () => {
		const { tool, root, blockApi } = makeTool()
		const add = buttonByText(root, 'Add item')
		add.click()
		expect(textInputs(root)).toHaveLength(2)
		expect(blockApi.dispatchChange).toHaveBeenCalled()

		const inputs = textInputs(root)
		inputs[0].value = '  First item  '
		inputs[0].dispatchEvent(new Event('input'))
		inputs[1].value = 'Second item'
		inputs[1].dispatchEvent(new Event('input'))
		const checkbox = root.querySelector(
			'input[type="checkbox"]'
		) as HTMLInputElement
		checkbox.checked = true
		checkbox.dispatchEvent(new Event('change'))

		expect(tool.save()).toEqual({
			items: [
				{ text: 'First item', checked: true },
				{ text: 'Second item', checked: false },
			],
		})

		const remove = buttonByText(root, 'Remove')
		remove.click()
		expect(textInputs(root)).toHaveLength(1)
		expect(tool.save()).toEqual({
			items: [{ text: 'Second item', checked: false }],
		})
	})

	it('drops blank rows and checks at least one non-empty item', () => {
		const { tool } = makeTool({ items: [{ text: '  ', checked: false }] })
		expect(tool.validate({ items: [{ text: '  ' }] })).toBe(false)
		expect(tool.validate({ items: [] })).toBe(false)
		expect(tool.validate({})).toBe(false)
		expect(tool.validate({ items: [{ text: 'x' }] })).toBe(true)
		expect(tool.save()).toEqual({ items: [] })
	})

	it('renders the learner view through the block mount', () => {
		const items = [{ text: 'Check this', checked: true }]
		const tool = new Checklist({ data: { items }, readOnly: true })
		tool.render()
		expect(mountBlockMock).toHaveBeenCalled()
		const props = mountBlockMock.mock.calls[0][2] as Record<string, unknown>
		expect(props).toEqual({ items })
	})

	it('cleans up the mounted view on destroy', () => {
		const tool = new Checklist({ data: {}, readOnly: true })
		tool.render()
		const unmount = mountBlockMock.mock.results[0]?.value as {
			unmount: ReturnType<typeof vi.fn>
		}
		tool.destroy()
		expect(unmount.unmount).toHaveBeenCalled()
	})
})
