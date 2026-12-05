<template>
	<div class="flex justify-center px-4 py-10">
		<div class="w-full max-w-2xl">
			<h1 class="text-xl-semibold text-ink-gray-9 mb-1">
				{{ __('Verify Certificate') }}
			</h1>
			<p class="text-sm text-ink-gray-6 mb-6">
				{{
					__('Check a certificate with the verification code printed on it.')
				}}
			</p>

			<div v-if="certificate.loading" class="text-sm text-ink-gray-6">
				{{ __('Checking the certificate...') }}
			</div>

			<div v-else-if="certificate.error" class="text-sm text-ink-gray-7">
				{{
					__('The certificate could not be checked. Please try again later.')
				}}
			</div>

			<div
				v-else-if="certificate.data"
				class="border border-outline-gray-2 rounded-6 bg-surface-base p-4"
			>
				<Badge class="mb-4" theme="green" variant="subtle" size="lg">
					<template #prefix>
						<span class="lucide-check size-3" />
					</template>
					{{ __('This certificate is valid') }}
				</Badge>
				<dl
					class="grid grid-cols-1 sm:grid-cols-[10rem_1fr] gap-x-4 gap-y-2 text-sm"
				>
					<dt class="text-ink-gray-6">{{ __('Awarded to') }}</dt>
					<dd class="text-ink-gray-9 font-medium">
						{{ certificate.data.learner }}
					</dd>
					<dt class="text-ink-gray-6">{{ __('Course') }}</dt>
					<dd class="text-ink-gray-9">{{ certificate.data.course }}</dd>
					<dt class="text-ink-gray-6">{{ __('Batch') }}</dt>
					<dd class="text-ink-gray-9">{{ certificate.data.batch }}</dd>
					<dt class="text-ink-gray-6">{{ __('Issued on') }}</dt>
					<dd class="text-ink-gray-9">
						{{ formatDate(certificate.data.issue_date) }}
					</dd>
					<dt class="text-ink-gray-6">{{ __('Verification code') }}</dt>
					<dd class="text-ink-gray-9 font-mono">
						{{ certificate.data.verification_code }}
					</dd>
				</dl>
			</div>

			<div v-else class="text-sm text-ink-gray-7">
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
import { Badge, createResource, usePageMeta } from 'frappe-ui'
import dayjs from '@/utils/dayjs'

const props = defineProps({
	code: {
		type: String,
		required: true,
	},
})

// A read, not a write: the code is the credential, and the answer is the whole
// of what a sponsor gets to know about the certificate.
const certificate = createResource({
	url: 'lms.lms.api.verify_certificate',
	params: {
		code: props.code,
	},
	auto: true,
})

const formatDate = (value) => (value ? dayjs(value).format('DD MMM YYYY') : '')

usePageMeta(() => ({
	title: __('Verify Certificate'),
}))
</script>
