<template>
	<div class="protected-video-block">
		<ProtectedVideoPlayer
			ref="player"
			:asset="asset"
			:poster="poster"
			@time="onTime"
			@resume="onResume"
		/>

		<div v-if="active" class="not-prose mt-3" data-testid="timed-quiz">
			<p class="text-p-base font-medium text-ink-gray-8" role="status">
				{{ __('Answer this to carry on watching.') }}
			</p>
			<Quiz
				:key="active.quiz"
				:quizName="active.quiz"
				:inVideo="true"
				:backToVideo="resume"
			/>
		</div>

		<nav
			v-if="chapterList.length"
			class="not-prose mt-2 rounded-6 border border-outline-gray-2 p-1"
			:aria-label="__('Chapters')"
		>
			<button
				v-for="(chapter, index) in chapterList"
				:key="`${chapter.time}-${index}`"
				type="button"
				class="flex min-h-11 w-full items-center gap-3 rounded-5 px-2 text-start text-p-base hover:bg-surface-gray-2 sm:min-h-8"
				:class="
					index === current
						? 'bg-surface-gray-2 font-medium text-ink-gray-9'
						: 'text-ink-gray-7'
				"
				:aria-current="index === current ? 'true' : undefined"
				@click="player?.seek(chapter.time)"
			>
				<span class="w-14 shrink-0 tabular-nums text-ink-gray-6">
					{{ clock(chapter.time) }}
				</span>
				<span class="min-w-0 flex-1">{{ chapter.title }}</span>
			</button>
		</nav>
	</div>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import ProtectedVideoPlayer from '@/components/ProtectedVideoPlayer.vue'
import Quiz from '@/components/Quiz.vue'
import {
	clock,
	usableChapters,
	usableQuizzes,
	type Chapter,
	type TimedQuiz,
} from '@/utils/videoMarkers'

const props = defineProps<{
	asset: string
	poster?: string
	chapters?: Chapter[]
	quizzes?: TimedQuiz[]
}>()

type PlayerHandle = {
	seek: (seconds: number) => void
	play: () => void
	pause: () => void
}

const player = ref<PlayerHandle | null>(null)
const position = ref(0)
// Shallow: `done` compares these with the objects in the list.
const active = shallowRef<TimedQuiz | null>(null)
const done = new Set<TimedQuiz>()

const chapterList = computed(() => usableChapters(props.chapters))
const quizList = computed(() => usableQuizzes(props.quizzes))

const current = computed(() =>
	chapterList.value.reduce(
		(found, chapter, index) => (chapter.time <= position.value ? index : found),
		-1
	)
)

const onTime = (seconds: number) => {
	position.value = seconds
	active.value ??=
		quizList.value.find(
			(quiz) => !done.has(quiz) && seconds > 0 && seconds >= quiz.time
		) ?? null
	// Pressing play while a quiz waits stops the video again.
	if (!active.value) return
	player.value?.pause()
	if (document.fullscreenElement) document.exitFullscreen?.()
}

// Quizzes well behind where the learner stopped were met on an earlier visit.
// One they stopped at is asked again.
const onResume = (seconds: number) => {
	for (const quiz of quizList.value) if (quiz.time < seconds - 2) done.add(quiz)
}

const resume = () => {
	if (active.value) done.add(active.value)
	active.value = null
	player.value?.play()
}
</script>
