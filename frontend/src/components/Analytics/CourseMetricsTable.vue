<template>
	<div class="relative overflow-x-auto rounded-5 border">
		<table class="w-full text-p-base">
			<thead>
				<tr class="border-b border-outline-gray-1 text-ink-gray-6">
					<th scope="col" class="px-4 py-2.5 text-start">
						{{ __('Course') }}
					</th>
					<th scope="col" class="px-4 py-2.5 text-end">
						{{ __('Enrollments') }}
					</th>
					<th scope="col" class="px-4 py-2.5 text-end">
						{{ __('Completions') }}
					</th>
					<th scope="col" class="px-4 py-2.5 text-end">
						{{ __('Completion rate') }}
					</th>
					<th scope="col" class="px-4 py-2.5 text-end">
						{{ __('Average progress') }}
					</th>
					<th v-if="exportable" scope="col" class="px-4 py-2.5">
						<span class="sr-only">{{ __('Actions') }}</span>
					</th>
				</tr>
			</thead>
			<tbody class="text-ink-gray-9 tabular-nums">
				<tr
					v-for="row in courses"
					:key="row.course"
					data-testid="course-metrics-row"
					class="border-b border-outline-gray-1 last:border-b-0"
				>
					<td class="px-4 py-2.5">
						<RouterLink
							:to="{
								name: 'CourseDetail',
								params: { courseName: row.course },
							}"
							class="hover:underline"
						>
							{{ row.title }}
						</RouterLink>
					</td>
					<td class="px-4 py-2.5 text-end">
						{{ formatCount(row.enrollments) }}
					</td>
					<td class="px-4 py-2.5 text-end">
						{{ formatCount(row.completions) }}
					</td>
					<td class="px-4 py-2.5 text-end">
						{{ formatPercent(row.completion_rate) }}
					</td>
					<td class="px-4 py-2.5 text-end">
						{{ formatPercent(row.average_progress) }}
					</td>
					<td v-if="exportable" class="px-4 py-2.5 text-end">
						<Button
							data-testid="export-course"
							:label="__('Export')"
							:loading="exporting === row.course"
							:disabled="exporting !== null"
							@click="exportReport(row.course)"
						/>
					</td>
				</tr>
			</tbody>
		</table>
	</div>
</template>
<script setup lang="ts">
import { Button, toast } from 'frappe-ui'
import { ref } from 'vue'
import { RouterLink } from 'vue-router'
import { formatCount, formatPercent } from '@/utils/analytics'
import { downloadCourseReport } from '@/utils/dashboard/export'
import type { CourseMetrics } from '@/types/analytics'

defineProps<{
	courses: CourseMetrics[]
	// Only a course's instructors and Moderators may download its report.
	exportable: boolean
}>()

// The course whose report is being built: one download at a time.
const exporting = ref<string | null>(null)

const exportReport = async (course: string): Promise<void> => {
	exporting.value = course
	try {
		await downloadCourseReport(course)
	} catch (error) {
		toast.error(__('Could not export the course report'), {
			description: (error as Error).message,
		})
	} finally {
		exporting.value = null
	}
}
</script>
