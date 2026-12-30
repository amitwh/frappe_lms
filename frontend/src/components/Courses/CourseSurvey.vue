<template>
	<div v-if="survey?.can_answer && survey.questions.length" class="space-y-2">
		<Button variant="subtle" size="md" class="w-full" @click="open = true">
			<template #prefix>
				<span class="lucide-message-square-text size-4" />
			</template>
			{{ __('Give feedback') }}
		</Button>
		<Dialog v-model:open="open" :title="__('Course feedback')" size="lg">
			<div class="flex flex-col gap-5">
				<fieldset v-for="item in survey.questions" :key="item.name">
					<legend class="text-p-base font-medium text-ink-gray-8">
						{{ item.question }}
					</legend>
					<div v-if="item.kind === 'Rating'" class="mt-2 flex gap-2">
						<Button
							v-for="value in 5"
							:key="value"
							:variant="answers[item.name] === value ? 'solid' : 'subtle'"
							class="!size-11"
							:aria-pressed="answers[item.name] === value"
							:aria-label="__('{0} out of 5').format(value)"
							@click="answers[item.name] = value"
						>
							{{ value }}
						</Button>
					</div>
					<div v-else-if="item.kind === 'Yes or No'" class="mt-2 flex gap-2">
						<Button
							v-for="value in ['Yes', 'No']"
							:key="value"
							:variant="answers[item.name] === value ? 'solid' : 'subtle'"
							class="!h-11"
							:aria-pressed="answers[item.name] === value"
							@click="answers[item.name] = value"
						>
							{{ value === 'Yes' ? __('Yes') : __('No') }}
						</Button>
					</div>
					<FormControl
						v-else
						type="textarea"
						class="mt-2"
						:aria-label="item.question"
						:modelValue="(answers[item.name] as string) ?? ''"
						@update:modelValue="(value: string) => (answers[item.name] = value)"
					/>
				</fieldset>
			</div>
			<template #actions>
				<Button
					variant="solid"
					:loading="sending"
					:disabled="!Object.keys(answers).length"
					@click="send"
				>
					{{ __('Send feedback') }}
				</Button>
			</template>
		</Dialog>
	</div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { Button, call, Dialog, FormControl, toast } from 'frappe-ui'
import type { Survey } from '@/utils/survey'
import { resourceErrorMessage } from '@/utils/resource'

const props = defineProps<{ course: string }>()

const survey = ref<Survey | null>(null)
const open = ref(false)
const sending = ref(false)
const answers = reactive<Record<string, number | string>>({})

onMounted(async () => {
	// A course with no survey, or no connection, simply offers nothing.
	survey.value = await call('lms.lms.surveys.get_survey', {
		course: props.course,
	}).catch(() => null)
})

const send = async () => {
	sending.value = true
	try {
		await call('lms.lms.surveys.submit_survey', {
			course: props.course,
			answers,
		})
		toast.success(__('Thank you for your feedback'))
		open.value = false
		if (survey.value) survey.value.can_answer = false
	} catch (error) {
		toast.error(resourceErrorMessage(error))
	} finally {
		sending.value = false
	}
}
</script>
