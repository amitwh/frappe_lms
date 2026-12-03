<template>
	<section class="border-t px-5 pb-20 pt-5" aria-labelledby="lesson-qa-heading">
		<div class="mb-4 flex flex-wrap items-center justify-between gap-2">
			<h2 id="lesson-qa-heading" class="text-2xl-semibold text-ink-gray-9">
				{{ __('Discussion') }}
			</h2>
			<Button
				v-if="!readOnly && discussion.data && composing !== NEW_QUESTION"
				:label="__('Ask a question')"
				@click="compose(NEW_QUESTION)"
			/>
		</div>

		<div v-if="composing === NEW_QUESTION" class="mb-6 space-y-2">
			<RichTextEditor
				:ariaLabel="__('Your question')"
				:content="draft"
				:fixedMenu="true"
				minHeight="7rem"
				:placeholder="__('What would you like to ask about this lesson?')"
				@change="(value: string) => (draft = value)"
			/>
			<div class="flex justify-end gap-2">
				<Button variant="ghost" :label="__('Cancel')" @click="compose(null)" />
				<Button
					variant="solid"
					:label="__('Post question')"
					:loading="createQuestion.loading"
					@click="postQuestion"
				/>
			</div>
		</div>

		<div
			v-if="discussion.error && !discussion.data"
			class="flex flex-wrap items-center gap-3 text-p-sm text-ink-gray-6"
		>
			<span>
				{{
					resourceErrorMessage(
						discussion.error,
						__('The discussion did not load.')
					)
				}}
			</span>
			<Button :label="__('Reload')" @click="discussion.reload()" />
		</div>
		<p v-else-if="!discussion.data" class="text-p-sm text-ink-gray-6">
			{{ __('Loading...') }}
		</p>
		<p
			v-else-if="!discussion.data.questions.length"
			class="text-p-sm text-ink-gray-6"
		>
			{{
				__(
					'No questions yet. Ask one to get help from your instructor and peers.'
				)
			}}
		</p>
		<ul v-else class="list-none space-y-6">
			<li
				v-for="question in discussion.data.questions"
				:key="question.name"
				class="rounded-5 border p-3 sm:p-4"
			>
				<div class="mb-2 flex flex-wrap items-baseline gap-x-2">
					<span class="text-base-medium text-ink-gray-8">
						{{ question.author_name }}
					</span>
					<span class="text-sm text-ink-gray-6">
						{{ timeAgo(question.creation) }}
					</span>
				</div>
				<div
					class="prose prose-sm max-w-none break-words"
					v-safe-html:rich="question.question"
				/>

				<ul
					v-if="question.answers.length"
					class="mt-3 list-none space-y-3 border-s ps-3 sm:ps-4"
				>
					<li
						v-for="answer in question.answers"
						:key="answer.name"
						data-testid="qa-answer"
					>
						<div class="mb-1 flex flex-wrap items-center gap-x-2 gap-y-1">
							<span class="text-base-medium text-ink-gray-8">
								{{ answer.author_name }}
							</span>
							<span class="text-sm text-ink-gray-6">
								{{ timeAgo(answer.creation) }}
							</span>
							<Badge v-if="answer.accepted" theme="green">
								{{ __('Accepted') }}
							</Badge>
							<Button
								v-if="canAccept"
								variant="ghost"
								class="ms-auto"
								:label="
									answer.accepted
										? __('Remove acceptance')
										: __('Accept answer')
								"
								:loading="toggleAccepted.loading"
								@click="toggle(answer.name)"
							/>
						</div>
						<div
							class="prose prose-sm max-w-none break-words"
							v-safe-html:rich="answer.answer"
						/>
					</li>
				</ul>

				<template v-if="!readOnly">
					<div v-if="composing === question.name" class="mt-3 space-y-2">
						<RichTextEditor
							:ariaLabel="__('Your answer')"
							:content="draft"
							:fixedMenu="true"
							minHeight="7rem"
							:placeholder="__('Type your answer here...')"
							@change="(value: string) => (draft = value)"
						/>
						<div class="flex justify-end gap-2">
							<Button
								variant="ghost"
								:label="__('Cancel')"
								@click="compose(null)"
							/>
							<Button
								variant="solid"
								:label="__('Post answer')"
								:loading="createAnswer.loading"
								@click="postAnswer(question.name)"
							/>
						</div>
					</div>
					<Button
						v-else
						class="mt-3"
						:label="__('Answer')"
						@click="compose(question.name)"
					/>
				</template>
			</li>
		</ul>
	</section>
</template>
<script setup lang="ts">
import { Badge, Button, createResource, toast } from 'frappe-ui'
import { computed, defineAsyncComponent, ref } from 'vue'
import { timeAgo } from '@/utils'
import { resourceErrorMessage, submitResource } from '@/utils/resource'

// Loaded when someone starts writing, so reading a lesson does not pull in the editor.
const RichTextEditor = defineAsyncComponent(
	() => import('@/components/RichTextEditor.vue')
)

interface Answer {
	name: string
	answer: string
	author_name: string
	creation: string
	accepted: number
}

interface Question {
	name: string
	question: string
	author_name: string
	creation: string
	answers: Answer[]
}

interface Discussion {
	can_accept: boolean
	questions: Question[]
}

const props = defineProps<{
	lesson: string
	// An instructor previewing as a student is not offered their accept button.
	studentView?: boolean
}>()

const API = 'lms.lms.api_lesson_qa'
// `composing` holds a question's name while answering it, or this while asking.
const NEW_QUESTION = ':new'

const readOnly = Boolean(
	(window as { read_only_mode?: boolean }).read_only_mode
)
const composing = ref<string | null>(null)
const draft = ref('')

const discussion = createResource({
	url: `${API}.get_questions_for_lesson`,
	makeParams: () => ({ lesson: props.lesson }),
	auto: true,
})
const createQuestion = createResource({ url: `${API}.create_question` })
const createAnswer = createResource({ url: `${API}.create_answer` })
const toggleAccepted = createResource({ url: `${API}.toggle_accepted` })

const canAccept = computed(
	() =>
		!readOnly &&
		!props.studentView &&
		Boolean((discussion.data as Discussion | null)?.can_accept)
)

// One editor at a time, so a draft never lands under the wrong question.
const compose = (target: string | null): void => {
	composing.value = target
	draft.value = ''
}

// An editor left empty still sends markup, so look for text or an image.
const hasContent = (html: string): boolean =>
	/<img/i.test(html) ||
	Boolean(
		html
			.replace(/<[^>]*>/g, '')
			.replace(/&nbsp;/g, ' ')
			.trim()
	)

const reportError = (error: unknown): void => {
	toast.error(resourceErrorMessage(error))
	console.error(error)
}

const send = (
	resource: typeof createQuestion,
	params: Record<string, string>,
	emptyMessage: string
): void => {
	if (resource.loading) return
	if (!hasContent(draft.value)) {
		toast.error(emptyMessage)
		return
	}
	submitResource(resource, params, {
		onSuccess() {
			compose(null)
			discussion.reload()
		},
		onError: reportError,
	})
}

const postQuestion = (): void =>
	send(
		createQuestion,
		{ lesson: props.lesson, question: draft.value },
		__('Write your question before posting it.')
	)

const postAnswer = (question: string): void =>
	send(
		createAnswer,
		{ question, answer: draft.value },
		__('Write your answer before posting it.')
	)

const toggle = (answer: string): void => {
	if (toggleAccepted.loading) return
	submitResource(
		toggleAccepted,
		{ answer },
		{
			onSuccess() {
				discussion.reload()
			},
			onError: reportError,
		}
	)
}
</script>
