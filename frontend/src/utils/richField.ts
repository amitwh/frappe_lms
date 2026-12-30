/**
 * The formatted text field the block edit forms share: bold, italic, link,
 * text colour and highlight over a contenteditable. It stores inline HTML,
 * which the blocks' own views already render (markdown-it with html on, then
 * v-safe-html), so older plain or markdown values keep working unchanged.
 */
import DOMPurify from 'dompurify'
import type { API, InlineToolConstructorOptions } from '@editorjs/editorjs'
// @ts-expect-error markdown-it ships no type declarations
import MarkdownIt from 'markdown-it'
import { sanitizeAt } from '@/directives/safeHtmlLevels'
import { Colour } from '@/utils/inline/Colour'
import {
	boldIcon,
	italicIcon,
	linkIcon,
	paletteIcon,
} from '@/utils/inline/icons'
import { safeUrl } from '@/utils/safeUrl'

const INLINE_TAGS = ['b', 'strong', 'i', 'em', 'u', 's', 'a', 'span', 'mark']
const EXTRA_INLINE_TAGS = ['code', 'br', 'sub', 'sup']
const BLOCK_TAGS = ['p', 'div', 'ul', 'ol', 'li', 'h3', 'h4', 'blockquote']

const markdown = new MarkdownIt({ html: true, linkify: true })

const clean = (html: string, multiline: boolean): string =>
	DOMPurify.sanitize(html, {
		ALLOWED_TAGS: [
			...INLINE_TAGS,
			...EXTRA_INLINE_TAGS,
			...(multiline ? BLOCK_TAGS : []),
		],
		ALLOWED_ATTR: ['href', 'class', 'target', 'rel'],
	})

/** What a field's markup is stored as: '' when there is no visible text. */
export function richValue(field: HTMLElement, multiline = false): string {
	if (!field.textContent?.trim()) return ''
	return clean(field.innerHTML, multiline)
		.replace(/&nbsp;/g, ' ')
		.replace(/(<br\s*\/?>\s*)+$/i, '')
		.trim()
}

export interface RichFieldOptions {
	label: string
	value?: string
	multiline?: boolean
	/** Hide the visible caption; the label still names the field. */
	hideLabel?: boolean
	onInput: (value: string) => void
}

const toolButton = (icon: string, label: string, run: () => void) => {
	const button = document.createElement('button')
	button.type = 'button'
	button.className = 'lms-rich-field__button'
	button.setAttribute('aria-label', label)
	button.title = label
	button.innerHTML = sanitizeAt('rich', icon)
	// Pressing a button would otherwise drop the text selection first.
	button.addEventListener('mousedown', (event) => event.preventDefault())
	button.addEventListener('click', (event) => {
		event.preventDefault()
		run()
	})
	return button
}

export function makeRichField({
	label,
	value = '',
	multiline = false,
	hideLabel = false,
	onInput,
}: RichFieldOptions): HTMLElement {
	const root = document.createElement('div')
	root.className = 'lms-rich-field not-prose text-p-sm text-ink-gray-7'

	const caption = document.createElement('span')
	caption.textContent = label
	caption.hidden = hideLabel

	const field = document.createElement('div')
	field.className = 'lms-rich-field__input'
	field.setAttribute('contenteditable', 'true')
	field.setAttribute('role', 'textbox')
	field.setAttribute('aria-label', label)
	field.setAttribute('aria-multiline', String(multiline))
	if (multiline) field.classList.add('lms-rich-field__input--multiline')
	const shown = multiline
		? markdown.render(value)
		: markdown.renderInline(value)
	field.innerHTML = sanitizeAt('rich', clean(shown, multiline))

	const changed = () => onInput(richValue(field, multiline))
	field.addEventListener('input', changed)
	// EditorJS must not read typing or pasting here as acting on the block.
	field.addEventListener('keydown', (event) => {
		event.stopPropagation()
		if (!multiline && event.key === 'Enter') event.preventDefault()
	})
	field.addEventListener('paste', (event) => {
		event.stopPropagation()
		event.preventDefault()
		const text = event.clipboardData?.getData('text/plain') ?? ''
		document.execCommand?.(
			'insertText',
			false,
			multiline ? text : text.replace(/\s*\n\s*/g, ' '),
		)
	})

	const format = (command: 'bold' | 'italic') => {
		document.execCommand?.(command)
		changed()
	}

	// The address box for a link; the selection is kept while it is typed.
	const address = document.createElement('input')
	address.type = 'url'
	address.className = 'lms-rich-field__address'
	address.placeholder = 'https://'
	address.setAttribute('aria-label', __('Link address'))
	address.hidden = true
	let linked: Range | null = null
	address.addEventListener('keydown', (event) => {
		event.stopPropagation()
		if (event.key !== 'Enter') return
		event.preventDefault()
		const url = safeUrl(address.value.trim())
		const selection = window.getSelection()
		address.hidden = true
		if (!linked || !selection) return
		field.focus()
		selection.removeAllRanges()
		selection.addRange(linked)
		document.execCommand?.(url ? 'createLink' : 'unlink', false, url)
		address.value = ''
		changed()
	})
	address.addEventListener('paste', (event) => event.stopPropagation())

	const palette = new Colour({
		api: {
			styles: {
				inlineToolButton: 'lms-rich-field__button',
				inlineToolButtonActive: 'lms-rich-field__button--on',
			},
		} as unknown as API,
	} as InlineToolConstructorOptions).renderActions()

	const bar = document.createElement('div')
	bar.className = 'lms-rich-field__bar'
	bar.append(
		toolButton(boldIcon, __('Bold'), () => format('bold')),
		toolButton(italicIcon, __('Italic'), () => format('italic')),
		toolButton(linkIcon, __('Link'), () => {
			const selection = window.getSelection()
			if (!selection?.rangeCount || !field.contains(selection.anchorNode))
				return
			linked = selection.getRangeAt(0).cloneRange()
			address.hidden = false
			address.focus()
		}),
		toolButton(paletteIcon, __('Colour'), () => {
			palette.hidden = !palette.hidden
		}),
	)

	root.append(caption, bar, palette, address, field)
	return root
}
