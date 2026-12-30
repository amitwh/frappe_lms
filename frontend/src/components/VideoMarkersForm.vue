<template>
	<div class="mt-3 flex flex-col gap-3 border-t border-outline-gray-2 pt-3">
		<section
			v-for="list in lists"
			:key="list.kind"
			class="flex flex-col gap-2"
			:data-testid="`${list.kind}-rows`"
		>
			<p class="text-p-sm-medium text-ink-gray-8">{{ list.heading }}</p>
			<div
				v-for="(row, index) in list.rows"
				:key="index"
				class="flex flex-wrap items-end gap-2"
			>
				<FormControl
					class="w-24"
					type="text"
					:label="__('Time')"
					:modelValue="row.text"
					placeholder="2:15"
					@update:modelValue="(value: string) => setTime(row, value)"
					@keydown.stop
				/>
				<Link
					v-if="list.kind === 'quiz'"
					class="min-w-40 flex-1"
					doctype="LMS Quiz"
					:label="__('Quiz')"
					:modelValue="row.name"
					@update:modelValue="(value: string) => setName(row, value)"
				/>
				<FormControl
					v-else
					class="min-w-40 flex-1"
					type="text"
					:label="__('Chapter title')"
					:modelValue="row.name"
					@update:modelValue="(value: string) => setName(row, value)"
					@keydown.stop
				/>
				<Button
					variant="ghost"
					:label="__('Remove')"
					@click="remove(list.rows, index)"
				/>
				<p
					v-if="row.text && parseTime(row.text) === null"
					class="w-full text-p-sm text-ink-red-7"
					role="alert"
				>
					{{ __('Write the time as seconds, m:ss or h:mm:ss.') }}
				</p>
			</div>
			<Button class="self-start" variant="subtle" @click="add(list.rows)">
				{{ list.add }}
			</Button>
		</section>
	</div>
</template>

<script setup lang="ts">
import { computed, reactive } from 'vue'
import { Button, FormControl } from 'frappe-ui'
import Link from '@/components/Controls/Link.vue'
import {
	clock,
	parseTime,
	type Chapter,
	type TimedQuiz,
} from '@/utils/videoMarkers'

type Row = { text: string; name: string }

const props = defineProps<{
	chapters?: Chapter[]
	quizzes?: TimedQuiz[]
	onChange: (value: { chapters: Chapter[]; quizzes: TimedQuiz[] }) => void
}>()

const toRows = (items: { time: number }[] | undefined, key: string): Row[] =>
	(items ?? []).map((item) => ({
		text: clock(item.time),
		name: String((item as unknown as Record<string, unknown>)[key] ?? ''),
	}))

const chapterRows = reactive<Row[]>(toRows(props.chapters, 'title'))
const quizRows = reactive<Row[]>(toRows(props.quizzes, 'quiz'))

const lists = computed(() => [
	{
		kind: 'chapter',
		heading: __('Chapters'),
		add: __('Add chapter'),
		rows: chapterRows,
	},
	{
		kind: 'quiz',
		heading: __('Quizzes during the video'),
		add: __('Add quiz'),
		rows: quizRows,
	},
])

// Only rows with a readable time and a name reach the lesson; the rest stay on
// screen until they are finished.
const complete = <K extends string>(rows: Row[], key: K) =>
	rows.flatMap((row) => {
		const time = parseTime(row.text)
		return time === null || !row.name.trim()
			? []
			: [
					{ time, [key]: row.name.trim() } as { time: number } & Record<
						K,
						string
					>,
			  ]
	})

const changed = () =>
	props.onChange({
		chapters: complete(chapterRows, 'title'),
		quizzes: complete(quizRows, 'quiz'),
	})

const setTime = (row: Row, value: string) => {
	row.text = value
	changed()
}

const setName = (row: Row, value: string) => {
	row.name = value ?? ''
	changed()
}

const add = (rows: Row[]) => rows.push({ text: '', name: '' })

const remove = (rows: Row[], index: number) => {
	rows.splice(index, 1)
	changed()
}
</script>
