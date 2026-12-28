import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
	config,
	enableAutoUnmount,
	flushPromises,
	mount,
} from '@vue/test-utils'
import { translate } from './helpers/translate'
import dayjs from '@/utils/dayjs'

vi.stubGlobal('__', translate)
config.global.mocks = { __: translate }
enableAutoUnmount(afterEach)

const PREVIEW_URL = 'lms.lms.whatsapp.preview_notice'
const MESSAGES_URL = 'lms.lms.whatsapp.get_course_messages'
const SEND_URL = 'lms.lms.whatsapp.send_notice'
const RETRY_URL = 'lms.lms.whatsapp.retry_message'

const mock = vi.hoisted(() => ({
	call: vi.fn(),
	toast: { success: vi.fn(), error: vi.fn() },
	fetchHandlers: {} as Record<string, () => unknown>,
	fetchCalls: [] as string[],
}))

vi.mock('frappe-ui', () => ({
	call: mock.call,
	toast: mock.toast,
	createResource: (resourceConfig: any) => {
		const resource: any = {
			_config: resourceConfig,
			fetch: vi.fn(async () => {
				mock.fetchCalls.push(resourceConfig.url)
				const handler = mock.fetchHandlers[resourceConfig.url]
				const data = await (handler ? handler() : null)
				resourceConfig.onSuccess?.(data)
				return data
			}),
		}
		return resource
	},
	Badge: {
		props: ['label', 'theme'],
		template: `<span data-testid="badge" :data-theme="theme">{{ label }}</span>`,
	},
	Button: {
		inheritAttrs: false,
		props: [
			'label',
			'variant',
			'theme',
			'loading',
			'disabled',
			'size',
			'iconLeft',
		],
		emits: ['click'],
		template: `<button v-bind="$attrs" :disabled="disabled || loading" @click="$emit('click')"><span v-if="iconLeft" :class="iconLeft" />{{ label }}<slot /></button>`,
	},
	Dialog: {
		props: ['open', 'title', 'size'],
		emits: ['update:open'],
		methods: {
			close() {
				;(this as any).$emit('update:open', false)
			},
		},
		template: `<div v-if="open" role="dialog"><h2>{{ title }}</h2><slot /><slot name="actions" :close="close" /></div>`,
	},
	FormControl: {
		inheritAttrs: false,
		props: ['modelValue', 'label', 'type', 'rows', 'maxlength', 'required'],
		emits: ['update:modelValue'],
		template: `<label :data-field="label"><template v-if="type === 'checkbox'"><input type="checkbox" :checked="modelValue" @change="$emit('update:modelValue', $event.target.checked)" /></template><textarea v-else-if="type === 'textarea'" :value="modelValue" :maxlength="maxlength" @input="$emit('update:modelValue', $event.target.value)" /><input v-else :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" /></label>`,
	},
}))

import MessageParticipantsDialog from '@/components/Courses/MessageParticipantsDialog.vue'

const previewPayload = (overrides: Record<string, unknown> = {}) => ({
	recipients: 3,
	skipped: { 'they opted out': 1 },
	channel_enabled: true,
	course_title: 'Formwork Basics',
	course_link: 'https://lms.example.com/lms/courses/COURSE-1',
	footer:
		'Sent by ConcreteInfo for Formwork Basics. Reply STOP to stop these messages.',
	max_chars: 1000,
	...overrides,
})

const failedMessage = {
	name: 'MSG-1',
	member: 'ada@acme.com',
	member_name: 'Ada Lovelace',
	kind: 'Notice',
	channel: 'WhatsApp',
	status: 'Failed',
	attempts: 3,
	error: 'gateway down',
	created: '2026-12-28 09:15:00',
	sent_on: null,
	session_date: null,
}

const sentEmail = {
	name: 'MSG-2',
	member: 'bob@acme.com',
	member_name: 'Bob Bool',
	kind: 'Session reminder',
	channel: 'Email',
	status: 'Sent',
	attempts: 0,
	error: '',
	created: '2026-12-27 18:00:00',
	sent_on: '2026-12-27 18:00:00',
	session_date: '2026-12-28',
}

const deliveryPayload = (overrides: Record<string, unknown> = {}) => ({
	summary: { queued: 1, sent: 2, failed: 1, not_sent: 1 },
	messages: [failedMessage, sentEmail],
	channel_enabled: true,
	...overrides,
})

const mountDialog = async () => {
	const wrapper = mount(MessageParticipantsDialog, {
		props: { course: 'COURSE-1', open: false },
		global: { provide: { $dayjs: dayjs } },
	})
	await wrapper.setProps({ open: true })
	await flushPromises()
	return wrapper
}

describe('MessageParticipantsDialog', () => {
	beforeEach(() => {
		mock.call.mockReset()
		mock.toast.success.mockClear()
		mock.toast.error.mockClear()
		mock.fetchCalls.length = 0
		mock.fetchHandlers[PREVIEW_URL] = () => previewPayload()
		mock.fetchHandlers[MESSAGES_URL] = () => deliveryPayload()
	})

	it('preview_renders_counts_and_skipped_reasons', async () => {
		const wrapper = await mountDialog()

		const preview = wrapper.get('[data-testid="notice-preview"]')
		expect(preview.text()).toContain('Will reach 3 learners.')
		expect(preview.text()).toContain('Skipped: 1 they opted out')
		expect(mock.fetchCalls).toContain(PREVIEW_URL)
		expect(mock.fetchCalls).toContain(MESSAGES_URL)
	})

	it('typing_updates_the_character_counter_and_message_preview', async () => {
		const wrapper = await mountDialog()
		const textarea = wrapper.get('[data-field="Message"] textarea')
		const preview = wrapper.get('[data-testid="notice-message-preview"]')

		expect(wrapper.get('[data-testid="notice-char-count"]').text()).toBe(
			'0 / 1000'
		)
		expect(preview.text()).toContain('Type a message to preview it.')

		await textarea.setValue('The room changed.')
		expect(wrapper.get('[data-testid="notice-char-count"]').text()).toBe(
			'17 / 1000'
		)
		const text = preview.text()
		expect(text).toContain('The room changed.')
		expect(text).toContain('https://lms.example.com/lms/courses/COURSE-1')
		expect(text).toContain(
			'Sent by ConcreteInfo for Formwork Basics. Reply STOP to stop these messages.'
		)
	})

	it('include_link_toggle_adds_and_removes_the_course_link', async () => {
		const wrapper = await mountDialog()
		await wrapper.get('[data-field="Message"] textarea').setValue('Hello')
		const preview = wrapper.get('[data-testid="notice-message-preview"]')
		expect(preview.text()).toContain(
			'https://lms.example.com/lms/courses/COURSE-1'
		)

		await wrapper
			.get('[data-field="Include a link to the course"] input')
			.setValue(false)
		expect(preview.text()).not.toContain(
			'https://lms.example.com/lms/courses/COURSE-1'
		)
		expect(preview.text()).toContain('Hello')
		expect(preview.text()).toContain('Reply STOP')
	})

	it('uses_the_preview_character_limit_when_the_server_sets_one', async () => {
		mock.fetchHandlers[PREVIEW_URL] = () => previewPayload({ max_chars: 280 })
		const wrapper = await mountDialog()

		expect(wrapper.get('[data-testid="notice-char-count"]').text()).toBe(
			'0 / 280'
		)
	})

	it('delivery_section_shows_summary_rows_statuses_and_dates', async () => {
		const wrapper = await mountDialog()
		const delivery = wrapper.get('[data-testid="notice-delivery"]')

		expect(delivery.text()).toContain('Queued: 1')
		expect(delivery.text()).toContain('Sent: 2')
		expect(delivery.text()).toContain('Failed: 1')
		expect(delivery.text()).toContain('Not sent: 1')

		const rows = wrapper.findAll('[data-testid="notice-message-row"]')
		expect(rows).toHaveLength(2)
		expect(rows[0].text()).toContain('Ada Lovelace')
		expect(rows[0].text()).toContain('Notice')
		expect(rows[0].text()).toContain('28/12/2026 09:15')
		expect(rows[0].text()).toContain('Attempts: 3')
		expect(rows[0].text()).toContain('gateway down')
		expect(rows[0].find('[data-testid="badge"]').attributes('data-theme')).toBe(
			'red'
		)
		// Only the failed WhatsApp row can be retried.
		expect(
			rows[0].find('[data-testid="notice-retry-MSG-1"]').exists()
		).toBe(true)

		expect(rows[1].text()).toContain('Bob Bool')
		expect(rows[1].text()).toContain('Email')
		expect(rows[1].find('[data-testid="badge"]').attributes('data-theme')).toBe(
			'green'
		)
		expect(rows[1].find('[data-testid="notice-retry-MSG-2"]').exists()).toBe(
			false
		)
	})

	it('badges_queued_and_not_sent_rows_and_offers_retry_only_to_failed_whatsapp', async () => {
		mock.fetchHandlers[MESSAGES_URL] = () =>
			deliveryPayload({
				summary: { queued: 1, sent: 0, failed: 1, not_sent: 1 },
				messages: [
					{ ...failedMessage, name: 'MSG-Q', status: 'Queued' },
					{
						...failedMessage,
						name: 'MSG-N',
						status: 'Not sent',
						error: 'they opted out',
					},
					{
						...failedMessage,
						name: 'MSG-E',
						channel: 'Email',
						error: 'mail refused',
					},
				],
			})
		const wrapper = await mountDialog()
		const rows = wrapper.findAll('[data-testid="notice-message-row"]')

		expect(rows[0].find('[data-testid="badge"]').attributes('data-theme')).toBe(
			'amber'
		)
		expect(rows[1].find('[data-testid="badge"]').attributes('data-theme')).toBe(
			'gray'
		)
		expect(rows[0].find('[data-testid="notice-retry-MSG-Q"]').exists()).toBe(
			false
		)
		expect(rows[1].find('[data-testid="notice-retry-MSG-N"]').exists()).toBe(
			false
		)
		expect(rows[2].find('[data-testid="notice-retry-MSG-E"]').exists()).toBe(
			false
		)
	})

	it('delivery_section_shows_an_empty_state_when_no_message_exists', async () => {
		mock.fetchHandlers[MESSAGES_URL] = () =>
			deliveryPayload({
				summary: { queued: 0, sent: 0, failed: 0, not_sent: 0 },
				messages: [],
			})
		const wrapper = await mountDialog()
		const delivery = wrapper.get('[data-testid="notice-delivery"]')

		expect(delivery.text()).toContain('No messages sent to this course yet.')
		expect(delivery.text()).toContain('Queued: 0')
		expect(wrapper.findAll('[data-testid="notice-message-row"]')).toHaveLength(
			0
		)
	})

	it('shows_the_channel_off_notice_alongside_delivery', async () => {
		mock.fetchHandlers[MESSAGES_URL] = () =>
			deliveryPayload({ channel_enabled: false })
		const wrapper = await mountDialog()

		expect(wrapper.get('[data-testid="notice-delivery"]').text()).toContain(
			'The WhatsApp channel is off; nothing will leave until it is on.'
		)
	})

	it('refresh_asks_for_the_messages_again', async () => {
		const wrapper = await mountDialog()
		const before = mock.fetchCalls.filter((url) => url === MESSAGES_URL).length

		await wrapper.get('[data-testid="notice-delivery-refresh"]').trigger('click')
		await flushPromises()

		const after = mock.fetchCalls.filter((url) => url === MESSAGES_URL).length
		expect(after).toBe(before + 1)
	})

	it('retry_calls_the_endpoint_for_the_failed_row_and_reloads', async () => {
		let calls = 0
		mock.fetchHandlers[MESSAGES_URL] = () => {
			calls += 1
			if (calls === 1) return deliveryPayload()
			return deliveryPayload({
				summary: { queued: 1, sent: 2, failed: 0, not_sent: 1 },
				messages: [
					{
						...failedMessage,
						status: 'Queued',
						attempts: 0,
						error: '',
					},
					sentEmail,
				],
			})
		}
		mock.call.mockResolvedValue({ name: 'MSG-1', status: 'Queued' })
		const wrapper = await mountDialog()

		await wrapper.get('[data-testid="notice-retry-MSG-1"]').trigger('click')
		await flushPromises()

		expect(mock.call).toHaveBeenCalledWith(RETRY_URL, { name: 'MSG-1' })
		expect(mock.toast.success).toHaveBeenCalledWith(
			'Retry queued for Ada Lovelace'
		)
		expect(
			mock.fetchCalls.filter((url) => url === MESSAGES_URL).length
		).toBe(2)
		const rows = wrapper.findAll('[data-testid="notice-message-row"]')
		expect(rows[0].text()).toContain('Queued')
		expect(
			wrapper.find('[data-testid="notice-retry-MSG-1"]').exists()
		).toBe(false)
	})

	it('retry_failure_shows_the_server_message', async () => {
		const failure = Object.assign(
			new Error('Only failed WhatsApp messages can be retried.'),
			{ messages: ['Only failed WhatsApp messages can be retried.'] }
		)
		mock.call.mockRejectedValue(failure)
		const wrapper = await mountDialog()

		await wrapper.get('[data-testid="notice-retry-MSG-1"]').trigger('click')
		await flushPromises()

		expect(mock.toast.error).toHaveBeenCalledWith(
			'Only failed WhatsApp messages can be retried.'
		)
	})

	it('send_is_disabled_until_the_message_has_text', async () => {
		const wrapper = await mountDialog()
		const sendButton = wrapper.get('[data-testid="notice-send"]')
		expect(sendButton.attributes('disabled')).toBeDefined()

		await wrapper.get('[data-field="Message"] textarea').setValue('Hello')
		expect(
			wrapper.get('[data-testid="notice-send"]').attributes('disabled')
		).toBeUndefined()
	})

	it('send_success_toast_keeps_the_simple_message_without_skipped', async () => {
		mock.call.mockResolvedValue({ queued: 2, skipped: {} })
		const wrapper = await mountDialog()
		await wrapper.get('[data-field="Message"] textarea').setValue('Hello')

		await wrapper.get('[data-testid="notice-send"]').trigger('click')
		await flushPromises()

		expect(mock.call).toHaveBeenCalledWith(SEND_URL, {
			course: 'COURSE-1',
			body: 'Hello',
			include_link: 1,
		})
		expect(mock.toast.success).toHaveBeenCalledWith(
			'Queued a notice for 2 learners'
		)
		expect(wrapper.find('[role="dialog"]').exists()).toBe(false)
	})

	it('send_success_toast_mentions_skipped_reasons_when_present', async () => {
		mock.call.mockResolvedValue({
			queued: 2,
			skipped: { 'they opted out': 1, 'there is no phone number': 2 },
		})
		const wrapper = await mountDialog()
		await wrapper.get('[data-field="Message"] textarea').setValue('Hello')

		await wrapper.get('[data-testid="notice-send"]').trigger('click')
		await flushPromises()

		expect(mock.toast.success).toHaveBeenCalledWith(
			'Queued a notice for 2 learners. Skipped: 1 they opted out, 2 there is no phone number.'
		)
	})
})
