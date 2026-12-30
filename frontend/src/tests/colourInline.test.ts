import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { API, InlineToolConstructorOptions } from '@editorjs/editorjs'
import { Colour } from '@/utils/inline/Colour'
import { colourClassOf } from '@/utils/inline/palette'
import { sanitizeAt } from '@/directives/safeHtmlLevels'
import { sanitizeEditorJs, getEditorTools } from '@/utils'

vi.hoisted(() => {
	window.matchMedia ??= (() => ({
		matches: false,
		addEventListener: () => {},
		removeEventListener: () => {},
	})) as unknown as typeof window.matchMedia
	;(window as unknown as { __: (text: string) => string }).__ = (text) => text
})

vi.mock('@/stores/settings', () => ({ useSettings: () => ({}) }))
vi.mock('@/stores/user', () => ({ usersStore: () => ({ userResource: {} }) }))

const api = {
	styles: { inlineToolButton: 'b', inlineToolButtonActive: 'a' },
} as unknown as API

let block: HTMLElement
let panel: HTMLElement

beforeEach(() => {
	block = document.createElement('div')
	block.setAttribute('contenteditable', 'true')
	block.innerHTML = 'Cure the slab for seven days'
	document.body.append(block)
	const tool = new Colour({ api } as InlineToolConstructorOptions)
	panel = tool.renderActions()
	document.body.append(panel)
})

const select = (word: string) => {
	const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT)
	let node: Node | null
	while ((node = walker.nextNode())) {
		const at = node.textContent!.indexOf(word)
		if (at < 0) continue
		const range = document.createRange()
		range.setStart(node, at)
		range.setEnd(node, at + word.length)
		window.getSelection()!.removeAllRanges()
		window.getSelection()!.addRange(range)
		return
	}
	throw new Error(`not found: ${word}`)
}

const press = (kind: string, colour: string) =>
	panel
		.querySelector<HTMLButtonElement>(
			`[data-kind="${kind}"][data-colour="${colour}"]`,
		)!
		.click()

describe('the lesson colour tool', () => {
	it('colours the selected words', () => {
		select('slab')
		press('text', 'red')
		expect(block.innerHTML).toBe(
			'Cure the <span class="lms-text-red">slab</span> for seven days',
		)
	})

	it('replaces a colour instead of nesting a second one', () => {
		select('slab')
		press('text', 'red')
		press('text', 'blue')
		expect(block.innerHTML).toBe(
			'Cure the <span class="lms-text-blue">slab</span> for seven days',
		)
	})

	it('takes the colour off again', () => {
		select('slab')
		press('text', 'green')
		press('text', 'none')
		expect(block.innerHTML).toBe('Cure the slab for seven days')
	})

	it('recolours only the selected part of a coloured run', () => {
		select('seven days')
		press('text', 'red')
		select('days')
		press('text', 'blue')
		expect(block.innerHTML).toContain(
			'<span class="lms-text-red">seven </span><span class="lms-text-blue">days</span>',
		)
	})

	it('highlights in a chosen colour, over a text colour', () => {
		select('slab')
		press('text', 'red')
		press('mark', 'green')
		expect(block.querySelector('mark.lms-mark-green')?.textContent).toBe('slab')
		expect(block.querySelector('.lms-text-red')?.textContent).toBe('slab')
	})

	it('survives the save and learner-view sanitizers', () => {
		const html =
			'<span class="lms-text-violet">a</span><mark class="lms-mark-blue">b</mark>'
		const saved = sanitizeEditorJs({
			blocks: [{ type: 'markdown', data: { text: html } }],
		})
		expect(saved.blocks[0].data.text).toBe(html)
		expect(sanitizeAt('rich', html)).toBe(html)
	})

	it('keeps only spans that carry a palette colour', () => {
		const span = document.createElement('span')
		span.className = 'MsoNormal'
		expect(colourClassOf(span)).toBe('')
		expect(Colour.sanitize.span(span)).toBe(false)
		span.className = 'lms-text-amber'
		expect(Colour.sanitize.span(span)).toEqual({ class: true })
	})

	it('is offered on lesson text', () => {
		const tools = getEditorTools() as Record<string, any>
		expect(tools.colour).toBe(Colour)
		expect(tools.markdown.inlineToolbar).toContain('colour')
	})
})
