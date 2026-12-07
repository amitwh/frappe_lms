import { afterEach, describe, expect, it, vi } from 'vitest'

describe('certificate PDF URL', () => {
	afterEach(() => {
		vi.unstubAllEnvs()
		vi.resetModules()
	})

	it('is the framework download URL with the certificate and its template', async () => {
		vi.stubEnv('VITE_API_NAMESPACE', '')
		const { certificatePdfUrl } = await import('@/utils/certificate')
		expect(certificatePdfUrl({ name: 'ab12cd', template: 'Standard Certificate' })).toBe(
			'/api/method/frappe.utils.print_format.download_pdf?doctype=LMS+Certificate&name=ab12cd&format=Standard%20Certificate&no_letterhead=1'
		)
	})

	it('goes out under the API namespace when one is built in', async () => {
		// A certificate opens in a new tab: it is a plain URL, so the namespace cannot ride on a request.
		vi.stubEnv('VITE_API_NAMESPACE', 'ci')
		const { certificatePdfUrl } = await import('@/utils/certificate')
		expect(certificatePdfUrl({ name: 'ab12cd', template: 'Standard Certificate' })).toBe(
			'/api/method/ci.utils.print_format.download_pdf?doctype=LMS+Certificate&name=ab12cd&format=Standard%20Certificate&no_letterhead=1'
		)
	})
})
