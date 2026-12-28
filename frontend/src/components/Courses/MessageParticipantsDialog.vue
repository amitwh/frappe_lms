<template>
	<Dialog v-model:open="open" :title="__('Message participants')" size="lg">
		<template #default>
			<div class="flex flex-col gap-4">
				<p class="text-p-sm text-ink-gray-6">
					{{
						__(
							'This goes to every learner enrolled in the course who has a number and has not opted out. Messages leave at a measured pace, 07:00–20:00 IST.'
						)
					}}
				</p>
				<div class="flex flex-col gap-1">
					<FormControl
						v-model="body"
						type="textarea"
						:label="__('Message')"
						:rows="5"
						:maxlength="maxChars"
						:required="true"
					/>
					<div
						data-testid="notice-char-count"
						class="text-end text-p-xs text-ink-gray-6"
					>
						{{ body.length }} / {{ maxChars }}
					</div>
				</div>
				<FormControl
					v-model="includeLink"
					type="checkbox"
					:label="__('Include a link to the course')"
				/>
				<div
					data-testid="notice-message-preview"
					class="flex flex-col gap-1 rounded-4 border border-outline-gray-2 bg-surface-gray-2 px-3 py-2"
				>
					<div class="text-p-xs font-medium text-ink-gray-6">
						{{ __('Message preview') }}
					</div>
					<div
						v-if="messagePreview"
						class="whitespace-pre-line break-words text-p-sm text-ink-gray-8"
					>
						{{ messagePreview }}
					</div>
					<div v-else class="text-p-sm text-ink-gray-6">
						{{ __('Type a message to preview it.') }}
					</div>
				</div>
				<div
					v-if="preview"
					data-testid="notice-preview"
					class="rounded-4 bg-surface-gray-2 px-3 py-2 text-p-sm text-ink-gray-7"
				>
					<div>
						{{ __('Will reach {0} learners.').format(preview.recipients) }}
					</div>
					<div v-if="preview.channel_enabled === false" class="text-ink-red-4">
						{{
							__(
								'The WhatsApp channel is off; nothing will leave until it is on.'
							)
						}}
					</div>
					<div v-if="skippedText" class="text-ink-gray-6">
						{{ skippedText }}
					</div>
				</div>

				<div
					data-testid="notice-delivery"
					class="flex flex-col gap-2 rounded-4 border border-outline-gray-2 px-3 py-2"
				>
					<div class="flex items-center justify-between gap-2">
						<div class="text-p-base font-medium text-ink-gray-8">
							{{ __('Delivery status') }}
						</div>
						<Button
							variant="subtle"
							:label="__('Refresh')"
							icon-left="lucide-refresh-cw"
							:loading="refreshing"
							data-testid="notice-delivery-refresh"
							@click="refreshMessages"
						/>
					</div>
					<div
						v-if="delivery && delivery.channel_enabled === false"
						class="text-p-sm text-ink-red-4"
					>
						{{
							__(
								'The WhatsApp channel is off; nothing will leave until it is on.'
							)
						}}
					</div>
					<template v-if="delivery">
						<div
							data-testid="notice-delivery-summary"
							class="flex flex-wrap gap-x-3 gap-y-1 text-p-sm text-ink-gray-7"
						>
							<span data-testid="notice-summary-queued">
								{{ __('Queued: {0}').format(delivery.summary.queued) }}
							</span>
							<span data-testid="notice-summary-sent">
								{{ __('Sent: {0}').format(delivery.summary.sent) }}
							</span>
							<span data-testid="notice-summary-failed">
								{{ __('Failed: {0}').format(delivery.summary.failed) }}
							</span>
							<span data-testid="notice-summary-not-sent">
								{{ __('Not sent: {0}').format(delivery.summary.not_sent) }}
							</span>
						</div>
						<div
							v-if="!delivery.messages.length"
							data-testid="notice-delivery-empty"
							class="text-p-sm text-ink-gray-6"
						>
							{{ __('No messages sent to this course yet.') }}
						</div>
						<div v-else class="flex max-h-56 flex-col gap-2 overflow-y-auto">
							<div
								v-for="message in delivery.messages"
								:key="message.name"
								data-testid="notice-message-row"
								class="flex items-start justify-between gap-2 rounded-4 bg-surface-gray-2 px-3 py-2"
							>
								<div class="min-w-0 flex-1">
									<div class="truncate text-p-sm font-medium text-ink-gray-8">
										{{ message.member_name || message.member }}
									</div>
									<div class="text-p-xs text-ink-gray-6">
										<span>{{ __(message.kind) }}</span>
										<template v-if="message.channel === 'Email'">
											<span> · {{ __('Email') }}</span>
										</template>
										<template v-if="messageDate(message)">
											<span> · {{ messageDate(message) }}</span>
										</template>
									</div>
									<div
										v-if="message.attempts || message.error"
										class="text-p-xs text-ink-gray-6"
									>
										<span v-if="message.attempts">
											{{ __('Attempts: {0}').format(message.attempts) }}
										</span>
										<span v-if="message.attempts && message.error"> · </span>
										<span v-if="message.error" class="break-words">
											{{ message.error }}
										</span>
									</div>
								</div>
								<div class="flex shrink-0 items-center gap-2">
									<Badge
										:theme="statusTheme(message.status)"
										:label="__(message.status)"
									/>
									<Button
										v-if="canRetry(message)"
										size="sm"
										variant="subtle"
										:label="__('Retry')"
										:data-testid="`notice-retry-${message.name}`"
										:loading="retrying.includes(message.name)"
										:disabled="retrying.includes(message.name)"
										@click="retry(message)"
									/>
								</div>
							</div>
						</div>
					</template>
					<div v-else-if="loadingDelivery" class="text-p-sm text-ink-gray-6">
						{{ __('Loading delivery status') }}
					</div>
				</div>
			</div>
		</template>
		<template #actions="{ close }">
			<div class="flex justify-end pb-5">
				<Button
					variant="solid"
					:loading="sending"
					:disabled="!body.trim()"
					data-testid="notice-send"
					@click="send(close)"
				>
					{{ __('Send on WhatsApp') }}
				</Button>
			</div>
		</template>
	</Dialog>
</template>

<script setup lang="ts">
import { computed, inject, ref, watch } from 'vue'
import {
	Badge,
	Button,
	call,
	createResource,
	Dialog,
	FormControl,
	toast,
} from 'frappe-ui'
import type { FrappeResourceError } from 'frappe-ui'

const props = defineProps<{ course: string }>()
const open = defineModel<boolean>('open', { default: false })

const body = ref('')
const includeLink = ref(true)
const sending = ref(false)

interface NoticePreview {
	recipients: number
	skipped: Record<string, number>
	channel_enabled: boolean
	course_title?: string
	course_link?: string
	footer?: string
	max_chars?: number
}

interface CourseMessage {
	name: string
	member: string
	member_name?: string | null
	kind: string
	channel: string
	status: string
	attempts?: number
	error?: string | null
	created?: string | null
	sent_on?: string | null
	session_date?: string | null
}

interface CourseMessages {
	summary: {
		queued: number
		sent: number
		failed: number
		not_sent: number
	}
	messages: CourseMessage[]
	channel_enabled: boolean
}

const preview = ref<NoticePreview | null>(null)
const delivery = ref<CourseMessages | null>(null)
const loadingDelivery = ref(false)
const refreshing = ref(false)
const retrying = ref<string[]>([])

const dayjs = inject<((value?: string | Date) => any) | null>('$dayjs', null)

const maxChars = computed(() => preview.value?.max_chars ?? 1000)

const skippedParts = (skipped: Record<string, number> | undefined) =>
	Object.entries(skipped ?? {}).map(([reason, count]) => `${count} ${reason}`)

const skippedText = computed(() => {
	const parts = skippedParts(preview.value?.skipped)
	return parts.length ? __('Skipped: {0}').format(parts.join(', ')) : ''
})

const messagePreview = computed(() => {
	const text = body.value.trim()
	if (!text) return ''
	const lines = [text]
	if (includeLink.value && preview.value?.course_link) {
		lines.push(preview.value.course_link)
	}
	let previewText = lines.join('\n')
	if (preview.value?.footer) {
		previewText = `${previewText}\n\n${preview.value.footer}`
	}
	return previewText
})

const previewResource = createResource({
	url: 'lms.lms.whatsapp.preview_notice',
	method: 'POST',
	makeParams: () => ({ course: props.course }),
	onSuccess(data: NoticePreview | null) {
		preview.value = data
	},
})

const messagesResource = createResource({
	url: 'lms.lms.whatsapp.get_course_messages',
	method: 'POST',
	makeParams: () => ({ course: props.course }),
	onSuccess(data: CourseMessages | null) {
		delivery.value = data
	},
})

const refreshMessages = async () => {
	if (refreshing.value) return
	refreshing.value = true
	try {
		await messagesResource.fetch()
	} catch (error) {
		toast.error(
			(error as FrappeResourceError).message ||
				__('Could not load the delivery status')
		)
	} finally {
		refreshing.value = false
	}
}

const loadDelivery = async () => {
	loadingDelivery.value = true
	try {
		await refreshMessages()
	} finally {
		loadingDelivery.value = false
	}
}

watch(open, (isOpen) => {
	if (!isOpen) return
	body.value = ''
	includeLink.value = true
	preview.value = null
	delivery.value = null
	previewResource.fetch()
	loadDelivery()
})

const statusTheme = (status: string): 'green' | 'red' | 'amber' | 'gray' => {
	if (status === 'Sent') return 'green'
	if (status === 'Failed') return 'red'
	if (status === 'Queued') return 'amber'
	return 'gray'
}

const messageDate = (message: CourseMessage): string => {
	const value = message.created
	if (!value || !dayjs) return value ? String(value) : ''
	const parsed = dayjs(value)
	return typeof parsed?.format === 'function'
		? parsed.format('DD/MM/YYYY HH:mm')
		: String(value)
}

const canRetry = (message: CourseMessage): boolean =>
	message.channel === 'WhatsApp' && message.status === 'Failed'

const retry = async (message: CourseMessage) => {
	if (retrying.value.includes(message.name)) return
	retrying.value = [...retrying.value, message.name]
	try {
		await call('lms.lms.whatsapp.retry_message', { name: message.name })
		toast.success(
			__('Retry queued for {0}').format(message.member_name || message.member)
		)
		await messagesResource.fetch()
	} catch (error) {
		toast.error(
			(error as FrappeResourceError).message ||
				__('Could not retry the message')
		)
	} finally {
		retrying.value = retrying.value.filter((name) => name !== message.name)
	}
}

const send = async (close: () => void) => {
	if (!body.value.trim() || sending.value) return
	sending.value = true
	try {
		const result = (await call('lms.lms.whatsapp.send_notice', {
			course: props.course,
			body: body.value,
			include_link: includeLink.value ? 1 : 0,
		})) as { queued: number; skipped?: Record<string, number> }
		const skipped = skippedParts(result.skipped)
		toast.success(
			skipped.length
				? __('Queued a notice for {0} learners. Skipped: {1}.').format(
						result.queued,
						skipped.join(', ')
				  )
				: __('Queued a notice for {0} learners').format(result.queued)
		)
		close()
		open.value = false
	} catch (error) {
		toast.error(
			(error as FrappeResourceError).message || __('Could not send the notice')
		)
	} finally {
		sending.value = false
	}
}
</script>
