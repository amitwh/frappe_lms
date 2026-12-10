import DOMPurify from 'dompurify'
import type { Directive } from 'vue'

// An SVG-only profile: the drawing vocabulary survives; scripts, event
// handlers and foreign objects do not. svgFilters keeps the fe* primitives a
// drop shadow or blur needs. This is the render-time half of the SVG
// allowlist — the save-time half lives server-side
// (lms/lms/html_sanitizer.py), so a markup written by any other route still
// cannot carry script to the page.
const SVG_PROFILE = { USE_PROFILES: { svg: true, svgFilters: true } }

export const safeSvgSanitize = (markup?: string | null): string =>
	markup ? DOMPurify.sanitize(markup, SVG_PROFILE) : ''

const render = (el: HTMLElement, value?: string | null) => {
	el.innerHTML = safeSvgSanitize(value)
}

const safeSvg: Directive<HTMLElement, string | null | undefined> = {
	mounted: (el, binding) => render(el, binding.value),
	updated: (el, binding) => {
		if (binding.value !== binding.oldValue) render(el, binding.value)
	},
}

export default safeSvg
