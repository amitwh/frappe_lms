import { beforeEach, describe, it, expect, vi } from 'vitest'
import type { API, InlineToolConstructorOptions } from '@editorjs/editorjs'
import { Superscript } from '@/utils/inline/Superscript'
import { Subscript } from '@/utils/inline/Subscript'
import { sanitizeEditorJs, getEditorTools } from '@/utils'

// The '@/utils' import chain reaches plyr, which reads matchMedia while the
// module loads — the same stub svgBlock.test.ts opens with. And `__` must be
// on the window before the tools' static getters run.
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

// Minimal EditorJS API surface the inline tools use, operating on the real
// jsdom selection/DOM. Same cast the sibling inlineTools test uses.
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
	end: number,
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

describe('superscript and subscript inline tools', () => {
	let root: HTMLElement

	beforeEach(() => {
		document.body.innerHTML = '<div id="root"></div>'
		root = document.getElementById('root') as HTMLElement
	})

	it('declares itself an inline tool and titles its toolbar button', () => {
		expect(Superscript.isInline).toBe(true)
		expect(Subscript.isInline).toBe(true)
		expect(Superscript.title).toBe('Superscript')
		expect(Subscript.title).toBe('Subscript')
	})

	it('renders a toolbar button carrying the icon', () => {
		const superscript = new Superscript(options(root))
		const subscript = new Subscript(options(root))
		expect(superscript.render().querySelector('svg')).not.toBeNull()
		expect(subscript.render().querySelector('svg')).not.toBeNull()
	})

	it('wraps the selection in <sup> and unwraps on toggle', () => {
		const host = document.createElement('div')
		root.append(host)
		host.textContent = 'hello world'
		const tool = new Superscript(options(root))
		tool.surround(selectWithin(host, 0, 5))
		expect(host.querySelector('sup')?.textContent).toBe('hello')

		expect(tool.checkState()).toBe(true)
		tool.surround(window.getSelection()!.getRangeAt(0))
		expect(host.querySelector('sup')).toBeNull()
	})

	it('wraps the selection in <sub> and unwraps on toggle', () => {
		const host = document.createElement('div')
		root.append(host)
		host.textContent = 'hello world'
		const tool = new Subscript(options(root))
		tool.surround(selectWithin(host, 6, 11))
		expect(host.querySelector('sub')?.textContent).toBe('world')

		expect(tool.checkState()).toBe(true)
		tool.surround(window.getSelection()!.getRangeAt(0))
		expect(host.querySelector('sub')).toBeNull()
	})

	// EditorJS reads a tool's static sanitize into the config it sanitizes a
	// block's saved fields with; without the tag there the editor strips what
	// the button just wrote.
	it('exposes a sanitize config that whitelists its tag', () => {
		expect(Superscript.sanitize).toEqual({ sup: true })
		expect(Subscript.sanitize).toEqual({ sub: true })
	})
})

describe('sup and sub survive sanitizeEditorJs', () => {
	// A header holds `Velocity<sup>2</sup>`; after the default string pass it
	// must come back byte for byte, or the exponent a teacher wrote is lost.
	it('keeps a header-block superscript unchanged', () => {
		const data = {
			blocks: [
				{ type: 'header', data: { text: 'Velocity<sup>2</sup>', level: 2 } },
			],
		}
		const clean = sanitizeEditorJs(data)
		expect(clean?.blocks[0].data.text).toBe('Velocity<sup>2</sup>')
	})

	it('keeps a table-cell subscript unchanged', () => {
		const data = {
			blocks: [{ type: 'table', data: { content: [['H<sub>2</sub>O']] } }],
		}
		const clean = sanitizeEditorJs(data)
		expect(clean?.blocks[0].data.content[0][0]).toBe('H<sub>2</sub>O')
	})

	it('strips a handler from <sup> and keeps the tag', () => {
		const data = {
			blocks: [
				{
					type: 'paragraph',
					data: { text: '<sup onclick="alert(1)">x</sup>' },
				},
			],
		}
		const clean = sanitizeEditorJs(data)
		const text = clean?.blocks[0].data.text as string
		expect(text).toContain('<sup>')
		expect(text).not.toContain('onclick')
	})

	it('strips a handler from <sub> and keeps the tag', () => {
		const data = {
			blocks: [
				{
					type: 'paragraph',
					data: { text: '<sub onclick="alert(1)">x</sub>' },
				},
			],
		}
		const clean = sanitizeEditorJs(data)
		const text = clean?.blocks[0].data.text as string
		expect(text).toContain('<sub>')
		expect(text).not.toContain('onclick')
	})
})

describe('superscript and subscript sit in the shared toolbar order', () => {
	const tools = getEditorTools() as Record<string, { inlineToolbar?: string[] }>

	it('follows strikethrough in the paragraph toolbar', () => {
		const order = tools.paragraph?.inlineToolbar ?? []
		expect(order.indexOf('superscript')).toBe(
			order.indexOf('strikeThrough') + 1,
		)
		expect(order.indexOf('subscript')).toBe(order.indexOf('superscript') + 1)
	})

	it('is part of every block toolbelt that shares the order', () => {
		for (const block of ['header', 'paragraph', 'markdown', 'list', 'table']) {
			const order = tools[block]?.inlineToolbar ?? []
			expect(order).toContain('superscript')
			expect(order).toContain('subscript')
		}
	})
})
