import { BaseInline } from './BaseInline'
import { highlightIcon } from './icons'

export class Highlight extends BaseInline {
	static get title(): string {
		return __('Highlight')
	}

	static get sanitize(): Record<string, boolean> {
		return { mark: true }
	}

	protected get tag(): string {
		return 'MARK'
	}

	protected get icon(): string {
		return highlightIcon
	}
}
