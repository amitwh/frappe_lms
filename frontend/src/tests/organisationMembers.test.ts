import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
	config,
	enableAutoUnmount,
	flushPromises,
	mount,
} from '@vue/test-utils'
import { toast } from 'frappe-ui'
import { translate } from './helpers/translate'
import type { OrgMemberRow } from '@/components/Settings/Organisation/organisation'

vi.stubGlobal('__', translate)
config.global.mocks = { __: translate }
enableAutoUnmount(afterEach)

const { callMock } = vi.hoisted(() => ({ callMock: vi.fn() }))

// organisation.ts pulls cleanError from the util barrel, whose import chain
// is far wider than this section needs. The section reads the server's words
// back, so the identity is the honest stand-in.
vi.mock('@/utils', () => ({ cleanError: (message: unknown) => message }))

vi.mock('frappe-ui', () => ({
	call: callMock,
	toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
	Button: {
		inheritAttrs: false,
		props: ['icon', 'label', 'variant', 'theme', 'loading', 'disabled'],
		emits: ['click'],
		template: `<button v-bind="$attrs" :data-variant="variant" :data-theme="theme" :disabled="disabled || loading" @click="$emit('click')"><span v-if="icon" :class="icon" />{{ label }}<slot name="icon" /><slot name="prefix" /><slot /></button>`,
	},
	// SettingsTable draws badges from the slot, SettingsHeader from the label
	// prop, so the stub answers both.
	Badge: {
		props: ['label', 'theme', 'variant'],
		template: `<span data-testid="badge" :data-theme="theme" :data-variant="variant">{{ label }}<slot /></span>`,
	},
	Avatar: {
		props: ['image', 'label'],
		template: `<span data-testid="avatar" />`,
	},
	// The real Dropdown opens a menu; the section's actions are reached by
	// clicking an option, so the stub lays the options out as buttons.
	Dropdown: {
		props: ['options', 'button'],
		template: `<div data-testid="dropdown"><button v-for="o in options" :key="o.label" type="button" :data-label="o.label" @click="o.onClick && o.onClick()">{{ o.label }}</button></div>`,
	},
	Switch: {
		props: ['modelValue', 'disabled'],
		emits: ['update:modelValue'],
		template: `<button type="button" data-testid="switch-toggle" :disabled="disabled" :aria-checked="String(Boolean(modelValue))" @click="$emit('update:modelValue', !modelValue)" />`,
	},
	LoadingIndicator: {
		template: `<span data-testid="loading" />`,
	},
	FormControl: {
		inheritAttrs: false,
		props: ['modelValue', 'label', 'type', 'placeholder', 'required', 'options'],
		emits: ['update:modelValue'],
		template: `<label :data-field="label" :data-value="modelValue" :data-required="String(!!required)">{{ label }}<select v-if="type === 'select'" @change="$emit('update:modelValue', $event.target.value)"><option v-for="o in options" :key="o.value" :value="o.value">{{ o.label }}</option></select><input v-else :value="modelValue" :type="type" :placeholder="placeholder" @input="$emit('update:modelValue', $event.target.value)" /></label>`,
	},
	Select: {
		props: ['modelValue', 'options'],
		emits: ['update:modelValue'],
		template: `<select data-testid="org-select" :value="modelValue" @change="$emit('update:modelValue', $event.target.value)"><option v-for="o in options" :key="o.value" :value="o.value">{{ o.label }}</option></select>`,
	},
	TabButtons: {
		props: ['modelValue', 'options'],
		emits: ['update:modelValue'],
		template: `<div data-testid="tabs"><button v-for="o in options" :key="o.value" type="button" :data-value="o.value" @click="$emit('update:modelValue', o.value)">{{ o.label }}</button></div>`,
	},
	Dialog: {
		props: ['open', 'title', 'size'],
		emits: ['update:open'],
		template: `<div v-if="open" role="dialog"><h2>{{ title }}</h2><slot /><slot name="actions" /></div>`,
	},
	ErrorMessage: {
		props: ['message'],
		template: `<div role="alert" data-testid="error">{{ message }}</div>`,
	},
}))

import OrganisationMembers from '@/components/Settings/Organisation/OrganisationMembers.vue'

const GET = 'lms.lms.organisation_members.get_organisation_members'
const ADD = 'lms.lms.organisation_members.add_organisation_member'
const SET_ACTIVE = 'lms.lms.organisation_members.set_organisation_member_active'
const SIGN_IN_LINK = 'lms.lms.organisation_members.get_member_sign_in_link'
const RESEND = 'lms.lms.organisation_members.resend_member_invitation'
const SET_PHONE = 'lms.lms.organisation_members.set_organisation_member_phone'
const WHATSAPP_LINK = 'lms.lms.organisation_members.get_member_whatsapp_link'
const SET_WHATSAPP_OPT_OUT =
	'lms.lms.organisation_members.set_organisation_member_whatsapp_opt_out'

const row = (overrides: Partial<OrgMemberRow> = {}): OrgMemberRow => ({
	organisation: 'ORG-ACME',
	organisation_name: 'Acme Ltd',
	member: 'ada@acme.com',
	member_name: 'Ada Lovelace',
	email: 'ada@acme.com',
	role: 'Learner',
	active: 1,
	from_date: null,
	to_date: null,
	// Signed in, so the rows below only badge "Never signed in" when a test
	// asks for it with an explicit null.
	last_login: '2026-12-01 10:00:00',
	user_enabled: 1,
	// Neither nudged nor carrying a number, so the rows below only show the
	// phone and nudge lines when a test asks for them explicitly.
	last_nudge: null,
	mobile_no: null,
	whatsapp_opt_out: false,
	...overrides,
})

// The shape frappe's call() throws: the method names the exception, the
// server's own text lives in `messages`, and the exception class in `exc_type`.
const failure = (excType: string, message: string) =>
	Object.assign(new Error(`method ${excType}`), {
		exc_type: excType,
		messages: [message],
	})

/** One seam: what each endpoint answers for this test. */
const answer = (handlers: Record<string, () => unknown>) => {
	callMock.mockImplementation((url: string) => {
		const handler = handlers[url]
		if (!handler) throw new Error(`unexpected endpoint: ${url}`)
		return handler()
	})
}

const ADD_OK = () =>
	Promise.resolve({
		member: 'ada@acme.com',
		role: 'Learner',
		created_user: 0,
		organisation: 'ORG-ACME',
	})

const mountSection = async () => {
	const wrapper = mount(OrganisationMembers, { props: { label: 'Organisation' } })
	await flushPromises()
	return wrapper
}

describe('OrganisationMembers', () => {
	beforeEach(() => {
	// The component logs a refused call for support; the refusal itself is asserted.
	vi.spyOn(console, 'error').mockImplementation(() => {})
		callMock.mockReset()
		vi.mocked(toast.success).mockClear()
		vi.mocked(toast.error).mockClear()
	})

	it('section_hidden_for_callers_without_an_org_role', async () => {
		answer({
[GET]: () =>
				Promise.reject(
					failure('PermissionError', 'You do not have an organisation role.')
				),
		})
		const wrapper = await mountSection()

		expect(wrapper.find('[data-testid="org-members-section"]').exists()).toBe(
			false
		)
		expect(wrapper.get('[data-testid="org-refusal"]').text()).toBe(
			'You do not have an organisation role.'
		)
		expect(wrapper.find('[data-testid="org-add"]').exists()).toBe(false)
	})

	it('members_table_renders_grouped_by_organisation', async () => {
		answer({
[GET]: () =>
				Promise.resolve({
					readonly: false,
					members: [
						row(),
						row({
							member: 'bob@acme.com',
							member_name: 'Bob Bool',
							email: 'bob@acme.com',
							role: 'Supervisor',
							active: 0,
							user_enabled: 0,
						}),
						row({
							organisation: 'ORG-ZEN',
							organisation_name: 'Zenith Pvt',
							member: 'cara@zen.com',
							member_name: 'Cara Curl',
							email: 'cara@zen.com',
						}),
					],
				}),
		})
		const wrapper = await mountSection()

		expect(
			wrapper.findAll('[data-testid="org-group-header"]').map((header) => header.text())
		).toEqual(['Acme Ltd', 'Zenith Pvt'])
		// One table per organisation, the rows under their own heading.
		expect(wrapper.findAll('[role="table"]')).toHaveLength(2)
		// In row order: role, then the status badges, the disabled note last.
		expect(
			wrapper.findAll('[data-testid="badge"]').map((badge) => badge.text())
		).toEqual([
			'Learner',
			'Active',
			'Supervisor',
			'Inactive',
			'Account disabled',
			'Learner',
			'Active',
		])
		const text = wrapper.text()
		expect(text).toContain('Ada Lovelace')
		expect(text).toContain('ada@acme.com')
	})

	it('readonly_hides_add_and_toggle', async () => {
		answer({
[GET]: () => Promise.resolve({ readonly: true, members: [row()] }),
		})
		const wrapper = await mountSection()

		expect(wrapper.find('[data-testid="org-add"]').exists()).toBe(false)
		expect(wrapper.find('[data-testid="switch-toggle"]').exists()).toBe(false)
		expect(wrapper.get('[data-testid="org-members-section"]').exists()).toBe(
			true
		)
		expect(wrapper.text()).toContain('Ada Lovelace')
	})

	it('add_existing_user_by_email', async () => {
		answer({
[GET]: () => Promise.resolve({ readonly: false, members: [row()] }),
[ADD]: ADD_OK,
		})
		const wrapper = await mountSection()

		await wrapper.get('[data-testid="org-add"]').trigger('click')
		expect(wrapper.find('[role="dialog"]').exists()).toBe(true)
		await wrapper.get('[data-field="Email"] input').setValue('ada@acme.com')
		await wrapper.get('[data-testid="org-add-submit"]').trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(ADD, {
			organisation: 'ORG-ACME',
			role: 'Learner',
			email: 'ada@acme.com',
		})
		expect(toast.success).toHaveBeenCalledWith('ada@acme.com added to Acme Ltd')
		expect(wrapper.find('[role="dialog"]').exists()).toBe(false)
		// The section re-reads the list, so the new row is there without a reload.
		expect(callMock).toHaveBeenCalledTimes(3) // get, add, get again
	})

	it('add_new_person_creates_the_account', async () => {
		answer({
[GET]: () => Promise.resolve({ readonly: false, members: [row()] }),
[ADD]: ADD_OK,
		})
		const wrapper = await mountSection()

		await wrapper.get('[data-testid="org-add"]').trigger('click')
		await wrapper.get('[data-testid="tabs"] [data-value="new"]').trigger('click')
		await wrapper.get('[data-field="Full Name"] input').setValue('Grace Hopper')
		await wrapper.get('[data-field="Email"] input').setValue('grace@acme.com')
		await wrapper.get('[data-testid="org-add-submit"]').trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(ADD, {
			organisation: 'ORG-ACME',
			role: 'Learner',
			email: 'grace@acme.com',
			full_name: 'Grace Hopper',
		})
		// A new person is named in the toast; the account has no row to read yet.
		expect(toast.success).toHaveBeenCalledWith('Grace Hopper added to Acme Ltd')
		expect(wrapper.find('[role="dialog"]').exists()).toBe(false)
	})

	it('add_member_requires_an_email', async () => {
		answer({
[GET]: () => Promise.resolve({ readonly: false, members: [row()] }),
[ADD]: ADD_OK,
		})
		const wrapper = await mountSection()

		await wrapper.get('[data-testid="org-add"]').trigger('click')
		await wrapper.get('[data-testid="org-add-submit"]').trigger('click')
		await flushPromises()

		expect(callMock).not.toHaveBeenCalledWith(ADD, expect.anything())
		expect(toast.error).not.toHaveBeenCalled()
		expect(wrapper.get('[data-testid="error"]').text()).toBe(
			'Email is required'
		)
		expect(wrapper.find('[role="dialog"]').exists()).toBe(true)
	})

	it('deactivate_toggle_calls_set_active', async () => {
		answer({
[GET]: () => Promise.resolve({ readonly: false, members: [row()] }),
[SET_ACTIVE]: () => Promise.resolve({ member: 'ada@acme.com', active: 0 }),
		})
		const wrapper = await mountSection()

		expect(
			wrapper.get('[data-testid="switch-toggle"]').attributes('aria-checked')
		).toBe('true')
		await wrapper.get('[data-testid="switch-toggle"]').trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(SET_ACTIVE, {
			organisation: 'ORG-ACME',
			member: 'ada@acme.com',
			active: 0,
		})
		expect(toast.success).toHaveBeenCalledWith('Ada Lovelace deactivated')
	})

	it('admin_role_error_surfaces_verbatim', async () => {
		const MESSAGE = 'Admin members decide tenancy and are managed from the desk.'
		answer({
[GET]: () => Promise.resolve({ readonly: false, members: [row()] }),
[ADD]: () => Promise.reject(failure('ValidationError', MESSAGE)),
		})
		const wrapper = await mountSection()

		await wrapper.get('[data-testid="org-add"]').trigger('click')
		await wrapper.get('[data-field="Email"] input').setValue('ada@acme.com')
		await wrapper.get('[data-testid="org-add-submit"]').trigger('click')
		await flushPromises()

		expect(toast.error).toHaveBeenCalledWith(MESSAGE)
		expect(toast.success).not.toHaveBeenCalled()
		// The dialog stays open on a refusal, so the submission can be corrected.
		expect(wrapper.find('[role="dialog"]').exists()).toBe(true)
	})

	// Signed in
	// ---------

	/** The cells of the table's nth row (0 is the header row), in column order. */
	const rowCells = async (
		wrapper: Awaited<ReturnType<typeof mountSection>>,
		index: number
	) =>
		wrapper
			.findAll('[role="row"]')
			[index]
			.findAll('[role="cell"]')
			.map((cell) => cell.text())

	it('never_signed_in_member_is_badged_and_read_never', async () => {
		answer({
	[GET]: () =>
				Promise.resolve({
					readonly: false,
					members: [row({ last_login: null })],
				}),
		})
		const wrapper = await mountSection()

		expect(
			wrapper
				.findAll('[data-testid="badge"]')
				.map((badge) => badge.text())
		).toEqual(['Learner', 'Active', 'Never signed in'])
		// The Signed in column, third cell of the data row: the word, not a date.
		expect((await rowCells(wrapper, 1))[2]).toBe('Never')
	})

	it('signed_in_member_carries_no_never_badge', async () => {
		answer({
	[GET]: () => Promise.resolve({ readonly: false, members: [row()] }),
		})
		const wrapper = await mountSection()

		expect(
			wrapper
				.findAll('[data-testid="badge"]')
				.map((badge) => badge.text())
		).not.toContain('Never signed in')
		expect((await rowCells(wrapper, 1))[2]).toBe('01 Dec 2026')
	})

	// Handing over a sign-in link
	// ---------------------------

	it('copy_sign_in_link_calls_the_endpoint_and_writes_the_clipboard', async () => {
		const LINK = 'https://lms.example.com/update-password?key=abc123'
		const writeText = vi.fn().mockResolvedValue(undefined)
		Object.defineProperty(navigator, 'clipboard', {
			value: { writeText },
			configurable: true,
		})
		answer({
	[GET]: () => Promise.resolve({ readonly: false, members: [row()] }),
	[SIGN_IN_LINK]: () => Promise.resolve({ link: LINK }),
		})
		const wrapper = await mountSection()

		await wrapper.get('[data-label="Copy sign-in link"]').trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(SIGN_IN_LINK, {
			organisation: 'ORG-ACME',
			member: 'ada@acme.com',
		})
		expect(writeText).toHaveBeenCalledWith(LINK)
		expect(toast.success).toHaveBeenCalledWith(
			'Sign-in link copied. Send it to Ada Lovelace by WhatsApp or SMS. It works until it is used.'
		)
		// The automatic copy worked, so the fallback dialog never opens.
		expect(wrapper.find('[role="dialog"]').exists()).toBe(false)
	})

	it('resend_invite_calls_the_endpoint_and_toasts', async () => {
		answer({
	[GET]: () => Promise.resolve({ readonly: false, members: [row()] }),
	[RESEND]: () => Promise.resolve({ member: 'ada@acme.com', sent: 1 }),
		})
		const wrapper = await mountSection()

		await wrapper.get('[data-label="Resend invite"]').trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(RESEND, {
			organisation: 'ORG-ACME',
			member: 'ada@acme.com',
		})
		expect(toast.success).toHaveBeenCalledWith(
			'Invitation sent to ada@acme.com'
		)
	})

	it('readonly_list_has_no_actions_column', async () => {
		answer({
	[GET]: () => Promise.resolve({ readonly: true, members: [row()] }),
		})
		const wrapper = await mountSection()

		expect(wrapper.find('[data-testid="dropdown"]').exists()).toBe(false)
		// The read columns stay: a Supervisor still reads who never signed in.
		expect(
			wrapper
				.findAll('[role="columnheader"]')
				.map((cell) => cell.text())
		).toContain('Signed in')
	})

	it('the_never_signed_in_toggle_carries_the_count_and_filters', async () => {
		answer({
	[GET]: () =>
				Promise.resolve({
					readonly: false,
					members: [
						row(),
						row({
							member: 'bob@acme.com',
							member_name: 'Bob Bool',
							email: 'bob@acme.com',
							last_login: null,
						}),
					],
				}),
		})
		const wrapper = await mountSection()

		const toggle = wrapper.get('[data-testid="org-never-toggle"]')
		expect(toggle.text()).toBe('Never signed in: 1')
		expect(toggle.attributes('aria-pressed')).toBe('false')

		await toggle.trigger('click')
		await flushPromises()

		expect(
			wrapper.get('[data-testid="org-never-toggle"]').attributes('aria-pressed')
		).toBe('true')
		// The header row plus the one member left: Bob, who never signed in.
		expect(wrapper.findAll('[role="row"]')).toHaveLength(2)
		expect(wrapper.text()).toContain('Bob Bool')
		expect(wrapper.text()).not.toContain('Ada Lovelace')
	})

	// Phone number and the last nudge
	// -------------------------------

	it('a_row_reads_its_phone_number_and_a_row_without_one_the_note', async () => {
		answer({
	[GET]: () =>
				Promise.resolve({
					readonly: false,
					members: [
						row({ mobile_no: '919876543210' }),
						row({
							member: 'bob@acme.com',
							member_name: 'Bob Bool',
							email: 'bob@acme.com',
							mobile_no: null,
						}),
					],
				}),
		})
		const wrapper = await mountSection()

		// The member cell stacks the name, the email, then the number.
		expect((await rowCells(wrapper, 1))[0]).toContain('919876543210')
		expect(wrapper.text()).toContain('No phone number')
	})

	it('the_nudged_line_shows_only_for_a_member_with_a_last_nudge', async () => {
		answer({
	[GET]: () =>
				Promise.resolve({
					readonly: false,
					members: [
						row({ last_nudge: '2026-12-07 09:30:00' }),
						row({
							member: 'bob@acme.com',
							member_name: 'Bob Bool',
							email: 'bob@acme.com',
							last_nudge: null,
						}),
					],
				}),
		})
		const wrapper = await mountSection()

		expect(wrapper.text()).toContain('Nudged 07/12/2026')
		expect(wrapper.text()).not.toContain('Nudged 08/12/2026')
		// Only the nudged member's row carries the line.
		expect(
			(await rowCells(wrapper, 1))[2].includes('Nudged 07/12/2026')
		).toBe(true)
		expect(
			(await rowCells(wrapper, 2))[2].includes('Nudged')
		).toBe(false)
	})

	// Setting the phone number
	// ------------------------

	it('set_phone_posts_the_number_and_reloads_the_list', async () => {
		answer({
	[GET]: () => Promise.resolve({ readonly: false, members: [row()] }),
	[SET_PHONE]: () =>
				Promise.resolve({ member: 'ada@acme.com', mobile_no: '9876543210' }),
		})
		const wrapper = await mountSection()

		await wrapper.get('[data-label="Set phone"]').trigger('click')
		expect(wrapper.find('[role="dialog"]').exists()).toBe(true)
		await wrapper
			.get('[data-field="Phone number"] input')
			.setValue(' 98765 43210 ')
		await wrapper.get('[data-testid="org-phone-save"]').trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(SET_PHONE, {
			organisation: 'ORG-ACME',
			member: 'ada@acme.com',
			phone: '98765 43210',
		})
		expect(toast.success).toHaveBeenCalledWith('Phone number saved')
		// The row is the list's truth, so the section re-reads it.
		expect(callMock).toHaveBeenCalledTimes(3) // get, set, get again
		expect(wrapper.find('[role="dialog"]').exists()).toBe(false)
	})

	it('an_empty_phone_posts_an_empty_phone_and_says_removed', async () => {
		answer({
	[GET]: () =>
				Promise.resolve({ readonly: false, members: [row({ mobile_no: '9876543210' })] }),
	[SET_PHONE]: () =>
				Promise.resolve({ member: 'ada@acme.com', mobile_no: null }),
		})
		const wrapper = await mountSection()

		await wrapper.get('[data-label="Set phone"]').trigger('click')
		// The dialog opens with the number the row carries.
		expect(
			wrapper.get('[data-field="Phone number"] input').element as HTMLInputElement
		).toHaveProperty('value', '9876543210')
		await wrapper.get('[data-field="Phone number"] input').setValue('   ')
		await wrapper.get('[data-testid="org-phone-save"]').trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(SET_PHONE, {
			organisation: 'ORG-ACME',
			member: 'ada@acme.com',
			phone: '',
		})
		expect(toast.success).toHaveBeenCalledWith('Phone number removed')
	})

	it('a_number_the_server_refuses_shows_the_server_s_words', async () => {
		const MESSAGE = 'Enter a phone number of 6 to 15 digits.'
		answer({
	[GET]: () => Promise.resolve({ readonly: false, members: [row()] }),
	[SET_PHONE]: () => Promise.reject(failure('ValidationError', MESSAGE)),
		})
		const wrapper = await mountSection()

		await wrapper.get('[data-label="Set phone"]').trigger('click')
		await wrapper
			.get('[data-field="Phone number"] input')
			.setValue('abc 12')
		await wrapper.get('[data-testid="org-phone-save"]').trigger('click')
		await flushPromises()

		expect(toast.error).toHaveBeenCalledWith(MESSAGE)
		expect(toast.success).not.toHaveBeenCalled()
		// The dialog stays open, so the number can be corrected.
		expect(wrapper.find('[role="dialog"]').exists()).toBe(true)
	})

	// The hand-off over WhatsApp
	// --------------------------

	it('send_link_on_whatsapp_confirms_first_then_opens_the_returned_url', async () => {
		const URL =
			'https://wa.me/919876543210?text=Hello%20Ada%2C%20your%20sign-in%20link'
		const openSpy = vi.spyOn(window, 'open').mockReturnValue(null)
		answer({
	[GET]: () =>
				Promise.resolve({ readonly: false, members: [row({ mobile_no: '919876543210' })] }),
	[WHATSAPP_LINK]: () =>
				Promise.resolve({
					member: 'ada@acme.com',
					phone: '919876543210',
					link: 'https://lms.example.com/update-password?key=abc123',
					url: URL,
				}),
		})
		const wrapper = await mountSection()

		await wrapper.get('[data-label="Send link on WhatsApp"]').trigger('click')

		// The confirmation comes first, and nothing is asked of the server yet.
		expect(wrapper.get('[role="dialog"]').text()).toContain(
			'A link sent earlier stops working'
		)
		expect(callMock).not.toHaveBeenCalledWith(WHATSAPP_LINK, expect.anything())

		await wrapper.get('[data-testid="org-whatsapp-open"]').trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(WHATSAPP_LINK, {
			organisation: 'ORG-ACME',
			member: 'ada@acme.com',
		})
		expect(openSpy).toHaveBeenCalledTimes(1)
		expect(openSpy).toHaveBeenCalledWith(URL, '_blank', 'noopener')
	})

	it('a_member_without_a_phone_is_sent_to_set_phone_instead', async () => {
		answer({
	[GET]: () =>
				Promise.resolve({ readonly: false, members: [row({ mobile_no: null })] }),
	[WHATSAPP_LINK]: () => Promise.reject(new Error('must not be called')),
		})
		const wrapper = await mountSection()

		await wrapper.get('[data-label="Add a phone number for WhatsApp"]').trigger('click')

		// The phone dialog is open and the WhatsApp endpoint was never asked.
		expect(wrapper.find('[data-field="Phone number"] input').exists()).toBe(true)
		expect(callMock).not.toHaveBeenCalledWith(WHATSAPP_LINK, expect.anything())
		await flushPromises()
		expect(callMock).not.toHaveBeenCalledWith(WHATSAPP_LINK, expect.anything())
	})

	// Pausing WhatsApp messages
	// -------------------------

	it('pausing_whatsapp_messages_calls_the_endpoint_and_reloads', async () => {
		answer({
			[GET]: () => Promise.resolve({ readonly: false, members: [row()] }),
			[SET_WHATSAPP_OPT_OUT]: () =>
				Promise.resolve({ member: 'ada@acme.com', whatsapp_opt_out: true }),
		})
		const wrapper = await mountSection()

		expect(wrapper.find('[data-label="Pause WhatsApp messages"]').exists()).toBe(
			true
		)
		await wrapper.get('[data-label="Pause WhatsApp messages"]').trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(SET_WHATSAPP_OPT_OUT, {
			organisation: 'ORG-ACME',
			member: 'ada@acme.com',
			opt_out: true,
		})
		expect(toast.success).toHaveBeenCalledWith(
			'WhatsApp messages paused for Ada Lovelace'
		)
		expect(callMock).toHaveBeenCalledTimes(3) // get, set, get again
	})

	it('paused_member_is_badged_and_can_resume_whatsapp_messages', async () => {
		answer({
			[GET]: () =>
				Promise.resolve({
					readonly: false,
					members: [
						row({ whatsapp_opt_out: true, mobile_no: '919876543210' }),
					],
				}),
			[SET_WHATSAPP_OPT_OUT]: () =>
				Promise.resolve({ member: 'ada@acme.com', whatsapp_opt_out: false }),
		})
		const wrapper = await mountSection()

		expect(
			wrapper
				.findAll('[data-testid="badge"]')
				.map((badge) => badge.text())
		).toEqual(['Learner', 'Active', 'WhatsApp paused'])
		// A paused member still gets the wa.me hand-off opened by the browser,
		// but the app's own send action is hidden because the recipient rule
		// would refuse it.
		expect(wrapper.find('[data-label="Send link on WhatsApp"]').exists()).toBe(
			true
		)
		expect(
			wrapper.find('[data-label="Send sign-in link by the app"]').exists()
		).toBe(false)
		expect(wrapper.find('[data-label="Pause WhatsApp messages"]').exists()).toBe(
			false
		)

		await wrapper.get('[data-label="Resume WhatsApp messages"]').trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(SET_WHATSAPP_OPT_OUT, {
			organisation: 'ORG-ACME',
			member: 'ada@acme.com',
			opt_out: false,
		})
		expect(toast.success).toHaveBeenCalledWith(
			'WhatsApp messages resumed for Ada Lovelace'
		)
	})

	it('readonly_member_list_keeps_the_paused_badge_and_hides_the_action', async () => {
		answer({
			[GET]: () =>
				Promise.resolve({
					readonly: true,
					members: [row({ whatsapp_opt_out: true })],
				}),
		})
		const wrapper = await mountSection()

		expect(
			wrapper
				.findAll('[data-testid="badge"]')
				.map((badge) => badge.text())
		).toContain('WhatsApp paused')
		expect(wrapper.find('[data-testid="dropdown"]').exists()).toBe(false)
		expect(wrapper.find('[data-label="Resume WhatsApp messages"]').exists()).toBe(
			false
		)
	})

	// Adding a member with a phone number
	// -----------------------------------

	it('add_member_passes_the_phone_when_filled_and_nothing_when_empty', async () => {
		answer({
	[GET]: () => Promise.resolve({ readonly: false, members: [row()] }),
	[ADD]: ADD_OK,
		})
		const wrapper = await mountSection()

		await wrapper.get('[data-testid="org-add"]').trigger('click')
		await wrapper.get('[data-field="Email"] input').setValue('ada@acme.com')
		await wrapper
			.get('[data-field="Phone number"] input')
			.setValue('+91 98765 43210')
		await wrapper.get('[data-testid="org-add-submit"]').trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(ADD, {
			organisation: 'ORG-ACME',
			role: 'Learner',
			email: 'ada@acme.com',
			phone: '+91 98765 43210',
		})

		// A second round with the field left empty sends no phone at all.
		callMock.mockClear()
		await wrapper.get('[data-testid="org-add"]').trigger('click')
		await wrapper.get('[data-field="Email"] input').setValue('ada@acme.com')
		await wrapper.get('[data-testid="org-add-submit"]').trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(ADD, {
			organisation: 'ORG-ACME',
			role: 'Learner',
			email: 'ada@acme.com',
		})
	})
})
