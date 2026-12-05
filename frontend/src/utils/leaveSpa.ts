/**
 * A navigation that leaves the SPA's base path.
 *
 * vue-router resolves every route against the base path it was created with
 * (`/lms` here), so a page served OUTSIDE that base — the marketing page at
 * the site root — is not something it can route to. The browser has to be
 * told, and this is the one place that says so, so a test can stub it
 * instead of reaching into `window.location`.
 */
export function leaveSpa(href: string): void {
	window.location.replace(href)
}
