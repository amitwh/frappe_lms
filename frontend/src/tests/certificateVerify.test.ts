/**
 * The public certificate verification page.
 *
 * A sponsor opens the certificate's verification address without an account, so
 * the page has to answer with what the server says and nothing more: the
 * details of the certificate the code belongs to, or a plain "no certificate
 * matches".
 *
 * The code is typed into the page and posted. It is a credential, and a
 * credential does not travel in a URL: the address bar, the browser's history
 * and every proxy's access log would carry it.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'

const { callMock } = vi.hoisted(() => ({
	callMock: vi.fn(),
}))

vi.mock('frappe-ui', () => ({
	call: callMock,
	usePageMeta: () => {},
	Badge: { template: `<span><slot name="prefix" /><slot /></span>` },
	Button: { template: `<button><slot /></button>` },
}))

// @ts-expect-error a JS SFC has no generated types (TS7016)
import CertificateVerify from '@/pages/CertificateVerify.vue'

const mountPage = async () => {
	const wrapper = mount(CertificateVerify, {
		global: {
			mocks: { __: (text: string) => text },
		},
	})
	await flushPromises()
	return wrapper
}

const typeCode = async (wrapper: VueWrapper, code: string) => {
	await wrapper.find('input#verification-code').setValue(code)
	await wrapper.find('form').trigger('submit')
	await flushPromises()
}

describe('the certificate verification page', () => {
	beforeEach(() => {
		callMock.mockReset()
		callMock.mockResolvedValue(null)
	})

	it('asks for the code and checks nothing until one is entered', async () => {
		const wrapper = await mountPage()

		expect(callMock).not.toHaveBeenCalled()
		expect(wrapper.find('input#verification-code').exists()).toBe(true)
	})

	it('posts the code the sponsor typed', async () => {
		const wrapper = await mountPage()

		await typeCode(wrapper, 'code-42')

		expect(callMock).toHaveBeenCalledWith('lms.lms.api.verify_certificate', {
			code: 'code-42',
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
		await typeCode(wrapper, 'abc123')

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
		await typeCode(wrapper, 'no-such-code')

		expect(wrapper.text()).toContain('No certificate matches')
		expect(wrapper.text()).not.toContain('This certificate is valid')
	})

	it('says so when the check itself failed', async () => {
		callMock.mockRejectedValue(new Error('boom'))

		const wrapper = await mountPage()
		await typeCode(wrapper, 'abc123')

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
		await typeCode(wrapper, 'abc123')

		expect(wrapper.text()).toContain('This certificate has expired')
		expect(wrapper.text()).not.toContain('This certificate is valid')
		expect(wrapper.text()).toContain('06 Dec 2025')
	})
})
