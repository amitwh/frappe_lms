/**
 * Keeps the framework's name out of what the browser shows: with VITE_API_NAMESPACE set at build
 * time, API method URLs and the CSRF header leave under that name, and the reverse proxy
 * (frappe_lms_16_custom, resources/nginx/) maps them back. Unset, everything passes through
 * untouched, so a build without the namespace behaves exactly as before.
 */

const NAMESPACE = (import.meta.env.VITE_API_NAMESPACE ?? '').trim()

// The namespace becomes a path segment and part of a header name, so a bad value
// must fail the build or dev server here rather than ship an app whose requests
// leave half under the framework's name and half under the namespace's.
if (NAMESPACE && !/^[a-z][a-z0-9_]{0,31}$/.test(NAMESPACE)) {
	throw new Error(
		'VITE_API_NAMESPACE must be 1–32 lower-case letters, digits or underscores and start with a letter'
	)
}

// Only a path that begins with the method route names the framework's API: the
// same text inside a query string or fragment belongs to whoever wrote it, and
// `frappecounter.` is a different method owner. The origin (`https://host`,
// `//host`) is kept verbatim, and `frappe.` must be followed by another character.
const METHOD_URL_RE = /^((?:[a-z][a-z0-9+.-]*:)?\/\/[^/?#]*)?\/api\/method\/frappe\.(?=.)/

// The server reads the token under one name only; the proxy accepts the namespaced
// one and maps it back, so any letter case of the match is the same header.
const CSRF_HEADER_RE = /^x-frappe-csrf-token$/i

export function namespacedUrl(
	url: string,
	namespace: string = NAMESPACE
): string {
	if (!namespace) {
		return url
	}
	return url.replace(
		METHOD_URL_RE,
		(_url: string, origin?: string) => `${origin ?? ''}/api/method/${namespace}.`
	)
}

export function namespacedHeader(
	name: string,
	namespace: string = NAMESPACE
): string {
	if (!namespace) {
		return name
	}
	return CSRF_HEADER_RE.test(name) ? `X-${namespace}-CSRF-Token` : name
}

export function renameHeaders<H>(headers: H, namespace: string = NAMESPACE): H {
	if (headers == null) {
		return headers
	}
	if (typeof Headers !== 'undefined' && headers instanceof Headers) {
		const renamed = new Headers()
		headers.forEach((value, name) => {
			renamed.set(namespacedHeader(name, namespace), value)
		})
		return renamed as H
	}
	if (Array.isArray(headers)) {
		return headers.map(
			([name, value]) => [namespacedHeader(name, namespace), value]
		) as H
	}
	const renamed: Record<string, string> = {}
	for (const [name, value] of Object.entries(headers as Record<string, string>)) {
		renamed[namespacedHeader(name, namespace)] = value
	}
	return renamed as H
}

export interface NamespaceTarget {
	fetch: typeof fetch
	XMLHttpRequest?: typeof XMLHttpRequest
}

/**
 * Puts the namespace on every request the two browser transports send, and hands
 * back the function that takes it off again. Without a namespace there is nothing
 * to rewrite, so the target is left alone and a no-op comes back.
 */
export function installApiNamespace(
	target: NamespaceTarget = globalThis,
	namespace: string = NAMESPACE
): () => void {
	if (!namespace) {
		return () => {}
	}

	const originalFetch = target.fetch
	target.fetch = function (this: unknown, input, init) {
		let outgoingInput: RequestInfo | URL = input
		let request: Request | undefined

		if (typeof input === 'string') {
			outgoingInput = namespacedUrl(input, namespace)
		} else if (input instanceof URL) {
			outgoingInput = namespacedUrl(input.toString(), namespace)
		} else if (input instanceof Request) {
			const rewritten = namespacedUrl(input.url, namespace)
			// A Request cannot be edited in place. Handing it as the init of a new one is
			// the standard way to copy it under another URL: method, body, signal, mode and
			// the rest follow without being listed here, so nothing a caller set is lost.
			request = rewritten === input.url ? input : new Request(rewritten, input)
			outgoingInput = request
		}

		let outgoingInit: RequestInit | undefined = init
		const headers = init?.headers ?? request?.headers
		if (headers != null) {
			// A copy, with the token under the namespace's name: the caller's init must not
			// be rewritten under its feet, and a Request's own headers cannot be edited at
			// all. init.headers replaces a Request's headers wholesale, which is what
			// carries the renamed set in.
			outgoingInit = { ...(init ?? {}), headers: renameHeaders(headers, namespace) }
		}

		return originalFetch.call(this, outgoingInput, outgoingInit)
	}

	let restoreXhr: (() => void) | undefined
	const XHR = target.XMLHttpRequest
	if (XHR) {
		const xhrProto = XHR.prototype
		const originalOpen = xhrProto.open as (...args: unknown[]) => void
		const originalSetRequestHeader = xhrProto.setRequestHeader as (
			name: string,
			value: string
		) => void
		xhrProto.open = function (
			this: XMLHttpRequest,
			method: string,
			url: string | URL,
			...rest: unknown[]
		) {
			return originalOpen.call(this, method, namespacedUrl(String(url), namespace), ...rest)
		}
		xhrProto.setRequestHeader = function (
			this: XMLHttpRequest,
			name: string,
			value: string
		) {
			return originalSetRequestHeader.call(this, namespacedHeader(name, namespace), value)
		}
		restoreXhr = () => {
			xhrProto.open = originalOpen
			xhrProto.setRequestHeader = originalSetRequestHeader
		}
	}

	return () => {
		target.fetch = originalFetch
		restoreXhr?.()
	}
}
