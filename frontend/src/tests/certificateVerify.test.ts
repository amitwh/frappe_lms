/**
 * The public certificate verification page.
 *
 * A sponsor opens a certificate's verification link without an account, so the
 * page has to answer with what the server says and nothing more: the details of
 * the certificate the code belongs to, or a plain "no certificate matches".
 *
 * The endpoint is stubbed through frappe-ui's createResource, the way the rest
 * of the app reaches a whitelisted method.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

const { certificateResource, createResourceMock } = vi.hoisted(() => ({
	certificateResource: {
		data: null as Record<string, unknown> | null,
		loading: false,
		fetched: true,
		error: null as Error | null,
		reload: vi.fn(),
		submit: vi.fn(),
	},
	createResourceMock: vi.fn(),
}))

vi.mock('frappe-ui', () => ({
	createResource: createResourceMock,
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
		createResourceMock.mockReset()
		createResourceMock.mockReturnValue(certificateResource)
		certificateResource.data = null
		certificateResource.loading = false
		certificateResource.error = null
	})

	it('checks the code that is in the link', async () => {
		await mountPage('code-42')

		expect(createResourceMock).toHaveBeenCalledWith(
			expect.objectContaining({
				url: 'lms.lms.api.verify_certificate',
				params: { code: 'code-42' },
			}),
		)
	})

	it('shows what the certificate says', async () => {
		certificateResource.data = {
			learner: 'Asha Learner',
			course: 'Concrete Technology',
			batch: 'Kolkata Batch 2026',
			issue_date: '2026-12-06',
			verification_code: 'abc123',
		}

		const wrapper = await mountPage()

		expect(wrapper.text()).toContain('Asha Learner')
		expect(wrapper.text()).toContain('Concrete Technology')
		expect(wrapper.text()).toContain('Kolkata Batch 2026')
		expect(wrapper.text()).toContain('abc123')
		expect(wrapper.text()).toContain('06 Dec 2026')
		expect(wrapper.text()).not.toContain('No certificate matches')
	})

	it('says so plainly when the code belongs to no certificate', async () => {
		certificateResource.data = null

		const wrapper = await mountPage()

		expect(wrapper.text()).toContain('No certificate matches')
		expect(wrapper.text()).not.toContain('This certificate is valid')
	})

	it('says so when the check itself failed', async () => {
		certificateResource.error = new Error('boom')

		const wrapper = await mountPage()

		expect(wrapper.text()).toContain('could not be checked')
		expect(wrapper.text()).not.toContain('No certificate matches')
	})
})
