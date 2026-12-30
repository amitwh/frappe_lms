/**
 * The colours lesson text can take. Stored as class names rather than colour
 * values, so index.css can give each one a shade that reads in both themes.
 */
export const COLOURS = ['red', 'amber', 'green', 'blue', 'violet'] as const

export type Colour = (typeof COLOURS)[number]

export type ColourKind = 'text' | 'mark'

export const colourClass = (kind: ColourKind, colour: Colour): string =>
	`lms-${kind}-${colour}`

const KIND_BY_TAG: Record<string, ColourKind> = { SPAN: 'text', MARK: 'mark' }

/** The one palette class an element carries for its tag, or '' for none. */
export function colourClassOf(element: Element): string {
	const kind = KIND_BY_TAG[element.tagName]
	if (!kind) return ''
	const found = COLOURS.find((colour) =>
		element.classList.contains(colourClass(kind, colour)),
	)
	return found ? colourClass(kind, found) : ''
}
