<template>
	<Dialog
		v-model:open="show"
		:title="__('Import from document')"
		:actions="dialogActions"
	>
		<template #default>
			<div class="space-y-4">
				<RadioGroup v-model="mode" :label="__('Source')">
					<div class="flex gap-8">
						<Radio value="html" :label="__('Paste HTML')" />
						<Radio value="docx" :label="__('Upload DOCX')" />
					</div>
				</RadioGroup>

				<div v-if="mode == 'html'">
					<Textarea
						v-model="htmlSource"
						:label="__('HTML')"
						:placeholder="__('Paste the document HTML here and press Import.')"
						:rows="10"
					/>
				</div>

				<div v-else class="space-y-2">
					<FileUploader
						:fileTypes="['.docx']"
						:private="true"
						@success="(file) => (docxFileUrl = file.file_url)"
					>
						<template #default="{ openFileSelector, error }">
							<Button @click="openFileSelector">
								{{ __('Choose a .docx file') }}
							</Button>
							<ErrorMessage :message="error" />
						</template>
					</FileUploader>
					<p v-if="docxFileUrl" class="text-p-sm text-ink-gray-6">
						{{ docxFileUrl }}
					</p>
				</div>
			</div>
		</template>
	</Dialog>
</template>
<script setup>
// A dry import: the dialog only converts a document into lesson blocks and
// hands them to the form. It never saves, set_values or inserts — the
// LessonForm's autosave stays the sole writer of the lesson.
import {
	Button,
	Dialog,
	ErrorMessage,
	FileUploader,
	Radio,
	RadioGroup,
	Textarea,
	call,
	toast,
} from 'frappe-ui'
import { computed, onMounted, ref, watch, nextTick } from 'vue'

const props = defineProps({
	chapter: {
		type: String,
		required: true,
	},
	// Passed through so a docx upload attaches its images to the lesson being
	// edited; empty for a lesson not created yet.
	lesson: {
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

const mode = ref('html')
const htmlSource = ref('')
const docxFileUrl = ref('')

const canImport = computed(() =>
	mode.value == 'html'
		? Boolean(htmlSource.value.trim())
		: Boolean(docxFileUrl.value)
)

const importPayload = () => {
	const args = { chapter: props.chapter, source_format: mode.value }
	if (mode.value == 'html') args.source = htmlSource.value
	else args.file_url = docxFileUrl.value
	if (props.lesson) args.lesson = props.lesson
	return args
}

const importDocument = async () => {
	try {
		const result = await call(
			'lms.lms.api_authoring.document_to_blocks',
			importPayload()
		)
		emit('imported', result?.content)
		show.value = false
	} catch (error) {
		toast.error(
			error?.messages?.[0] ||
				error?.message ||
				__('Could not import the document.')
		)
	}
}

const dialogActions = computed(() => [
	{ label: __('Cancel'), onClick: ({ close }) => close() },
	{
		label: __('Import'),
		variant: 'solid',
		disabled: !canImport.value,
		onClick: () => importDocument(),
	},
])
</script>
