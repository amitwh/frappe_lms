import type { App } from 'vue'
import safeHtml from './safeHtml'
import safeSvg from './safeSvg'
import { vExternal } from './external'

export { safeHtml, safeSvg, vExternal }

export function registerDirectives(app: App) {
	app.directive('safe-html', safeHtml)
	app.directive('safe-svg', safeSvg)
	app.directive('external', vExternal)
}
