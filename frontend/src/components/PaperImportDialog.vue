<template>
	<Dialog
		v-model:open="show"
		:title="__('Import quiz paper')"
		:actions="dialogActions"
	>
		<template #default>
			<div class="space-y-4">
				<div>
					<Textarea
						v-model="paperText"
						:label="__('Question paper (Markdown)')"
						:placeholder="
							__(
								'Paste the question paper here, or pick a .md or .txt file below, and press Preview.'
							)
						"
						:rows="12"
					/>
					<div class="mt-2 flex items-center gap-2">
						<input
							ref="fileInput"
							data-testid="paper-file"
							type="file"
							accept=".md,.txt,.markdown,text/plain"
							class="hidden"
							@change="onFilePicked"
						/>
						<Button variant="outline" @click="fileInput?.click()">
							<template #prefix>
								<span class="lucide-file-up size-4" />
							</template>
							{{ __('Upload a .md or .txt file') }}
						</Button>
						<span v-if="fileName" class="text-p-sm text-ink-gray-6">
							{{ fileName }}
						</span>
					</div>
					<p
						v-if="tooLong"
						data-testid="paper-too-long"
						class="mt-2 text-p-sm text-ink-red-5"
					>
						{{ tooLongMessage }}
					</p>
					<p
						v-if="previewError"
						data-testid="paper-error"
						class="mt-2 flex items-start gap-1.5 text-p-sm text-ink-red-5"
					>
						<span class="lucide-circle-alert mt-[2px] size-4 shrink-0" />
						<span>{{ previewError }}</span>
					</p>
				</div>

				<template v-if="preview">
					<div class="rounded-lg bg-surface-gray-2 p-3">
						<p class="text-p-base font-medium text-ink-gray-8">
							{{ preview.title || __('Untitled paper') }}
						</p>
						<p
							v-if="preview.passing_percentage !== null"
							class="text-p-sm text-ink-gray-6"
						>
							{{ __('Passing: {0}%').format(preview.passing_percentage) }}
						</p>
					</div>

					<ol class="space-y-3">
						<li
							v-for="(question, index) in preview.questions"
							:key="index"
							data-testid="paper-question"
							class="rounded-lg border border-outline-gray-2 p-3"
						>
							<div class="mb-2 flex items-center gap-2">
								<Badge theme="gray" variant="subtle">
									<template #prefix>
										<span
											:class="[questionTypeMeta(question).icon, 'size-3']"
											aria-hidden="true"
										/>
									</template>
									{{ questionTypeMeta(question).label }}
								</Badge>
								<Badge theme="gray" variant="subtle">
									{{ marksLabel(question.marks) }}
								</Badge>
							</div>
							<p class="text-p-base text-ink-gray-8">{{ question.question }}</p>

							<div v-if="question.options.length" class="mt-2 space-y-1.5">
								<div
									v-for="(option, position) in question.options"
									:key="position"
									class="flex items-center gap-2"
								>
									<Checkbox
										size="sm"
										class="pointer-events-none"
										tabindex="-1"
										aria-hidden="true"
										:model-value="question.correct.includes(position + 1)"
									/>
									<span
										class="text-p-sm"
										:class="
											question.correct.includes(position + 1)
												? 'font-medium text-ink-gray-9'
												: 'text-ink-gray-6'
										"
									>
										{{ option }}
									</span>
								</div>
							</div>

							<div v-else-if="question.answers.length" class="mt-2 space-y-1.5">
								<div
									v-for="(answer, position) in question.answers"
									:key="position"
									class="flex items-center gap-2"
								>
									<Checkbox
										size="sm"
										class="pointer-events-none"
										tabindex="-1"
										aria-hidden="true"
										:model-value="true"
									/>
									<span class="text-p-sm text-ink-gray-6">{{ answer }}</span>
								</div>
							</div>
						</li>
					</ol>

					<p
						v-if="!preview.title"
						data-testid="create-hint"
						class="text-p-sm text-ink-gray-6"
					>
						{{ createHint }}
					</p>
				</template>
			</div>
		</template>
	</Dialog>
</template>
<script setup>
// A paper import runs the server's own parser: Preview only shows what the
// parser returned, and both apply buttons re-send the raw paper so the
// endpoint's validation stays the authority. A malformed paper lands here as
// the parser's own Q<n> wording, shown verbatim in the dialog.
import {
	Badge,
	Button,
	Checkbox,
	Dialog,
	Textarea,
	call,
	toast,
} from 'frappe-ui'
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { marksLabel, questionTypeMeta } from '@/utils/quizQuestion'

const MAX_PAPER_CHARS = 100_000

const props = defineProps({
	quiz: {
		type: String,
		required: true,
	},
	// `create_quiz_from_paper` scopes the new quiz to it; empty for a quiz
	// outside any course, which falls back to the moderator gate.
	course: {
		type: String,
		default: '',
	},
})

const emit = defineEmits(['imported', 'close'])

// Opens itself on mount; the parent mounts and unmounts it (AssessmentPlugin's
// pattern), so every close path funnels through the watcher below.
const show = ref(false)
onMounted(async () => {
	await nextTick()
	show.value = true
})

watch(show, (value) => {
	if (!value) emit('close')
})

const paperText = ref('')
const fileName = ref('')
const preview = ref(null)
const previewError = ref('')

const tooLong = computed(() => paperText.value.length > MAX_PAPER_CHARS)
const tooLongMessage = computed(() =>
	__('The paper is {0} characters, over the {1} character import cap.').format(
		paperText.value.length,
		MAX_PAPER_CHARS
	)
)

// Lives in the script, not the template: prettier's vue parser cannot take a
// `<` inside a quoted string in an interpolation.
const createHint = __(
	'Add a "# Quiz: <title>" line to the paper to create a new quiz from it.'
)

const canPreview = computed(
	() => Boolean(paperText.value.trim()) && !tooLong.value
)

const fileInput = ref(null)

// Read client-side: the file never leaves the browser, its text just fills the
// textarea for the author to check before anything is sent.
const onFilePicked = async (event) => {
	const file = event.target.files?.[0]
	if (!file) return
	try {
		const text = await file.text()
		paperText.value = text
		fileName.value = file.name
		preview.value = null
		previewError.value = ''
	} finally {
		// A re-pick of the same file fires change again only if this is cleared.
		event.target.value = ''
	}
}

// The dialog's own actions spin while the onClick promise is pending (frappe-ui
// Dialog manages each action's loading), so these handlers only return promises.
const runPreview = async () => {
	if (!canPreview.value) return
	preview.value = null
	previewError.value = ''
	try {
		preview.value = await call(
			'lms.lms.api_authoring.parse_question_paper_preview',
			{ paper: paperText.value }
		)
	} catch (error) {
		// The parser's message names the offending question (Q1, Q2, ...) — pass
		// it through untouched into the dialog's own error line.
		previewError.value =
			error?.messages?.[0] || error?.message || __('Could not parse the paper.')
		toast.error(previewError.value)
	}
}

const importIntoQuiz = async () => {
	try {
		const result = await call('lms.lms.api_authoring.import_paper_into_quiz', {
			quiz: props.quiz,
			paper: paperText.value,
		})
		emit('imported', result)
		show.value = false
	} catch (error) {
		toast.error(
			error?.messages?.[0] ||
				error?.message ||
				__('Could not import the questions.')
		)
	}
}

const router = useRouter()

const createQuiz = async () => {
	try {
		const quiz = await call('lms.lms.api_authoring.create_quiz_from_paper', {
			paper: paperText.value,
			course: props.course || undefined,
		})
		show.value = false
		router.push({ name: 'QuizForm', params: { quizID: quiz } })
	} catch (error) {
		toast.error(
			error?.messages?.[0] || error?.message || __('Could not create the quiz.')
		)
	}
}

// Two whole strings, because a translator has to be able to reach every plural form.
const applyLabel = computed(() =>
	preview.value?.questions.length === 1
		? __('Add 1 question to this quiz')
		: __('Add {0} questions to this quiz').format(
				preview.value?.questions.length ?? 0
		  )
)

const dialogActions = computed(() => [
	{ label: __('Cancel'), onClick: ({ close }) => close() },
	{
		label: __('Preview'),
		variant: 'solid',
		disabled: !canPreview.value,
		onClick: () => runPreview(),
	},
	...(preview.value
		? [
				{
					label: applyLabel.value,
					onClick: () => importIntoQuiz(),
				},
				{
					label: __('Create new quiz'),
					disabled: !preview.value.title,
					onClick: () => createQuiz(),
				},
		  ]
		: []),
])
</script>
