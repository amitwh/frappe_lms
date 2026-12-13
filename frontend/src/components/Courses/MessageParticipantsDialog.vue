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
				<FormControl
					v-model="body"
					type="textarea"
					:label="__('Message')"
					:rows="5"
					:maxlength="1000"
					:required="true"
				/>
				<FormControl
					v-model="includeLink"
					type="checkbox"
					:label="__('Include a link to the course')"
				/>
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
import { computed, ref, watch } from 'vue'
import {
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
const preview = ref<{
	recipients: number
	skipped: Record<string, number>
	channel_enabled: boolean
} | null>(null)

const skippedText = computed(() => {
	const skipped = preview.value?.skipped ?? {}
	const parts = Object.entries(skipped).map(
		([reason, count]) => `${count} ${reason}`
	)
	return parts.length ? __('Skipped: {0}').format(parts.join(', ')) : ''
})

const previewResource = createResource({
	url: 'lms.lms.whatsapp.preview_notice',
	method: 'POST',
	makeParams: () => ({ course: props.course }),
	onSuccess(data: typeof preview.value) {
		preview.value = data
	},
})

watch(open, (isOpen) => {
	if (!isOpen) return
	body.value = ''
	includeLink.value = true
	preview.value = null
	previewResource.fetch()
})

const send = async (close: () => void) => {
	if (!body.value.trim() || sending.value) return
	sending.value = true
	try {
		const result = await call('lms.lms.whatsapp.send_notice', {
			course: props.course,
			body: body.value,
			include_link: includeLink.value ? 1 : 0,
		})
		toast.success(__('Queued a notice for {0} learners').format(result.queued))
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
