import { BaseInline } from './BaseInline'
import { subscriptIcon } from './icons'

export class Subscript extends BaseInline {
	static get title(): string {
		return __('Subscript')
	}

	static get sanitize(): Record<string, boolean> {
		return { sub: true }
	}

	protected get tag(): string {
		return 'SUB'
	}

	protected get icon(): string {
		return subscriptIcon
	}
}
