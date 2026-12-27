<template>
	<div v-if="rows.length">
		<SectionHeader :title="__('Continue learning')" />
		<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
			<button
				v-for="row in rows"
				:key="row.course"
				type="button"
				class="flex h-full flex-col border rounded-5 hover:border-outline-gray-3 p-4 text-start bg-surface-elevation-1 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-5"
				@click="open(row)"
			>
				<img
					v-if="row.course_image"
					:src="safeUrl(row.course_image)"
					alt=""
					class="w-full h-24 object-cover rounded-4"
				/>
				<div
					v-else
					class="w-full h-24 rounded-4 bg-surface-gray-2 flex items-center justify-center"
				>
					<span
						class="lucide-book-open size-5 text-ink-gray-5"
						aria-hidden="true"
					/>
				</div>
				<div
					class="font-semibold text-ink-gray-9 leading-5 my-2 line-clamp-2 min-h-10"
				>
					{{ row.title }}
				</div>
				<ProgressBar :progress="row.progress" :label="__('Course progress')" />
				<div class="flex items-center justify-between mt-2 gap-x-2">
					<span class="text-p-sm text-ink-gray-7 whitespace-nowrap">
						{{ __('{0}% completed').format(Math.ceil(row.progress)) }}
					</span>
					<span
						class="flex items-center gap-x-1 text-p-sm text-ink-gray-9 font-medium whitespace-nowrap"
					>
						<span class="lucide-play size-4" aria-hidden="true" />
						<span>
							{{ row.current_lesson ? __('Resume') : __('Start') }}
						</span>
					</span>
				</div>
			</button>
		</div>
	</div>
</template>
<script setup lang="ts">
import { computed } from 'vue'
import { createResource } from 'frappe-ui'
import { useRouter } from 'vue-router'
import { safeUrl } from '@/utils/safeUrl'
import ProgressBar from '@/components/ProgressBar.vue'
import SectionHeader from '@/components/SectionHeader.vue'
import type { Resource } from '@/types'

type ContinueLearningRow = {
	course: string
	title: string
	course_image: string | null
	progress: number
	current_lesson: string | null
}

const router = useRouter()

const continueLearning = createResource({
	url: 'lms.lms.api.get_continue_learning',
	auto: true,
}) as Resource<ContinueLearningRow[] | null>

// The API promises four rows; the slice keeps a stray fifth from growing the grid.
const rows = computed<ContinueLearningRow[]>(() =>
	(continueLearning.data || []).slice(0, 4)
)

const open = (row: ContinueLearningRow) => {
	const [chapterNumber, lessonNumber] = (row.current_lesson || '').split('-')
	if (chapterNumber && lessonNumber) {
		router.push({
			name: 'Lesson',
			params: {
				courseName: row.course,
				chapterNumber,
				lessonNumber,
			},
		})
		return
	}
	router.push({ name: 'CourseDetail', params: { courseName: row.course } })
}
</script>
