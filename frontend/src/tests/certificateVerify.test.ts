/**
 * The public certificate verification page.
 *
 * A sponsor opens a certificate's verification link without an account, so the
 * page has to answer with what the server says and nothing more: the details of
 * the certificate the code belongs to, or a plain "no certificate matches".
 *
 * The endpoint is stubbed through frappe-ui's call, which POSTs - the code is
 * the credential, and it travels in the request body rather than in a query
 * string that a proxy would write to its access log.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

const { callMock } = vi.hoisted(() => ({
	callMock: vi.fn(),
}))

vi.mock('frappe-ui', () => ({
	call: callMock,
	usePageMeta: () => {},
	Badge: { template: `<span><slot name="prefix" /><slot /></span>` },
}))

// @ts-expect-error a JS SFC has no generated types (TS7016)
import CertificateVerify from '@/pages/CertificateVerify.vue'

const mountPage = async (code = 'abc123') => {
	const wrapper = mount(CertificateVerify, {
		props: { code },
		global: {
			mocks: { __: (text: string) => text },
		},
	})
	await flushPromises()
	return wrapper
}

describe('the certificate verification page', () => {
	beforeEach(() => {
		callMock.mockReset()
		callMock.mockResolvedValue(null)
	})

	it('posts the code that is in the link', async () => {
		await mountPage('code-42')

		expect(callMock).toHaveBeenCalledWith('lms.lms.api.verify_certificate', {
			code: 'code-42',
		})
	})

	it('checks again when the link carries another code', async () => {
		const wrapper = await mountPage('code-42')

		await wrapper.setProps({ code: 'code-43' })
		await flushPromises()

		expect(callMock).toHaveBeenCalledTimes(2)
		expect(callMock).toHaveBeenLastCalledWith('lms.lms.api.verify_certificate', {
			code: 'code-43',
		})
	})

	it('shows what the certificate says', async () => {
		callMock.mockResolvedValue({
			learner: 'Asha Learner',
			course: 'Concrete Technology',
			batch: 'Kolkata Batch 2026',
			issue_date: '2026-12-06',
			expiry_date: null,
			expired: false,
			verification_code: 'abc123',
		})

		const wrapper = await mountPage()

		expect(wrapper.text()).toContain('Asha Learner')
		expect(wrapper.text()).toContain('Concrete Technology')
		expect(wrapper.text()).toContain('Kolkata Batch 2026')
		expect(wrapper.text()).toContain('abc123')
		expect(wrapper.text()).toContain('06 Dec 2026')
		expect(wrapper.text()).toContain('This certificate is valid')
		expect(wrapper.text()).not.toContain('No certificate matches')
	})

	it('says so plainly when the code belongs to no certificate', async () => {
		callMock.mockResolvedValue(null)

		const wrapper = await mountPage()

		expect(wrapper.text()).toContain('No certificate matches')
		expect(wrapper.text()).not.toContain('This certificate is valid')
	})

	it('says so when the check itself failed', async () => {
		callMock.mockRejectedValue(new Error('boom'))

		const wrapper = await mountPage()

		expect(wrapper.text()).toContain('could not be checked')
		expect(wrapper.text()).not.toContain('No certificate matches')
	})

	it('says so when the certificate has expired, and does not call it valid', async () => {
		callMock.mockResolvedValue({
			learner: 'Asha Learner',
			course: 'Concrete Technology',
			batch: 'Kolkata Batch 2024',
			issue_date: '2024-12-06',
			expiry_date: '2025-12-06',
			expired: true,
			verification_code: 'abc123',
		})

		const wrapper = await mountPage()

		expect(wrapper.text()).toContain('This certificate has expired')
		expect(wrapper.text()).not.toContain('This certificate is valid')
		expect(wrapper.text()).toContain('06 Dec 2025')
	})
})
