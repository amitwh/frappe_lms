import { createRouter, createWebHistory } from 'vue-router'
import { call } from 'frappe-ui'
import { usersStore } from './stores/user'
import { sessionStore } from './stores/session'
import { useSettings } from './stores/settings'
import { getLmsBasePath, getLmsRoute } from './utils/basePath'
import { leaveSpa } from './utils/leaveSpa'
import { redirectToLogin } from './utils/login'
import { routes } from './routes'

// Run the fresh-site-admin setup check at most once per app load.
let setupChecked = false

// Learning's setup page, or the desk wizard while the site itself is not set up yet.
async function setupRoute(developerMode) {
	const state = await call('lms.lms.onboarding.get_setup_state')
	if (!state?.needs_setup) return null
	// A developer's own site skips the questions and the desk wizard, never the password.
	if (developerMode) return state.needs_password ? { name: 'Setup' } : null
	if (state.setup_url) {
		window.location.href = state.setup_url
		return false
	}
	return { name: 'Setup' }
}

let router = createRouter({
	history: createWebHistory(`/${getLmsBasePath()}`),
	routes,
})

export async function guardNavigation(to, from, next) {
	// Query- or hash-only navigations stay on the page already passed the checks
	// below. `from.name` must be set, or the initial navigation (from
	// START_LOCATION) to an unnamed route would skip the checks entirely.
	if (from.name && to.name === from.name && to.path === from.path) {
		return next()
	}

	const { userResource } = usersStore()
	let { isLoggedIn } = sessionStore()
	const { settings } = useSettings()

	try {
		if (isLoggedIn) {
			await userResource.promise
		}
	} catch (error) {
		isLoggedIn = false
	}

	if (!isLoggedIn) {
		if (to.meta.requiresLogin) {
			redirectToLogin(getLmsRoute(to.fullPath))
			return next(false)
		}
		await settings.promise
		if (!settings.data.allow_guest_access && !to.meta?.guestAccess) {
			// Frappe's own sign-in page is outside the SPA, so this is a plain
			// location change. The SPA navigation is abandoned rather than left
			// half-resolved: a guard that returns without calling next() is an
			// invalid navigation guard, and vue-router rejects it.
			//
			// A route that declares guestAccess is open to a guest whatever the
			// site says: the certificate verification page is there for a sponsor
			// who has no account here.
			redirectToLogin(getLmsRoute(to.fullPath))
			return next(false)
		}
		// A guest has no dashboard, and the course list is not the front door
		// either: the marketing page at the site root is. Sending them there
		// keeps the promise that the front door always loads first.
		if (to.name === 'Home') {
			leaveSpa('/')
			return next(false)
		}
	}

	if (to.name === 'Landing') {
		// The marketing page is server-rendered at the site root, outside this
		// SPA's base path, so vue-router cannot route to it: the browser has to
		// be told. A signed-in user goes to their dashboard instead of the
		// front door.
		leaveSpa(isLoggedIn ? getLmsRoute('home') : '/')
		return next(false)
	}

	if (to.name === 'Setup' && !userResource.data?.is_system_manager) {
		return next({ name: 'Home' })
	}

	if (
		isLoggedIn &&
		!setupChecked &&
		to.name !== 'Setup' &&
		userResource.data?.is_system_manager
	) {
		try {
			const target = await setupRoute(userResource.data?.developer_mode)
			setupChecked = true
			if (target === false) return next(false)
			if (target) return next(target)
		} catch (_) {
			// Fail open for this navigation; the next one asks again.
		}
	}

	return next()
}

router.beforeEach(guardNavigation)

export default router
