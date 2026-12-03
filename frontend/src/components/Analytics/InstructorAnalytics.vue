<template>
	<SkeletonLoader
		v-if="overview.loading && !overview.data"
		variant="list"
		:count="6"
	/>

	<LoadError
		v-else-if="loadError"
		:error="loadError"
		@retry="overview.reload()"
	/>

	<CourseMetricsTable
		v-else-if="courses.length"
		:courses="courses"
		exportable
	/>

	<p v-else class="text-p-base text-ink-gray-6">
		{{ __('You are not an instructor on any course yet.') }}
	</p>
</template>
<script setup lang="ts">
import { createResource } from 'frappe-ui'
import { computed } from 'vue'
import CourseMetricsTable from '@/components/Analytics/CourseMetricsTable.vue'
import LoadError from '@/components/LoadError.vue'
import SkeletonLoader from '@/components/SkeletonLoader.vue'
import { firstLoadError } from '@/utils/loadError'
import type { CourseMetrics, InstructorOverview } from '@/types/analytics'

const overview = createResource({
	url: 'lms.lms.api_analytics.get_instructor_overview',
	auto: true,
})

const courses = computed<CourseMetrics[]>(
	() => (overview.data as InstructorOverview | null)?.courses ?? []
)

const loadError = computed(() => firstLoadError(overview))
</script>
