/**
 * Where the landing route and the dashboard live.
 *
 * The marketing page is server-rendered at the site root, outside this SPA's
 * base path, so the SPA cannot render it. The route is kept at the root so a
 * cold visit to /lms still MATCHES something instead of the 404 page; the
 * router's guard sends the browser on to the site root, and
 * `landingRedirect.test.ts` drives that.
 *
 * The dashboard kept its route NAME, so every `{ name: 'Home' }` link still
 * resolves — to its new path.
 *
 * This builds a router from the REAL route table, not a copy of it. A test that
 * reimplements the routes only proves vue-router ranks static above dynamic; it
 * would stay green while the route table said something else entirely.
 *
 * This imports `@/routes` rather than `@/router`, which pulls in the stores and
 * the navigation guard's server calls; the route table has none of that.
 */
import { describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { defineComponent, h } from 'vue'

// Navigation imports each matched page SFC, so stub them; the route table
// from @/routes stays real.
vi.mock('@/pages/Home/Home.vue', () => ({
	default: defineComponent({ render: () => h('div') }),
}))

import { routes } from '@/routes'

describe('the landing route', () => {
	it('keeps a route at the site root for the guard to match', async () => {
		const router = createRouter({ history: createMemoryHistory(), routes })
		await router.push('/')

		expect(router.currentRoute.value.name).toBe('Landing')
		expect(router.currentRoute.value.path).toBe('/')
	})

	it('keeps the dashboard on /home under its old route name', async () => {
		const router = createRouter({ history: createMemoryHistory(), routes })
		await router.push('/home')

		expect(router.currentRoute.value.name).toBe('Home')
		expect(router.currentRoute.value.path).toBe('/home')
	})

	it("sends the landing page's old address to the landing page", async () => {
		const router = createRouter({ history: createMemoryHistory(), routes })
		await router.push('/landing')

		expect(router.currentRoute.value.name).toBe('Landing')
		expect(router.currentRoute.value.path).toBe('/')
	})

	it('leaves no route named Landing off the root', () => {
		const landing = routes.find((route) => route.name === 'Landing')
		expect(landing?.path).toBe('/')

		const home = routes.find((route) => route.name === 'Home')
		expect(home?.path).toBe('/home')
	})
})
