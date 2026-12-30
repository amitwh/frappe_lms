import type { InlineToolConstructorOptions } from '@editorjs/editorjs'
import { BaseInline } from './BaseInline'
import { ToolButton } from './ToolButton'
import { paletteIcon } from './icons'
import { COLOURS, colourClass, colourClassOf } from './palette'
import type { Colour as ColourName, ColourKind } from './palette'

/** Wraps and unwraps one kind of colour, on top of BaseInline's range handling. */
class ColourRun extends BaseInline {
	colour: ColourName | null = null

	constructor(
		options: InlineToolConstructorOptions,
		private readonly kind: ColourKind,
	) {
		super(options)
	}

	protected get tag(): string {
		return this.kind === 'text' ? 'SPAN' : 'MARK'
	}

	// Any highlight counts, so the palette also restyles or clears the plain
	// amber one the Highlight tool makes. A span counts only if it is coloured.
	protected get selector(): string {
		return this.kind === 'text' ? 'span[class*="lms-text-"]' : 'mark'
	}

	protected get icon(): string {
		return paletteIcon
	}

	protected createWrapper(): HTMLElement {
		const element = document.createElement(this.tag)
		if (this.colour) element.className = colourClass(this.kind, this.colour)
		return element
	}

	protected findWrapper(): HTMLElement | null {
		const node = window.getSelection()?.anchorNode
		const element = node instanceof Element ? node : node?.parentElement
		return element?.closest<HTMLElement>(this.selector) ?? null
	}

	// A wrapper the selection merely touches is left alone: only one holding
	// selected text is taken apart.
	protected wrappersIn(range: Range): HTMLElement[] {
		const selected = this.textPartsIn(range)
		return super
			.wrappersIn(range)
			.filter((wrapper) => selected.some((part) => wrapper.contains(part.node)))
	}
}

const textNodes = (root: Node): Text[] => {
	const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
	const nodes: Text[] = []
	let node: Node | null
	while ((node = walker.nextNode())) nodes.push(node as Text)
	return nodes
}

const offsetOf = (root: Node, container: Node, offset: number): number => {
	const before = document.createRange()
	before.selectNodeContents(root)
	before.setEnd(container, offset)
	return before.toString().length
}

/** The range covering characters `start` to `end` of `root`'s text. Unwrapping
 * replaces nodes, so a selection has to be remembered as text positions. */
const rangeAt = (root: Node, start: number, end: number): Range => {
	const range = document.createRange()
	let seen = 0
	let started = false
	for (const node of textNodes(root)) {
		const next = seen + node.length
		if (!started && start < next) {
			range.setStart(node, start - seen)
			started = true
		}
		if (started && end <= next) {
			range.setEnd(node, end - seen)
			break
		}
		seen = next
	}
	return range
}

/** Give the current selection `colour`, or take its colour away. */
export function paintSelection(
	run: ColourRun,
	colour: ColourName | null,
): void {
	const selection = window.getSelection()
	if (!selection?.rangeCount) return
	const range = selection.getRangeAt(0)
	if (range.collapsed) return
	const node = range.commonAncestorContainer
	const host = (
		node instanceof Element ? node : node.parentElement
	)?.closest<HTMLElement>('[contenteditable="true"]')
	if (!host) return

	const start = offsetOf(host, range.startContainer, range.startOffset)
	const end = offsetOf(host, range.endContainer, range.endOffset)
	const select = () => {
		const next = rangeAt(host, start, end)
		selection.removeAllRanges()
		selection.addRange(next)
		return next
	}

	run.colour = colour
	run.unwrap(range)
	const clear = select()
	if (colour) run.wrap(clear)
	// A field that saves on `input` does not see a change made through the DOM.
	host.dispatchEvent(new Event('input', { bubbles: true }))
}

export class Colour extends ToolButton {
	private readonly runs: Record<ColourKind, ColourRun>
	private panel: HTMLElement | null = null

	constructor(options: InlineToolConstructorOptions) {
		super(options)
		this.runs = {
			text: new ColourRun(options, 'text'),
			mark: new ColourRun(options, 'mark'),
		}
	}

	static get title(): string {
		return __('Colour')
	}

	static get sanitize() {
		// A span is kept only for its colour; any other is unwrapped on save.
		const keepColoured = (element: Element) =>
			colourClassOf(element) ? { class: true } : false
		return { span: keepColoured, mark: { class: true } }
	}

	protected get icon(): string {
		return paletteIcon
	}

	surround(): void {
		if (this.panel) this.panel.hidden = !this.panel.hidden
	}

	checkState(): boolean {
		const node = window.getSelection()?.anchorNode
		const element = node instanceof Element ? node : node?.parentElement
		this.state = Boolean(
			element?.closest('span[class*="lms-text-"], mark[class*="lms-mark-"]'),
		)
		return this.state
	}

	renderActions(): HTMLElement {
		const panel = document.createElement('div')
		panel.className = 'lms-palette'
		panel.hidden = true
		panel.append(
			this.row('text', __('Text colour'), __('Default text colour')),
			this.row('mark', __('Highlight colour'), __('No highlight')),
		)
		this.panel = panel
		return panel
	}

	clear(): void {
		if (this.panel) this.panel.hidden = true
	}

	private row(kind: ColourKind, label: string, none: string): HTMLElement {
		const names: Record<ColourName, string> = {
			red: __('Red'),
			amber: __('Amber'),
			green: __('Green'),
			blue: __('Blue'),
			violet: __('Violet'),
		}
		const row = document.createElement('div')
		row.className = 'lms-palette__row'
		row.setAttribute('role', 'group')
		row.setAttribute('aria-label', label)
		row.append(
			this.swatch(kind, null, none),
			...COLOURS.map((colour) =>
				this.swatch(kind, colour, `${label}: ${names[colour]}`),
			),
		)
		return row
	}

	private swatch(
		kind: ColourKind,
		colour: ColourName | null,
		label: string,
	): HTMLButtonElement {
		const button = document.createElement('button')
		button.type = 'button'
		button.className = 'lms-palette__swatch'
		button.setAttribute('aria-label', label)
		button.title = label
		button.dataset.kind = kind
		button.dataset.colour = colour ?? 'none'
		if (colour) {
			const sample = document.createElement(kind === 'text' ? 'span' : 'mark')
			sample.className = colourClass(kind, colour)
			sample.textContent = 'A'
			button.append(sample)
		} else {
			button.textContent = '⊘'
		}
		// Pressing a button would otherwise drop the text selection first.
		button.addEventListener('mousedown', (event) => event.preventDefault())
		button.addEventListener('click', (event) => {
			event.preventDefault()
			paintSelection(this.runs[kind], colour)
		})
		return button
	}
}
