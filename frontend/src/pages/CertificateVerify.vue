<template>
	<div class="flex justify-center px-4 py-10">
		<div class="w-full max-w-2xl">
			<h1 class="text-xl-semibold text-ink-gray-9 mb-1">
				{{ __('Verify Certificate') }}
			</h1>
			<p class="text-sm text-ink-gray-6 mb-6">
				{{
					__(
						'Enter the verification code printed on the certificate to check it.'
					)
				}}
			</p>

			<form class="flex gap-2 items-end mb-6" @submit.prevent="check">
				<div class="flex-1">
					<label
						class="block text-xs text-ink-gray-6 mb-1"
						for="verification-code"
					>
						{{ __('Verification code') }}
					</label>
					<input
						id="verification-code"
						v-model="code"
						type="text"
						autocomplete="off"
						spellcheck="false"
						class="w-full border border-outline-gray-2 rounded-md px-3 py-2 font-mono text-sm focus:outline-none focus:border-outline-gray-3"
						:placeholder="__('Paste the code')"
					/>
				</div>
				<Button type="submit" :disabled="checking || !code.trim()">
					{{ checking ? __('Checking...') : __('Verify') }}
				</Button>
			</form>

			<div v-if="checking" class="text-sm text-ink-gray-6">
				{{ __('Checking the certificate...') }}
			</div>

			<div v-else-if="error" class="text-sm text-ink-gray-7">
				{{
					__('The certificate could not be checked. Please try again later.')
				}}
			</div>

			<div
				v-else-if="certificate"
				class="border border-outline-gray-2 rounded-6 bg-surface-base p-4"
			>
				<Badge
					class="mb-4"
					:theme="certificate.expired ? 'orange' : 'green'"
					variant="subtle"
					size="lg"
				>
					<template #prefix>
						<span
							:class="certificate.expired ? 'lucide-clock' : 'lucide-check'"
							class="size-3"
						/>
					</template>
					{{
						certificate.expired
							? __('This certificate has expired')
							: __('This certificate is valid')
					}}
				</Badge>
				<dl
					class="grid grid-cols-1 sm:grid-cols-[10rem_1fr] gap-x-4 gap-y-2 text-sm"
				>
					<dt class="text-ink-gray-6">{{ __('Awarded to') }}</dt>
					<dd class="text-ink-gray-9 font-medium">
						{{ certificate.learner }}
					</dd>
					<dt class="text-ink-gray-6">{{ __('Course') }}</dt>
					<dd class="text-ink-gray-9">{{ certificate.course }}</dd>
					<dt class="text-ink-gray-6">{{ __('Batch') }}</dt>
					<dd class="text-ink-gray-9">{{ certificate.batch }}</dd>
					<dt class="text-ink-gray-6">{{ __('Issued on') }}</dt>
					<dd class="text-ink-gray-9">
						{{ formatDate(certificate.issue_date) }}
					</dd>
					<template v-if="certificate.expiry_date">
						<dt class="text-ink-gray-6">{{ __('Expired on') }}</dt>
						<dd class="text-ink-gray-9">
							{{ formatDate(certificate.expiry_date) }}
						</dd>
					</template>
					<dt class="text-ink-gray-6">{{ __('Verification code') }}</dt>
					<dd class="text-ink-gray-9 font-mono">
						{{ certificate.verification_code }}
					</dd>
				</dl>
			</div>

			<div v-else-if="checked" class="text-sm text-ink-gray-7">
				{{
					__(
						'No certificate matches this verification code. Please check the code and try again.'
					)
				}}
			</div>
		</div>
	</div>
</template>
<script setup>
import { Badge, Button, call, usePageMeta } from 'frappe-ui'
import { ref } from 'vue'
import dayjs from '@/utils/dayjs'

const code = ref('')
const certificate = ref(null)
const checked = ref(false)
const checking = ref(false)
const error = ref(null)

// The code is the credential, and the answer is the whole of what a sponsor
// gets to know about the certificate. It is posted in the request body: it
// never travels in a URL, so it cannot end up in a proxy's access log, in the
// browser's history or in a link the sponsor copies and sends on.
async function check() {
	const entered = code.value.trim()
	if (!entered || checking.value) return

	checking.value = true
	checked.value = false
	certificate.value = null
	error.value = null
	try {
		const result = await call('lms.lms.api.verify_certificate', {
			code: entered,
		})
		certificate.value = result || null
	} catch (e) {
		error.value = e
	} finally {
		checked.value = true
		checking.value = false
	}
}

const formatDate = (value) => (value ? dayjs(value).format('DD MMM YYYY') : '')

usePageMeta(() => ({
	title: __('Verify Certificate'),
}))
</script>
