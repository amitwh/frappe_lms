<template>
	<div class="space-y-2">
		<Button
			variant="outline"
			size="sm"
			:loading="report.loading"
			@click="report.submit({ submission })"
		>
			{{ __('Check similarity') }}
		</Button>
		<div v-if="report.data" class="text-p-sm text-ink-gray-7" role="status">
			<p v-if="report.data.too_short">
				{{ __('This answer is too short to compare.') }}
			</p>
			<p v-else-if="!report.data.matches.length">
				{{
					__('Nothing notable shared with {0} other submissions.').format(
						report.data.compared
					)
				}}
			</p>
			<ul v-else class="space-y-1">
				<li v-for="(match, index) in report.data.matches" :key="index">
					{{ describe(match.percent) }}
					<Button
						v-if="match.submission"
						variant="ghost"
						size="sm"
						:route="{
							name: 'AssignmentSubmission',
							params: {
								assignmentID: assignment,
								submissionName: match.submission,
							},
						}"
					>
						{{ match.member_name }}
					</Button>
					<span v-else>{{ __('another learner') }}</span>
				</li>
			</ul>
			<p class="mt-1 text-ink-gray-5">
				{{
					report.data.method === 'text'
						? __('Runs of five words are compared. Read both before deciding.')
						: __(
								'Only identical files and links match. Their contents are not read.'
						  )
				}}
			</p>
		</div>
	</div>
</template>

<script setup lang="ts">
import { Button, createResource, toast } from 'frappe-ui'

const props = defineProps<{ submission: string; assignment: string }>()

const report = createResource({
	url: 'lms.lms.similarity.check_similarity',
	onError: (error: { messages?: string[]; message?: string }) =>
		toast.error(error.messages?.[0] || error.message || ''),
})

const describe = (percent: number) =>
	report.data.method === 'text'
		? __('{0}% also appears in the work of').format(percent)
		: __('Identical to the work of')
</script>
