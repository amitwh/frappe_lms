<template>
	<section
		data-testid="lesson-complete-card"
		class="flex flex-col gap-4 rounded-5 border border-outline-gray-2 bg-surface-gray-1 p-4 sm:flex-row sm:items-center sm:justify-between"
		:aria-label="__('Lesson complete')"
	>
		<div class="flex items-center gap-3">
			<div class="relative grid size-16 shrink-0 place-items-center">
				<svg
					viewBox="0 0 64 64"
					class="size-16"
					role="img"
					:aria-label="progressLabel"
				>
					<circle
						data-testid="progress-ring-track"
						cx="32"
						cy="32"
						:r="radius"
						fill="none"
						stroke-width="6"
						class="stroke-current text-ink-gray-2"
					/>
					<circle
						data-testid="progress-ring-arc"
						cx="32"
						cy="32"
						:r="radius"
						fill="none"
						stroke-width="6"
						stroke-linecap="round"
						class="stroke-current text-ink-green-8"
						:stroke-dasharray="circumference"
						:stroke-dashoffset="offset"
						transform="rotate(-90 32 32)"
					/>
				</svg>
				<span
					data-testid="progress-ring-label"
					class="absolute text-xs font-medium tabular-nums text-ink-gray-7"
				>
					{{ percent }}%
				</span>
			</div>
			<div class="min-w-0">
				<div class="text-lg-semibold text-ink-gray-9">
					{{ __('Lesson complete') }}
				</div>
				<div class="text-p-sm text-ink-gray-6">
					{{ __('{0}% of the course is done').format(percent) }}
				</div>
			</div>
		</div>
		<div class="flex flex-wrap items-center gap-2">
			<Button v-if="nextLesson" variant="solid" @click="emit('next')">
				<template #suffix>
					<span class="lucide-chevron-right size-4 rtl:rotate-180" />
				</template>
				<span>{{ __('Next lesson') }}</span>
			</Button>
			<Button v-else :route="{ name: 'CourseDetail', params: { courseName } }">
				{{ __('Back to Course') }}
			</Button>
			<Button
				v-if="certificateReady"
				variant="subtle"
				@click="emit('certificate')"
			>
				<template #prefix>
					<span class="lucide-graduation-cap size-4" />
				</template>
				<span>{{ __('View Certificate') }}</span>
			</Button>
		</div>
	</section>
</template>
<script setup lang="ts">
import { computed } from 'vue'
import { Button } from 'frappe-ui'

const props = defineProps<{
	/** Course progress in percent; may arrive fractional (e.g. 33.33). */
	progress: number
	/** The membership holds an issued or purchased certificate. */
	certificateReady: boolean
	/** Where the next lesson lives; null when this was the last lesson. */
	nextLesson: { chapterNumber: number; lessonNumber: number } | null
	courseName: string
}>()

const emit = defineEmits<{
	/** The learner clicked Next lesson; the page knows where that leads. */
	next: []
	/** The learner clicked the certificate prompt; the page downloads it. */
	certificate: []
}>()

// A lesson can complete with a fractional progress (e.g. 33.33), so the ring
// and its label read the integer the rest of the lesson page also shows.
const percent = computed(() => Math.min(Math.ceil(props.progress), 100))

// The ring is an SVG circle whose drawn share of the circumference is the
// course progress; no chart library for one arc.
const radius = 26
const circumference = 2 * Math.PI * radius
const offset = computed(() => circumference * (1 - percent.value / 100))

const progressLabel = computed(() => __('{0}% completed').format(percent.value))
</script>
