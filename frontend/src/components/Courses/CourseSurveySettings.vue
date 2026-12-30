<template>
	<div class="flex flex-col gap-3">
		<p class="text-p-sm text-ink-gray-6">
			{{
				__(
					'Learners answer once, after finishing the course. Answers are shown without names.'
				)
			}}
		</p>
		<div
			v-for="(row, index) in rows"
			:key="row.name ?? `new-${index}`"
			class="flex flex-wrap items-end gap-2"
			data-testid="survey-question"
		>
			<FormControl
				v-model="row.question"
				class="min-w-48 flex-1"
				:label="__('Question {0}').format(index + 1)"
			/>
			<FormControl
				v-model="row.kind"
				type="select"
				class="w-36"
				:label="__('Answer')"
				:options="kinds"
			/>
			<Button
				variant="ghost"
				:label="__('Remove')"
				@click="rows.splice(index, 1)"
			/>
		</div>
		<div class="flex gap-2">
			<Button
				variant="subtle"
				@click="rows.push({ question: '', kind: 'Rating' })"
			>
				{{ __('Add question') }}
			</Button>
			<Button variant="solid" :loading="saving" @click="save">
				{{ __('Save survey') }}
			</Button>
		</div>

		<div v-if="results?.responses" class="mt-2 border-t pt-3">
			<p class="text-p-sm-medium text-ink-gray-8">
				{{ __('{0} responses').format(results.responses) }}
			</p>
			<div v-for="row in results.questions" :key="row.question" class="mt-2">
				<p class="text-p-base text-ink-gray-8">{{ row.question }}</p>
				<p class="text-p-sm text-ink-gray-6">{{ resultSummary(row) }}</p>
				<ul v-if="row.comments?.length" class="mt-1 list-disc ps-5 text-p-sm">
					<li v-for="(comment, i) in row.comments" :key="i">{{ comment }}</li>
				</ul>
			</div>
		</div>
	</div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Button, call, FormControl, toast } from 'frappe-ui'
import { resultSummary } from '@/utils/survey'
import type { SurveyQuestion, SurveyResult } from '@/utils/survey'
import { resourceErrorMessage } from '@/utils/resource'

const props = defineProps<{ course: string }>()

const kinds = [
	{ label: __('Rating 1 to 5'), value: 'Rating' },
	{ label: __('Yes or No'), value: 'Yes or No' },
	{ label: __('Text'), value: 'Text' },
]
const rows = ref<SurveyQuestion[]>([])
const results = ref<{ responses: number; questions: SurveyResult[] } | null>(
	null
)
const saving = ref(false)

const load = async () => {
	try {
		const survey = await call('lms.lms.surveys.get_survey', {
			course: props.course,
		})
		rows.value = survey.questions ?? []
		results.value = await call('lms.lms.surveys.get_survey_results', {
			course: props.course,
		})
	} catch (error) {
		toast.error(resourceErrorMessage(error))
	}
}

const save = async () => {
	saving.value = true
	try {
		rows.value = await call('lms.lms.surveys.set_survey_questions', {
			course: props.course,
			questions: rows.value,
		})
		toast.success(__('Survey saved'))
	} catch (error) {
		toast.error(resourceErrorMessage(error))
	} finally {
		saving.value = false
	}
}

onMounted(load)
</script>
