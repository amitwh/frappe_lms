<template>
	<div class="mx-auto max-w-2xl p-5">
		<h1 class="text-2xl-semibold text-ink-gray-9">
			{{ __('Practical assessment') }}
		</h1>
		<p v-if="error" class="mt-6 text-p-base text-ink-red-7" role="alert">
			{{ error }}
		</p>
		<LoadingIndicator v-else-if="!data" class="mx-auto mt-10 size-5" />
		<template v-else>
			<section v-if="data.can_edit_tasks" class="mt-4">
				<FormControl
					v-model="taskText"
					type="textarea"
					:rows="5"
					:label="__('Tasks to observe, one per line')"
				/>
				<Button
					class="mt-2"
					variant="subtle"
					:loading="saving"
					@click="saveTasks"
				>
					{{ __('Save tasks') }}
				</Button>
			</section>

			<p v-if="!data.tasks.length" class="mt-6 text-p-base text-ink-gray-7">
				{{ __('This course has no practical tasks yet.') }}
			</p>
			<p
				v-else-if="!data.learners.length"
				class="mt-6 text-p-base text-ink-gray-7"
			>
				{{ __('Nobody you may assess is enrolled.') }}
			</p>
			<form v-else class="mt-6 flex flex-col gap-4" @submit.prevent="record">
				<FormControl
					v-model="member"
					type="select"
					:label="__('Learner')"
					:options="learnerOptions"
				/>
				<fieldset v-if="member" class="flex flex-col gap-1">
					<legend class="text-p-sm text-ink-gray-6">
						{{ __('Tick each task you saw done correctly') }}
					</legend>
					<div
						v-for="task in data.tasks"
						:key="task.name"
						class="flex min-h-11 items-center rounded-5 px-2 hover:bg-surface-gray-2"
					>
						<Checkbox
							size="md"
							:label="task.task"
							:modelValue="done.includes(task.name)"
							@update:modelValue="(value: boolean) => tick(task.name, value)"
						/>
					</div>
				</fieldset>
				<template v-if="member">
					<label class="flex flex-col gap-1 text-p-sm text-ink-gray-7">
						{{ __('Photo evidence (optional)') }}
						<input
							ref="photoInput"
							type="file"
							accept="image/jpeg,image/png,image/webp"
							capture="environment"
							@change="pickPhoto"
						/>
					</label>
					<FormControl v-model="note" type="textarea" :label="__('Note')" />
					<Button
						type="submit"
						variant="solid"
						class="!h-11"
						:loading="recording"
					>
						{{
							done.length === data.tasks.length
								? __('Record as competent')
								: __('Record as not yet competent')
						}}
					</Button>
				</template>
			</form>
		</template>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import {
	Button,
	call,
	Checkbox,
	FormControl,
	LoadingIndicator,
	toast,
	usePageMeta,
} from 'frappe-ui'
import { uploadFile } from '@/utils/chunkedUpload'
import { formatDate } from '@/utils/recordFormat'
import { resourceErrorMessage } from '@/utils/resource'

const props = defineProps<{ courseName: string }>()

type Assessment = {
	tasks: { name: string; task: string }[]
	learners: {
		member: string
		member_name: string
		latest?: { result: string; assessed_on: string }
	}[]
	can_edit_tasks: boolean
}

const data = ref<Assessment | null>(null)
const error = ref('')
const taskText = ref('')
const member = ref('')
const done = ref<string[]>([])
const note = ref('')
const photo = ref<File | null>(null)
const photoInput = ref<HTMLInputElement | null>(null)
const saving = ref(false)
const recording = ref(false)

const learnerOptions = computed(() => [
	{ label: __('Choose a learner'), value: '' },
	...(data.value?.learners ?? []).map((row) => ({
		label: row.latest
			? `${row.member_name} (${__(row.latest.result)}, ${formatDate(
					row.latest.assessed_on
			  )})`
			: row.member_name,
		value: row.member,
	})),
])

const load = async () => {
	try {
		data.value = await call('lms.lms.skills.get_assessment', {
			course: props.courseName,
		})
		taskText.value = data.value!.tasks.map((task) => task.task).join('\n')
	} catch (failure) {
		error.value = resourceErrorMessage(failure)
	}
}

const saveTasks = async () => {
	saving.value = true
	try {
		await call('lms.lms.skills.set_skill_tasks', {
			course: props.courseName,
			tasks: taskText.value.split('\n'),
		})
		await load()
		toast.success(__('Tasks saved'))
	} catch (failure) {
		toast.error(resourceErrorMessage(failure))
	} finally {
		saving.value = false
	}
}

const pickPhoto = (event: Event) => {
	photo.value = (event.target as HTMLInputElement).files?.[0] ?? null
}

const reset = () => {
	done.value = []
	note.value = ''
	photo.value = null
	if (photoInput.value) photoInput.value.value = ''
}

watch(member, reset)

const tick = (name: string, value: boolean) => {
	done.value = value
		? [...done.value, name]
		: done.value.filter((item) => item !== name)
}

const record = async () => {
	recording.value = true
	try {
		const uploaded = photo.value ? await uploadFile(photo.value) : null
		const saved = await call('lms.lms.skills.record_signoff', {
			course: props.courseName,
			member: member.value,
			done: done.value,
			note: note.value,
			evidence: uploaded?.file_url,
		})
		toast.success(__('Recorded: {0}').format(__(saved.result)))
		member.value = ''
		await load()
	} catch (failure) {
		toast.error(resourceErrorMessage(failure))
	} finally {
		recording.value = false
	}
}

onMounted(load)
usePageMeta(() => ({ title: __('Practical assessment') }))
</script>
