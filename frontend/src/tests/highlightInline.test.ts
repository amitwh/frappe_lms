import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { API, InlineToolConstructorOptions } from '@editorjs/editorjs'
import { Highlight } from '@/utils/inline/Highlight'
import { highlightIcon } from '@/utils/inline/icons'

vi.hoisted(() => {
	window.matchMedia ??= (() => ({
		matches: false,
		addEventListener: () => {},
		removeEventListener: () => {},
	})) as unknown as typeof window.matchMedia
	const w = window as unknown as { __: (text: string) => string }
	w.__ = (text: string): string => text
})

vi.mock('@/stores/settings', () => ({ useSettings: () => ({}) }))
vi.mock('@/stores/user', () => ({ usersStore: () => ({ userResource: {} }) }))

const { getEditorTools } = await import('@/utils')

function makeApi(root: HTMLElement): API {
	return {
		styles: {
			inlineToolButton: 'ce-inline-tool',
			inlineToolButtonActive: 'ce-inline-tool--active',
		},
		selection: {
			findParentTag(tagName: string, className?: string): HTMLElement | null {
				const selection = window.getSelection()
				let node: Node | null =
					selection && selection.rangeCount > 0
						? selection.getRangeAt(0).commonAncestorContainer
						: null
				while (node && node !== root.parentNode) {
					if (
						node instanceof HTMLElement &&
						node.tagName === tagName.toUpperCase() &&
						(!className || node.classList.contains(className))
					) {
						return node
					}
					node = node.parentNode
				}
				return null
			},
			expandToTag(node: HTMLElement): void {
				const selection = window.getSelection()
				const range = document.createRange()
				range.selectNodeContents(node)
				selection?.removeAllRanges()
				selection?.addRange(range)
			},
		},
	} as unknown as API
}

function options(root: HTMLElement): InlineToolConstructorOptions {
	return { api: makeApi(root) } as unknown as InlineToolConstructorOptions
}

function selectWithin(
	textHost: HTMLElement,
	start: number,
	end: number
): Range {
	const textNode = textHost.firstChild as Node
	const range = document.createRange()
	range.setStart(textNode, start)
	range.setEnd(textNode, end)
	const selection = window.getSelection() as Selection
	selection.removeAllRanges()
	selection.addRange(range)
	return range
}

describe('highlight inline tool', () => {
	let root: HTMLElement

	beforeEach(() => {
		document.body.innerHTML =
			'<div id="root"><div id="p">hello world</div></div>'
		root = document.getElementById('root') as HTMLElement
	})

	it('wraps the selection in <mark> and unwraps on toggle', () => {
		const host = document.getElementById('p') as HTMLElement
		const tool = new Highlight(options(root))
		tool.surround(selectWithin(host, 0, 5))
		expect(host.querySelector('mark')?.textContent).toBe('hello')

		expect(tool.checkState()).toBe(true)
		tool.surround(window.getSelection()!.getRangeAt(0))
		expect(host.querySelector('mark')).toBeNull()
	})

	it('toggles the active class when the selection is highlighted', () => {
		const host = document.getElementById('p') as HTMLElement
		const tool = new Highlight(options(root))
		const button = tool.render()
		tool.surround(selectWithin(host, 0, 5))
		tool.checkState()
		expect(button.classList.contains('ce-inline-tool--active')).toBe(true)
	})

	it('declares itself an inline tool with a titled button and icon', () => {
		expect(Highlight.isInline).toBe(true)
		expect(Highlight.title).toBe('Highlight')
		expect(Highlight.sanitize).toEqual({ mark: true })
		expect(highlightIcon).toContain('<svg')
		const button = new Highlight(options(root)).render()
		expect(button.querySelector('svg')).not.toBeNull()
	})
})

describe('highlight registration', () => {
	const tools = getEditorTools() as Record<string, any>

	it('registers the highlight tool and puts it in the inline toolbar', () => {
		expect(tools.highlight).toBe(Highlight)
		const order = tools.paragraph.inlineToolbar as string[]
		expect(order).toContain('highlight')
		expect(order.indexOf('highlight')).toBeGreaterThan(
			order.indexOf('strikeThrough')
		)
		expect(tools.markdown.inlineToolbar).toEqual(order)
	})
})
