import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { reactive } from 'vue'
import {
	PARTICIPANT_CSV_TEMPLATE,
	downloadParticipantCsvTemplate,
	enrollOutcome,
	isEnrollable,
} from '@/components/Enrollment/enrollment'
import type { EnrollPreviewRow, EnrollStatus, EnrollTarget } from '@/types'

const translate = (text: string, args?: unknown[]) =>
	args ? text.replace(/\{(\d+)\}/g, (_, i) => String(args[Number(i)])) : text
vi.stubGlobal('__', translate)
enableAutoUnmount(afterEach)

const { api, callMock, toastMock } = vi.hoisted(() => ({
	api: {} as Record<string, (params: Record<string, unknown>) => unknown>,
	callMock: vi.fn(),
	toastMock: { success: vi.fn(), warning: vi.fn(), error: vi.fn() },
}))

vi.mock('frappe-ui', async () => {
	const { reactive: live } = await import('vue')
	return {
		call: callMock,
		toast: toastMock,
		createResource: (options: { url: string }) => {
			const resource = live({
				loading: false,
				submit: async (
					params: Record<string, unknown>,
					handlers?: {
						onSuccess?: (data: unknown) => void
						onError?: (error: unknown) => void
					}
				) => {
					resource.loading = true
					try {
						const data = await api[options.url](params)
						handlers?.onSuccess?.(data)
						return data
					} catch (error) {
						handlers?.onError?.(error)
						throw error
					} finally {
						resource.loading = false
					}
				},
			})
			return resource
		},
		Avatar: { props: ['image', 'label'], template: `<span />` },
		Badge: {
			props: ['label', 'theme'],
			template: `<span data-badge :data-theme="theme">{{ label }}</span>`,
		},
		Button: {
			inheritAttrs: false,
			props: ['icon', 'label', 'variant'],
			emits: ['click'],
			template: `<button type="button" v-bind="$attrs" :aria-label="$attrs['aria-label'] || label" @click="$emit('click')">{{ label }}</button>`,
		},
		Checkbox: {
			props: ['modelValue', 'disabled'],
			template: `<input type="checkbox" :checked="modelValue" :disabled="disabled" />`,
		},
		ErrorMessage: {
			props: ['message'],
			template: `<div v-if="message" role="alert">{{ message }}</div>`,
		},
		MultiSelect: {
			inheritAttrs: false,
			props: ['modelValue', 'query', 'options', 'error', 'id'],
			emits: ['update:modelValue', 'update:query', 'update:open'],
			methods: {
				focus() {},
				toggle(this: { modelValue: string[]; $emit: Function }, value: string) {
					const has = this.modelValue.includes(value)
					this.$emit(
						'update:modelValue',
						has
							? this.modelValue.filter((item) => item !== value)
							: [...this.modelValue, value]
					)
				},
			},
			template: `<div data-testid="picker" :data-error="error || ''"><input data-testid="picker-query" :id="id + '-search-input'" :value="query" @focus="$emit('update:open', true)" @input="$emit('update:query', $event.target.value)" /><button v-for="o in options" :key="o.value" type="button" data-testid="picker-option" :data-value="o.value" @click="toggle(o.value)">{{ o.label }}</button></div>`,
		},
		Select: {
			props: ['modelValue', 'options'],
			emits: ['update:modelValue'],
			template: `<select data-testid="payment-select" :data-value="modelValue" @change="$emit('update:modelValue', $event.target.value)"><option value=""></option><option v-for="o in options" :key="o.value" :value="o.value">{{ o.label }}</option></select>`,
		},
		Switch: {
			props: ['modelValue'],
			emits: ['update:modelValue'],
			template: `<button type="button" data-testid="payments-switch" :aria-checked="String(!!modelValue)" @click="$emit('update:modelValue', !modelValue)" />`,
		},
		TabButtons: {
			props: ['modelValue', 'options'],
			emits: ['update:modelValue'],
			template: `<div data-testid="tabs" :data-value="modelValue"><button v-for="o in options" :key="o.value" type="button" :data-mode="o.value" @click="$emit('update:modelValue', o.value)">{{ o.label }}</button></div>`,
		},
		Tooltip: {
			props: ['text'],
			template: `<span :data-tooltip="text"><slot /></span>`,
		},
	}
})

vi.mock('@/components/FormShell.vue', () => ({
	default: {
		props: ['title', 'size', 'position'],
		emits: ['close'],
		template: `<div><slot /><div data-testid="actions"><slot name="actions" /></div></div>`,
	},
}))

vi.mock('@/components/HeaderButton.vue', () => ({
	default: {
		inheritAttrs: false,
		props: ['label', 'variant', 'loading', 'disabled'],
		emits: ['click'],
		template: `<button type="button" v-bind="$attrs" :disabled="disabled" @click="$emit('click')">{{ label }}</button>`,
	},
}))

vi.mock('@/utils/composables', async () => {
	const { computed } = await import('vue')
	return {
		useScreenSize: () => ({
			size: { width: 1024, height: 800 },
			isMobile: computed(() => false),
		}),
	}
})

import EnrollStudentsForm from '@/components/Enrollment/EnrollStudentsForm.vue'

const PREVIEW = 'lms.lms.api.get_bulk_enrollment_preview'
const COURSE = 'lms.lms.api.enroll_students_in_course'
const CSV_PREVIEW = 'lms.lms.api.preview_course_participants_csv'
const CSV_IMPORT = 'lms.lms.api.import_course_participants_csv'

const freeCourse: EnrollTarget = {
	doctype: 'LMS Course',
	name: 'C1',
	paidKind: null,
	priceLabel: null,
}
const paidCourse: EnrollTarget = {
	doctype: 'LMS Course',
	name: 'C1',
	paidKind: 'course',
	priceLabel: '₹100',
}
const certificateCourse: EnrollTarget = {
	doctype: 'LMS Course',
	name: 'C1',
	paidKind: 'certificate',
	priceLabel: '₹999',
}

const csvRow = (
	email: string,
	status: EnrollStatus,
	full_name: string | null = null
): EnrollPreviewRow => ({
	member: email,
	full_name,
	user_image: null,
	status,
	linkable_payments: [],
})

beforeEach(() => {
	for (const key of Object.keys(api)) delete api[key]
	callMock.mockReset()
	for (const mock of Object.values(toastMock)) mock.mockReset()
	// Paste-flow endpoints must stay silent while a CSV is loaded.
	api[PREVIEW] = vi.fn(() => {
		throw new Error('the paste preview must not run while a CSV is loaded')
	})
	api[COURSE] = vi.fn(() => {
		throw new Error('the paste enroll must not run while a CSV is loaded')
	})
	api[CSV_PREVIEW] = vi.fn(() => ({ rows: [], seats_left: null, amount: 0 }))
	api[CSV_IMPORT] = vi.fn(() => ({
		created: [],
		added: [],
		upgraded: [],
		errors: [],
	}))
})

type Wrapper = VueWrapper<InstanceType<typeof EnrollStudentsForm>>

const settle = () => flushPromises()

const mountForm = async (target: EnrollTarget = freeCourse) => {
	const wrapper = mount(EnrollStudentsForm, {
		props: { target, refusal: '', loading: false },
		attachTo: document.body,
		global: { mocks: { __: translate } },
	})
	await settle()
	return wrapper
}

/** jsdom won't let `files` be assigned, so define it on the input. */
const pickCsv = async (wrapper: Wrapper, name: string, text: string) => {
	const input = wrapper.get('input[type="file"]')
	const file = new File([text], name, { type: 'text/csv' })
	Object.defineProperty(input.element, 'files', {
		value: [file],
		configurable: true,
	})
	await input.trigger('change')
	await settle()
}

const rowEl = (wrapper: Wrapper, member: string) =>
	wrapper.get(`[data-testid="student-row"][data-member="${member}"]`)

const badgeOf = (wrapper: Wrapper, member: string) =>
	rowEl(wrapper, member).get('[data-badge]').text()

const hasBadge = (wrapper: Wrapper, member: string) =>
	rowEl(wrapper, member).find('[data-badge]').exists()

const memberRows = (wrapper: Wrapper) =>
	wrapper
		.findAll('[data-testid="student-row"]')
		.map((row) => row.attributes('data-member'))

const press = async (wrapper: Wrapper, id: string) => {
	await wrapper.get(`[data-testid="${id}"]`).trigger('click')
	await settle()
}

describe('the participant CSV in the enroll form', () => {
	it('template_download_writes_the_expected_csv', async () => {
		const realCreate = URL.createObjectURL
		const realRevoke = URL.revokeObjectURL
		let blob: Blob | null = null
		let anchor: HTMLAnchorElement | null = null
		const revoke = vi.fn()
		URL.createObjectURL = vi.fn((made: Blob) => {
			blob = made
			return 'blob:test-1'
		}) as typeof URL.createObjectURL
		URL.revokeObjectURL = revoke as typeof URL.revokeObjectURL
		const click = vi
			.spyOn(HTMLAnchorElement.prototype, 'click')
			.mockImplementation(function (this: HTMLAnchorElement) {
				anchor = this
			})

		try {
			downloadParticipantCsvTemplate()
		} finally {
			URL.createObjectURL = realCreate
			URL.revokeObjectURL = realRevoke
			click.mockRestore()
		}

		const lines = (await blob!.text()).split('\n')
		expect(lines[0]).toBe('email,full_name,phone')
		expect(lines[1]).toBe('learner1@example.com,Learner One,+919876543210')
		// The last row carries no number, so the column reads as optional.
		expect(lines[2]).toBe('learner2@example.com,Learner Two,')
		expect(lines).toEqual(PARTICIPANT_CSV_TEMPLATE.split('\n'))
		expect(anchor?.download).toBe('participants-template.csv')
		expect(revoke).toHaveBeenCalledWith('blob:test-1')
	})

	it('picking_a_file_previews_the_csv', async () => {
		const csv = 'email,full_name\nann@x.com,Ann One\nnew@x.com,New Person\n'
		api[CSV_PREVIEW] = vi.fn(() => ({
			rows: [
				csvRow('ann@x.com', 'ready', 'Ann One'),
				csvRow('new@x.com', 'will_create', 'New Person'),
			],
			row_errors: [],
			seats_left: null,
			amount: 0,
		}))
		const wrapper = await mountForm(certificateCourse)

		await pickCsv(wrapper, 'participants.csv', csv)

		expect(api[CSV_PREVIEW]).toHaveBeenCalledWith({
			course: 'C1',
			csv_content: csv,
			purchased_certificate: true,
		})
		expect(api[PREVIEW]).not.toHaveBeenCalled()
		expect(memberRows(wrapper)).toEqual(['ann@x.com', 'new@x.com'])
		expect(rowEl(wrapper, 'ann@x.com').text()).toContain('Ann One')
		expect(wrapper.get('[data-testid="enroll-status"]').text()).toBe(
			'2 students'
		)
	})

	it('will_create_rows_are_enrollable_and_badged_new_user', async () => {
		expect(isEnrollable('will_create')).toBe(true)
		api[CSV_PREVIEW] = vi.fn(() => ({
			rows: [
				csvRow('ann@x.com', 'ready', 'Ann One'),
				csvRow('new@x.com', 'will_create', 'New Person'),
			],
			row_errors: [],
			seats_left: null,
			amount: 0,
		}))
		const wrapper = await mountForm()

		await pickCsv(wrapper, 'participants.csv', 'email\nann@x.com\nnew@x.com\n')

		expect(badgeOf(wrapper, 'new@x.com')).toBe('New user')
		expect(hasBadge(wrapper, 'ann@x.com')).toBe(false)
		const submit = wrapper.get('[data-testid="enroll-submit"]')
		expect(submit.attributes('disabled')).toBeUndefined()
		expect(submit.text()).toBe('Enroll 2 students')
	})

	it('invalid_rows_render_as_non_enrollable_pseudo_rows', async () => {
		expect(isEnrollable('refused')).toBe(false)
		api[CSV_PREVIEW] = vi.fn(() => ({
			rows: [csvRow('ann@x.com', 'ready', 'Ann One')],
			row_errors: [
				{ row: 2, email: 'not-an-email', error: 'Invalid email not-an-email.' },
				{ row: 3, email: '', error: 'Invalid email.' },
			],
			seats_left: null,
			amount: 0,
		}))
		const wrapper = await mountForm()

		await pickCsv(wrapper, 'participants.csv', 'email\nann@x.com\nnonsense\n\n')

		// The pseudo rows sit last, after every readable row.
		expect(memberRows(wrapper)).toEqual(['ann@x.com', 'not-an-email', ''])
		expect(badgeOf(wrapper, 'not-an-email')).toBe('Invalid email')
		expect(badgeOf(wrapper, '')).toBe('Invalid email')
		expect(
			rowEl(wrapper, 'not-an-email').find('[data-slot="list-row-checkbox"]')
		).toBeTruthy()
	})

	it('submit_goes_to_the_import_endpoint_while_a_file_is_loaded', async () => {
		api[CSV_PREVIEW] = vi.fn(() => ({
			rows: [
				csvRow('ann@x.com', 'ready', 'Ann One'),
				csvRow('new@x.com', 'will_create', 'New Person'),
			],
			row_errors: [],
			seats_left: null,
			amount: 0,
		}))
		const importAnswer = {
			created: ['new@x.com'],
			added: ['ann@x.com', 'new@x.com'],
			upgraded: [],
			errors: [],
		}
		let importParams: Record<string, unknown> | null = null
		api[CSV_IMPORT] = vi.fn((params) => {
			importParams = params
			return importAnswer
		})
		const wrapper = await mountForm(paidCourse)

		await pickCsv(wrapper, 'participants.csv', 'email\nann@x.com\nnew@x.com\n')

		// The payment flow stays out of it: no Enter details, Enroll straight away.
		expect(wrapper.find('[data-testid="enroll-details"]').exists()).toBe(false)
		const submit = wrapper.get('[data-testid="enroll-submit"]')
		expect(submit.attributes('disabled')).toBeUndefined()

		await press(wrapper, 'enroll-submit')

		// No payment args, no member list: the CSV text is the whole payload.
		expect(importParams).toEqual({
			course: 'C1',
			csv_content: 'email\nann@x.com\nnew@x.com\n',
			purchased_certificate: false,
		})
		expect(api[COURSE]).not.toHaveBeenCalled()
		expect(toastMock.success).toHaveBeenCalledWith('2 students enrolled', {
			description: '1 new account was created',
		})
		expect(wrapper.emitted('close')).toHaveLength(1)
	})

	it('outcome_mentions_created_accounts', () => {
		const outcome = enrollOutcome({
			added: ['a@x.com'],
			upgraded: [],
			created: ['new1@x.com', 'new2@x.com'],
			errors: [],
		})
		expect(outcome.type).toBe('success')
		expect(outcome.message).toBe('1 student enrolled')
		expect(outcome.description).toBe('2 new accounts were created')

		const single = enrollOutcome({
			added: [],
			upgraded: [],
			created: ['new@x.com'],
			errors: [],
		})
		expect(single.description).toBe('1 new account was created')

		// A result without created accounts keeps the empty description.
		const plain = enrollOutcome({
			added: ['a@x.com'],
			upgraded: [],
			errors: [],
		})
		expect(plain.description).toBe('')
	})
})
