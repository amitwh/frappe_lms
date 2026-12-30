import { beforeEach, describe, expect, it, vi } from 'vitest'
import { makeRichField, richValue } from '@/utils/richField'

vi.hoisted(() => {
	;(window as unknown as { __: (text: string) => string }).__ = (text) => text
})

let onInput: ReturnType<typeof vi.fn>

const mountField = (value: string, multiline = false) => {
	const root = makeRichField({ label: 'Text', value, multiline, onInput })
	document.body.append(root)
	return {
		root,
		field: root.querySelector<HTMLElement>('[role="textbox"]')!,
	}
}

beforeEach(() => {
	onInput = vi.fn()
})

describe('the block forms rich field', () => {
	it('shows older markdown as formatting, without rewriting it unprompted', () => {
		const { field } = mountField('Keep it **wet**')
		expect(field.innerHTML).toBe('Keep it <strong>wet</strong>')
		expect(onInput).not.toHaveBeenCalled()
	})

	it('colours the selection and reports the new value', () => {
		const { root, field } = mountField('Keep it wet')
		const range = document.createRange()
		range.setStart(field.firstChild!, 8)
		range.setEnd(field.firstChild!, 11)
		window.getSelection()!.removeAllRanges()
		window.getSelection()!.addRange(range)
		root
			.querySelector<HTMLButtonElement>(
				'[data-kind="text"][data-colour="blue"]',
			)!
			.click()
		expect(onInput).toHaveBeenLastCalledWith(
			'Keep it <span class="lms-text-blue">wet</span>',
		)
	})

	it('drops markup that is not formatting', () => {
		const { field } = mountField('')
		field.innerHTML = 'a<img src=x onerror=alert(1)><h1>b</h1>'
		expect(richValue(field)).toBe('ab')
	})

	it('treats an emptied field as empty', () => {
		const { field } = mountField('')
		field.innerHTML = '<br>&nbsp;'
		expect(richValue(field)).toBe('')
	})

	it('keeps paragraphs only in a multiline field', () => {
		const { field } = mountField('one\n\ntwo', true)
		expect(richValue(field, true)).toContain('<p>one</p>')
		expect(richValue(field)).not.toContain('<p>')
	})

	it('keeps typing and pasting away from the lesson editor', () => {
		const { root, field } = mountField('x')
		const escaped = vi.fn()
		root.addEventListener('keydown', escaped)
		root.addEventListener('paste', escaped)
		field.dispatchEvent(
			new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }),
		)
		field.dispatchEvent(new Event('paste', { bubbles: true, cancelable: true }))
		expect(escaped).not.toHaveBeenCalled()
	})
})
