<template>
	<div class="mx-auto max-w-3xl p-5">
		<div class="flex items-center justify-between gap-3 print:hidden">
			<h1 class="text-2xl-semibold text-ink-gray-9">
				{{ __('Training record') }}
			</h1>
			<Button variant="solid" :disabled="!record.data" @click="print">
				<template #prefix>
					<span class="lucide-printer size-4" />
				</template>
				{{ __('Print or save as PDF') }}
			</Button>
		</div>

		<p v-if="record.error" class="mt-6 text-p-base text-ink-red-7" role="alert">
			{{ __('This record could not be loaded.') }}
		</p>
		<LoadingIndicator v-else-if="!record.data" class="mx-auto mt-10 size-5" />

		<article v-else class="mt-6 text-ink-gray-8" data-testid="training-record">
			<header>
				<p class="hidden text-xl-semibold print:block">
					{{ __('Training record') }}
				</p>
				<p class="text-lg-medium text-ink-gray-9">
					{{ record.data.full_name }}
				</p>
				<p class="text-p-sm text-ink-gray-6">{{ record.data.email }}</p>
				<p class="mt-2 text-p-sm">
					{{
						__(
							'{0} of {1} courses completed · {2} of video watched · {3} valid certificates'
						).format(
							record.data.totals.completed,
							record.data.totals.courses,
							duration(record.data.totals.video_seconds),
							record.data.totals.valid_certificates
						)
					}}
				</p>
			</header>

			<h2 class="mt-6 text-lg-semibold text-ink-gray-9">{{ __('Courses') }}</h2>
			<p v-if="!record.data.courses.length" class="mt-2 text-p-sm">
				{{ __('No courses yet.') }}
			</p>
			<table v-else class="mt-2 w-full text-start text-p-sm">
				<thead class="text-ink-gray-6">
					<tr class="border-b">
						<th class="py-2 text-start font-medium">{{ __('Course') }}</th>
						<th class="py-2 text-start font-medium">{{ __('Enrolled') }}</th>
						<th class="py-2 text-start font-medium">{{ __('Completed') }}</th>
						<th class="py-2 text-start font-medium">{{ __('Quiz scores') }}</th>
					</tr>
				</thead>
				<tbody>
					<tr
						v-for="row in record.data.courses"
						:key="row.course"
						class="break-inside-avoid border-b align-top"
					>
						<td class="py-2 pe-2">
							{{ row.title }}
							<span v-if="row.version" class="text-ink-gray-6">
								{{ __('(version {0})').format(row.version) }}
							</span>
						</td>
						<td class="py-2 pe-2 tabular-nums">{{ date(row.enrolled_on) }}</td>
						<td class="py-2 pe-2 tabular-nums">
							{{
								row.completed_on ? date(row.completed_on) : `${row.progress}%`
							}}
						</td>
						<td class="py-2">
							<p v-for="quiz in row.quizzes" :key="quiz.title">
								{{ quiz.title }}: {{ quiz.percentage }}%
							</p>
							<span v-if="!row.quizzes.length">–</span>
						</td>
					</tr>
				</tbody>
			</table>

			<template v-if="record.data.signoffs?.length">
				<h2 class="mt-6 text-lg-semibold text-ink-gray-9">
					{{ __('Practical assessments') }}
				</h2>
				<ul class="mt-2 text-p-sm">
					<li
						v-for="(item, index) in record.data.signoffs"
						:key="index"
						class="break-inside-avoid border-b py-2"
					>
						<p class="flex flex-wrap justify-between gap-2">
							<span>{{ item.course }}</span>
							<span class="tabular-nums">
								{{ __(item.result) }}, {{ date(item.assessed_on) }},
								{{ item.assessor }}
							</span>
						</p>
						<ul class="mt-1 ps-3 text-ink-gray-6">
							<li v-for="(task, i) in item.tasks" :key="i">
								{{ task.done ? '✓' : '✗' }} {{ task.task }}
							</li>
						</ul>
						<p v-if="item.note" class="mt-1 text-ink-gray-6">{{ item.note }}</p>
					</li>
				</ul>
			</template>

			<h2 class="mt-6 text-lg-semibold text-ink-gray-9">
				{{ __('Certificates') }}
			</h2>
			<p v-if="!record.data.certificates.length" class="mt-2 text-p-sm">
				{{ __('No certificates yet.') }}
			</p>
			<ul v-else class="mt-2 text-p-sm">
				<li
					v-for="item in record.data.certificates"
					:key="item.name"
					class="flex flex-wrap justify-between gap-2 border-b py-2"
				>
					<span>{{ item.title }}</span>
					<span
						class="tabular-nums"
						:class="{ 'text-ink-red-7': item.expired }"
					>
						{{ validity(item) }}
					</span>
				</li>
			</ul>
		</article>
	</div>
</template>

<script setup lang="ts">
import {
	Button,
	createResource,
	LoadingIndicator,
	usePageMeta,
} from 'frappe-ui'
import { formatDate, formatSpan } from '@/utils/recordFormat'

const props = defineProps<{ member?: string }>()

const record = createResource({
	url: 'lms.lms.training_record.get_training_record',
	params: props.member ? { member: props.member } : {},
	auto: true,
})

const date = (value: string | null) => formatDate(value)
const duration = (seconds: number) => formatSpan(seconds)

const validity = (item: {
	issued_on: string | null
	expires_on: string | null
	expired: boolean
}) => {
	const issued = __('Issued {0}').format(date(item.issued_on))
	if (!item.expires_on) return issued
	const line = item.expired ? __('expired {0}') : __('valid to {0}')
	return `${issued}, ${line.format(date(item.expires_on))}`
}

const print = () => window.print()

usePageMeta(() => ({ title: __('Training record') }))
</script>
