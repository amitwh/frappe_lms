<template>
	<div>
		<div class="mt-10 space-y-10">
			<div v-if="evals?.data?.length">
				<SectionHeader :title="__('Upcoming Evaluations')" />
				<div class="grid grid-cols-1 md:grid-cols-4 gap-5">
					<component
						:is="user.data?.username ? 'router-link' : 'div'"
						v-for="evaluation in evals?.data"
						:key="evaluation.name"
						:to="profileRoute(user.data?.username, 'ProfileEvaluationSchedule')"
						class="flex h-full flex-col rounded-5 border bg-surface-elevation-1 p-4 transition-colors hover:border-outline-gray-3"
						:class="user.data?.username ? 'cursor-pointer' : ''"
					>
						<div class="text-ink-gray-9 text-lg-semibold leading-5 mb-3">
							{{ evaluation.course_title }}
						</div>
						<div class="text-ink-gray-7">
							<div class="flex items-center mb-3">
								<span class="lucide-calendar size-4" />
								<span class="ms-2">
									{{ dayjs(evaluation.date).format('DD MMMM YYYY') }}
								</span>
							</div>
							<div class="flex items-center mb-3">
								<span class="lucide-clock size-4" />
								<span class="ms-2">
									{{ formatTime(evaluation.start_time) }}
								</span>
							</div>
							<div v-if="evaluation.timezone" class="flex items-center mb-3">
								<span class="lucide-globe size-4" />
								<span class="ms-2">
									{{ formatTimezone(evaluation.timezone, evaluation.date) }}
								</span>
							</div>
							<div class="flex items-center">
								<span class="lucide-graduation-cap size-4" />
								<span class="ms-2">
									{{ evaluation.member_name }}
								</span>
							</div>
						</div>
					</component>
				</div>
			</div>
			<div v-if="liveClasses?.data?.length">
				<SectionHeader :title="__('Upcoming Live Classes')" />
				<div class="grid grid-cols-1 md:grid-cols-4 gap-5">
					<div
						v-for="cls in liveClasses?.data"
						:key="cls.name"
						class="flex h-full flex-col rounded-5 border bg-surface-elevation-1 p-4 transition-colors hover:border-outline-gray-3"
					>
						<div class="text-ink-gray-9 text-lg-semibold leading-5 mb-1">
							{{ cls.title }}
						</div>
						<div class="text-ink-gray-7 leading-5 mb-4">
							{{ cls.description }}
						</div>
						<LiveClassCard
							:cls="cls"
							class="space-y-3"
							ended-class="text-ink-amber-5"
						/>
					</div>
				</div>
			</div>
		</div>

		<div v-if="createdCourses.data?.length" class="mt-10">
			<SectionHeader :title="__('Courses Created')" :to="{ name: 'Courses' }" />
			<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
				<CourseCard
					v-for="course in createdCourses.data"
					:key="course.name"
					:course="course"
					:to="{ name: 'CourseDetail', params: { courseName: course.name } }"
				/>
			</div>
		</div>

		<div v-if="createdBatches.data?.length" class="mt-10">
			<SectionHeader
				:title="__('Upcoming Batches')"
				:to="{ name: 'Batches' }"
			/>
			<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
				<BatchCard
					v-for="batch in createdBatches.data"
					:key="batch.name"
					:batch="batch"
					:to="{ name: 'BatchDetail', params: { batchName: batch.name } }"
				/>
			</div>
		</div>

		<div v-if="loading" class="flex items-center justify-center py-16">
			<LoadingIndicator class="size-5 text-ink-gray-6" />
		</div>
		<div
			v-else-if="showEmptyState"
			class="mt-10 sm:mt-16 flex flex-col items-center justify-center rounded-6 border border-dashed border-outline-gray-2 bg-surface-gray-1 px-6 py-12 text-center"
		>
			<div
				class="mb-4 flex size-14 items-center justify-center rounded-full bg-surface-gray-2"
			>
				<span
					class="lucide-graduation-cap size-7 text-ink-gray-6"
					aria-hidden="true"
				/>
			</div>
			<div class="text-lg-semibold text-ink-gray-9 mb-1.5">
				{{ __('No courses created') }}
			</div>
			<div class="text-p-sm leading-6 text-ink-gray-7 max-w-md">
				{{
					__(
						'There are no courses currently. Create your first course to get started!'
					)
				}}
			</div>
			<Button
				:route="{ name: 'NewCourse' }"
				class="mt-6"
				@click="setFormSource('admin_home')"
			>
				<template #prefix>
					<span class="lucide-plus size-4" aria-hidden="true" />
				</template>
				{{ __('New Course') }}
			</Button>
		</div>
	</div>
</template>
<script setup lang="ts">
import { Button, createResource, LoadingIndicator } from 'frappe-ui'
import { computed, inject } from 'vue'
import { formatTime } from '@/utils'
import { formatTimezone } from '@/utils/timezone'
import { profileRoute } from '@/utils/routes'
import CourseCard from '@/components/CourseCard.vue'
import { setFormSource } from '@/composables/formTracking'
import BatchCard from '@/pages/Batches/components/BatchCard.vue'
import LiveClassCard from '@/pages/Home/LiveClassCard.vue'
import SectionHeader from '@/components/SectionHeader.vue'

const user = inject<any>('$user')
const dayjs = inject<any>('$dayjs')

const props = defineProps<{
	liveClasses?: { data?: any[] }
	evals?: { data?: any[] }
}>()

const createdCourses = createResource({
	url: 'lms.lms.api.get_created_courses',
	auto: true,
})

const createdBatches = createResource({
	url: 'lms.lms.api.get_created_batches',
	auto: true,
})

const loading = computed(() =>
	Boolean(createdCourses.loading || createdBatches.loading)
)

const showEmptyState = computed(
	() =>
		!loading.value &&
		!createdCourses.data?.length &&
		!createdBatches.data?.length
)
</script>
