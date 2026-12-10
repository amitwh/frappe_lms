import { BaseInline } from './BaseInline'
import { superscriptIcon } from './icons'

export class Superscript extends BaseInline {
	static get title(): string {
		return __('Superscript')
	}

	static get sanitize(): Record<string, boolean> {
		return { sup: true }
	}

	protected get tag(): string {
		return 'SUP'
	}

	protected get icon(): string {
		return superscriptIcon
	}
}
