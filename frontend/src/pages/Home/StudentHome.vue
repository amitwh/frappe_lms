<template>
	<div>
		<div class="mt-10 space-y-10">
			<ContinueLearning />
			<UpcomingEvaluations :forHome="true" />
			<div v-if="myLiveClasses.data?.length">
				<SectionHeader :title="__('Upcoming Live Classes')" />
				<div class="grid grid-cols-1 md:grid-cols-4 gap-5">
					<div
						v-for="cls in myLiveClasses.data"
						:key="cls.name"
						class="flex h-full flex-col rounded-5 border bg-surface-elevation-1 p-4 transition-colors hover:border-outline-gray-3"
					>
						<div class="font-semibold text-ink-gray-9 leading-5 mb-1">
							{{ cls.title }}
						</div>
						<div class="text-p-sm leading-5 text-ink-gray-7 mb-4">
							{{ cls.description }}
						</div>
						<LiveClassCard
							:cls="cls"
							class="space-y-4"
							ended-class="text-ink-amber-2"
						/>
					</div>
				</div>
			</div>
		</div>

		<div v-if="myCourses.data?.length" class="mt-10">
			<SectionHeader
				:title="
					myCourses.data[0].membership
						? __('My Courses')
						: __('Our Popular Courses')
				"
				:to="{ name: 'Courses' }"
			/>
			<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
				<CourseCard
					v-for="course in myCourses.data"
					:key="course.name"
					:course="course"
					:to="{ name: 'CourseDetail', params: { courseName: course.name } }"
				/>
			</div>
		</div>

		<div v-if="myBatches.data?.length" class="mt-10">
			<SectionHeader
				:title="
					myBatches.data?.[0].is_student
						? __('My Batches')
						: __('Our Upcoming Batches')
				"
				:to="{ name: 'Batches' }"
			/>
			<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
				<BatchCard
					v-for="batch in myBatches.data"
					:key="batch.name"
					:batch="batch"
					:to="{ name: 'BatchDetail', params: { batchName: batch.name } }"
				/>
			</div>
		</div>
	</div>
</template>
<script setup lang="ts">
import { inject } from 'vue'
import { createResource } from 'frappe-ui'
import CourseCard from '@/components/CourseCard.vue'
import BatchCard from '@/pages/Batches/components/BatchCard.vue'
import UpcomingEvaluations from '@/components/UpcomingEvaluations.vue'
import ContinueLearning from '@/components/ContinueLearning.vue'
import LiveClassCard from '@/pages/Home/LiveClassCard.vue'
import SectionHeader from '@/components/SectionHeader.vue'

const user = inject<any>('$user')

const props = defineProps<{
	myLiveClasses: any
}>()

const myCourses = createResource({
	url: 'lms.lms.api.get_my_courses',
	auto: true,
})

const myBatches = createResource({
	url: 'lms.lms.api.get_my_batches',
	auto: true,
})
</script>
