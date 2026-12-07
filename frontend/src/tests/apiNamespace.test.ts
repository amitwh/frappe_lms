import { afterEach, beforeEach, describe, expect, it, vi, type Mock } from 'vitest'
import {
	installApiNamespace,
	namespacedHeader,
	namespacedUrl,
	renameHeaders,
	type NamespaceTarget,
} from '@/apiNamespace'

const RESPONSE = { ok: true }

// The spies live on the prototype, like the methods they stand in for, so
// installApiNamespace can wrap and restore them the way it wraps a real one.
// Assertions target the spies themselves: after an install the prototype
// methods are the wrapper, not what the wrapper calls.
const openSpy = vi.fn()
const setHeaderSpy = vi.fn()
class FakeXMLHttpRequest {
	declare open: Mock
	declare setRequestHeader: Mock
}
FakeXMLHttpRequest.prototype.open = openSpy
FakeXMLHttpRequest.prototype.setRequestHeader = setHeaderSpy

function fakeTarget() {
	return {
		// Typed as Mock so the tests can pass it any call signature and read any
		// recorded call back; what matters is what the wrapper passes through.
		fetch: vi.fn(async () => RESPONSE) as Mock,
		XMLHttpRequest: FakeXMLHttpRequest,
	}
}
type FakeTarget = ReturnType<typeof fakeTarget>

// The DOM test environment replaces the global Request with a shim that cannot take a Request as
// its init: it spreads the Request and loses the method, the body and the headers. The class that
// shim extends is the standard one, and the tests that copy a Request use it, in place of the
// shim, for as long as they run.
function standardRequestClass(): typeof Request {
	const parent = Object.getPrototypeOf(Request) as unknown
	return typeof parent === 'function' && /Request/.test(parent.name)
		? (parent as typeof Request)
		: Request
}

// Every install registers its restore here, so afterEach can take the shared
// XHR prototype back before the next test wraps it again.
let restoreInstall = () => {}

function installOn(fake: FakeTarget, namespace = 'ci') {
	restoreInstall = installApiNamespace(fake as unknown as NamespaceTarget, namespace)
	return fake
}

describe('namespacedUrl', () => {
	it('rewrites the method path on root-relative, absolute and protocol-relative URLs', () => {
		expect(namespacedUrl('/api/method/frappe.client.get_list', 'ci')).toBe(
			'/api/method/ci.client.get_list'
		)
		expect(
			namespacedUrl('https://site.example/api/method/frappe.client.get_list', 'ci')
		).toBe('https://site.example/api/method/ci.client.get_list')
		expect(
			namespacedUrl('//site.example/api/method/frappe.client.get_list', 'ci')
		).toBe('//site.example/api/method/ci.client.get_list')
	})

	it('keeps the query string and fragment as they are', () => {
		expect(namespacedUrl('/api/method/frappe.x?a=1&b=2#top', 'ci')).toBe(
			'/api/method/ci.x?a=1&b=2#top'
		)
	})

	it('leaves look-alikes alone', () => {
		expect(namespacedUrl('/api/method/frappecounter.x', 'ci')).toBe(
			'/api/method/frappecounter.x'
		)
		expect(namespacedUrl('/api/method/lms.lms.api.x', 'ci')).toBe(
			'/api/method/lms.lms.api.x'
		)
		expect(namespacedUrl('/assets/frappe/x.js', 'ci')).toBe('/assets/frappe/x.js')
		expect(namespacedUrl('/api/method/frappe.', 'ci')).toBe('/api/method/frappe.')
	})

	it('leaves a prefix that only appears in the query alone', () => {
		const url = '/api/method/lms.lms.api.x?next=/api/method/frappe.client.get_list'
		expect(namespacedUrl(url, 'ci')).toBe(url)
	})

	it('leaves everything alone without a namespace', () => {
		expect(namespacedUrl('/api/method/frappe.client.get_list', '')).toBe(
			'/api/method/frappe.client.get_list'
		)
		expect(namespacedUrl('https://site.example/api/method/frappe.x', '')).toBe(
			'https://site.example/api/method/frappe.x'
		)
	})
})

describe('namespacedHeader', () => {
	it('renames the token header in any letter case', () => {
		expect(namespacedHeader('X-Frappe-CSRF-Token', 'ci')).toBe('X-ci-CSRF-Token')
		expect(namespacedHeader('x-frappe-csrf-token', 'ci')).toBe('X-ci-CSRF-Token')
		expect(namespacedHeader('X-FRAPPE-CSRF-TOKEN', 'ci')).toBe('X-ci-CSRF-Token')
	})

	it('leaves other headers alone', () => {
		expect(namespacedHeader('X-Frappe-Site-Name', 'ci')).toBe('X-Frappe-Site-Name')
		expect(namespacedHeader('Accept', 'ci')).toBe('Accept')
	})

	it('leaves everything alone without a namespace', () => {
		expect(namespacedHeader('X-Frappe-CSRF-Token', '')).toBe('X-Frappe-CSRF-Token')
	})
})

describe('renameHeaders', () => {
	it('renames the keys of a plain object and leaves the values and input alone', () => {
		const headers = {
			'X-Frappe-CSRF-Token': 'token-1',
			Accept: 'application/json',
		}
		expect(renameHeaders(headers, 'ci')).toEqual({
			'X-ci-CSRF-Token': 'token-1',
			Accept: 'application/json',
		})
		expect(headers).toEqual({
			'X-Frappe-CSRF-Token': 'token-1',
			Accept: 'application/json',
		})
	})

	it('renames the names in a pair array, into a new array', () => {
		const headers: [string, string][] = [
			['X-Frappe-CSRF-Token', 'token-1'],
			['Accept', 'application/json'],
		]
		const renamed = renameHeaders(headers, 'ci')
		expect(renamed).toEqual([
			['X-ci-CSRF-Token', 'token-1'],
			['Accept', 'application/json'],
		])
		expect(renamed).not.toBe(headers)
	})

	it('renames the keys of a Headers instance', () => {
		const renamed = renameHeaders(
			new Headers({ 'X-Frappe-CSRF-Token': 'token-1', Accept: 'application/json' }),
			'ci'
		)
		expect(renamed).toBeInstanceOf(Headers)
		expect((renamed as Headers).get('X-ci-CSRF-Token')).toBe('token-1')
		expect((renamed as Headers).get('Accept')).toBe('application/json')
		expect((renamed as Headers).get('X-Frappe-CSRF-Token')).toBeNull()
	})

	it('passes null and undefined through', () => {
		expect(renameHeaders(undefined, 'ci')).toBeUndefined()
		expect(renameHeaders(null, 'ci')).toBeNull()
	})
})

describe('installApiNamespace', () => {
	beforeEach(() => {
		vi.clearAllMocks()
		vi.stubGlobal('Request', standardRequestClass())
	})

	// The XHR prototype is shared across tests; an install left in place would
	// make the next one wrap the wrapper.
	afterEach(() => {
		restoreInstall()
		vi.unstubAllGlobals()
	})

	it('rewrites a string URL and the headers it sends, and passes the result back', async () => {
		const fake = fakeTarget()
		const originalFetch = fake.fetch
		installOn(fake)

		const result = await fake.fetch('/api/method/frappe.client.get_list', {
			method: 'POST',
			body: 'payload',
			headers: { 'X-Frappe-CSRF-Token': 'token-1', Accept: 'application/json' },
		})

		expect(result).toBe(RESPONSE)
		expect(originalFetch).toHaveBeenCalledTimes(1)
		const [url, init] = originalFetch.mock.calls[0]
		expect(url).toBe('/api/method/ci.client.get_list')
		expect(init.method).toBe('POST')
		expect(init.body).toBe('payload')
		expect(init.headers).toEqual({
			'X-ci-CSRF-Token': 'token-1',
			Accept: 'application/json',
		})
	})

	it('rewrites a URL input into its rewritten string', async () => {
		const fake = fakeTarget()
		const originalFetch = fake.fetch
		installOn(fake)

		await fake.fetch(new URL('https://site.example/api/method/frappe.x'))

		expect(originalFetch.mock.calls[0][0]).toBe(
			'https://site.example/api/method/ci.x'
		)
	})

	it('rewrites a Request input, keeping its method and body', async () => {
		const fake = fakeTarget()
		const originalFetch = fake.fetch
		installOn(fake)

		const input = new Request(
			'https://site.example/api/method/frappe.client.get_list',
			{
				method: 'POST',
				body: 'payload',
				headers: { 'X-Frappe-CSRF-Token': 'token-1' },
			}
		)
		await fake.fetch(input)

		expect(originalFetch).toHaveBeenCalledTimes(1)
		const [outgoing, init] = originalFetch.mock.calls[0]
		expect(outgoing).toBeInstanceOf(Request)
		expect(outgoing).not.toBe(input)
		expect(outgoing.url).toBe('https://site.example/api/method/ci.client.get_list')
		expect(outgoing.method).toBe('POST')
		expect(await outgoing.text()).toBe('payload')
		// A Request's own headers cannot be edited: the renamed set travels in init, which
		// replaces the Request's headers when the request goes out.
		expect(new Headers(init.headers).get('X-ci-CSRF-Token')).toBe('token-1')
		expect(new Headers(init.headers).get('X-Frappe-CSRF-Token')).toBeNull()
	})

	it('keeps a Request whose URL is not an API method, renaming only its token header', async () => {
		const fake = fakeTarget()
		const originalFetch = fake.fetch
		installOn(fake)

		const input = new Request('https://site.example/assets/frappe/ui.js', {
			headers: { 'X-Frappe-CSRF-Token': 'token-1', Accept: 'application/json' },
		})
		await fake.fetch(input)

		const [outgoing, init] = originalFetch.mock.calls[0]
		expect(outgoing).toBe(input)
		expect(new Headers(init.headers).get('X-ci-CSRF-Token')).toBe('token-1')
		expect(new Headers(init.headers).get('Accept')).toBe('application/json')
	})

	it('passes the init through untouched when it carries no headers, or is absent', async () => {
		const fake = fakeTarget()
		const originalFetch = fake.fetch
		installOn(fake)

		const init = { method: 'POST', body: 'payload' }
		await fake.fetch('/api/method/frappe.x', init)
		await fake.fetch('/api/method/frappe.y')

		expect(originalFetch.mock.calls[0][0]).toBe('/api/method/ci.x')
		expect(originalFetch.mock.calls[0][1]).toBe(init)
		expect(originalFetch.mock.calls[1][1]).toBeUndefined()
	})

	it('rewrites a bodiless Request without inventing a body', async () => {
		const fake = fakeTarget()
		const originalFetch = fake.fetch
		installOn(fake)

		const input = new Request('https://site.example/api/method/frappe.client.get_list')
		await fake.fetch(input)

		const [outgoing] = originalFetch.mock.calls[0]
		expect(outgoing.url).toBe('https://site.example/api/method/ci.client.get_list')
		expect(outgoing.method).toBe('GET')
		expect(await outgoing.text()).toBe('')
	})

	it('lets init headers win over the Request headers', async () => {
		const fake = fakeTarget()
		const originalFetch = fake.fetch
		installOn(fake)

		const input = new Request(
			'https://site.example/api/method/frappe.client.get_list',
			{
				method: 'POST',
				body: 'payload',
				headers: { 'X-Frappe-CSRF-Token': 'from-request' },
			}
		)
		await fake.fetch(input, {
			headers: { 'X-Frappe-CSRF-Token': 'from-init', Accept: 'application/json' },
		})

		const [, init] = originalFetch.mock.calls[0]
		expect(init.headers['X-ci-CSRF-Token']).toBe('from-init')
		expect(init.headers['Accept']).toBe('application/json')
	})

	it('rewrites the XHR URL and the token header, leaving other headers alone', () => {
		const fake = installOn(fakeTarget())
		const xhr = new fake.XMLHttpRequest()

		xhr.open('POST', '/api/method/frappe.upload?x=1')
		xhr.setRequestHeader('X-Frappe-CSRF-Token', 'token-1')
		xhr.setRequestHeader('Accept', 'application/json')

		expect(openSpy).toHaveBeenCalledWith('POST', '/api/method/ci.upload?x=1')
		expect(setHeaderSpy).toHaveBeenNthCalledWith(1, 'X-ci-CSRF-Token', 'token-1')
		expect(setHeaderSpy).toHaveBeenNthCalledWith(2, 'Accept', 'application/json')
	})

	it('puts the original functions back after restore', () => {
		const fake = fakeTarget()
		const originalFetch = fake.fetch

		const restore = installApiNamespace(
			fake as unknown as NamespaceTarget,
			'ci'
		)
		restoreInstall = restore
		expect(fake.fetch).not.toBe(originalFetch)
		expect(FakeXMLHttpRequest.prototype.open).not.toBe(openSpy)

		restore()
		expect(fake.fetch).toBe(originalFetch)
		expect(FakeXMLHttpRequest.prototype.open).toBe(openSpy)
		expect(FakeXMLHttpRequest.prototype.setRequestHeader).toBe(setHeaderSpy)
	})

	it('wraps nothing and passes the very same arguments through without a namespace', async () => {
		const fake = fakeTarget()
		const originalFetch = fake.fetch
		installOn(fake, '')

		expect(fake.fetch).toBe(originalFetch)
		const input = '/api/method/frappe.client.get_list'
		const init = { headers: { 'X-Frappe-CSRF-Token': 'token-1' } }
		await fake.fetch(input, init)

		expect(originalFetch).toHaveBeenCalledTimes(1)
		expect(originalFetch.mock.calls[0][0]).toBe(input)
		expect(originalFetch.mock.calls[0][1]).toBe(init)
	})
})

describe('module load', () => {
	it('rejects a value that is not a lower-case name', async () => {
		vi.stubEnv('VITE_API_NAMESPACE', 'CI-Client')
		vi.resetModules()
		await expect(import('@/apiNamespace')).rejects.toThrow(
			'VITE_API_NAMESPACE must be 1–32 lower-case letters, digits or underscores and start with a letter'
		)
	})

	it('defaults the helpers to the build-time namespace', async () => {
		vi.stubEnv('VITE_API_NAMESPACE', 'ci')
		vi.resetModules()
		const mod = await import('@/apiNamespace')
		expect(mod.namespacedUrl('/api/method/frappe.x')).toBe('/api/method/ci.x')
		expect(mod.namespacedHeader('X-Frappe-CSRF-Token')).toBe('X-ci-CSRF-Token')
	})

	afterEach(() => {
		vi.unstubAllEnvs()
	})
})
