<template>
	<div class="p-3 h-full">
		<div
			v-if="!hideHeader && title && (outline.data?.length || allowEdit)"
			class="flex items-center justify-between gap-x-2 mb-4 px-2"
			:class="{
				'sticky top-0 z-10 bg-surface-base border-b px-3 py-2.5 sm:px-5':
					allowEdit,
			}"
		>
			<div
				class="text-lg-semibold leading-5 text-ink-gray-9"
				:class="{ 'font-medium text-p-base': allowEdit }"
			>
				{{ __(title) }}
			</div>
			<Button size="sm" v-if="allowEdit" @click="openChapterForm()">
				<template #prefix>
					<span class="lucide-plus size-4" />
				</template>
				{{ __('Add') }}
			</Button>
		</div>
		<div
			v-if="allowEdit && outline.data?.length"
			class="flex flex-wrap items-center gap-2 mb-4 px-2"
		>
			<FormControl
				v-model="searchInput"
				type="text"
				:placeholder="__('Search lessons')"
				:aria-label="__('Search lessons')"
				class="w-full sm:w-56"
				data-testid="outline-search"
			>
				<template #prefix>
					<span class="lucide-search size-4 text-ink-gray-5" />
				</template>
			</FormControl>
			<FormControl
				v-model="kindFilter"
				type="select"
				:options="filterOptions"
				:aria-label="__('Filter lessons')"
				class="w-full sm:w-44"
				data-testid="outline-filter"
			/>
			<FormControl
				v-model="sortOrder"
				type="select"
				:options="sortOptions"
				:aria-label="__('Sort lessons')"
				class="w-full sm:w-36"
				data-testid="outline-sort"
			/>
			<Button
				:aria-label="__('Expand all')"
				data-testid="outline-expand-all"
				@click="expandAll"
			>
				{{ __('Expand all') }}
			</Button>
			<Button
				:aria-label="__('Collapse all')"
				data-testid="outline-collapse-all"
				@click="collapseAll"
			>
				{{ __('Collapse all') }}
			</Button>
		</div>
		<div
			v-if="allowEdit && outline.data?.length"
			class="flex flex-wrap items-center gap-x-3 gap-y-1 mb-3 px-2"
		>
			<span class="text-sm text-ink-gray-6" data-testid="outline-count">
				{{ countLine }}
			</span>
			<template v-if="optionsActive">
				<span class="text-sm text-ink-gray-6">
					{{
						__(
							'Drag to reorder is off while the outline is searched, filtered or sorted.'
						)
					}}
				</span>
				<Button data-testid="outline-reset" @click="resetOutlineOptions">
					{{ __('Show the course order') }}
				</Button>
			</template>
		</div>
		<div
			:class="{
				'border-2 rounded-5 py-2 px-2': showOutline && outline.data?.length,
			}"
		>
			<Draggable
				:list="visibleOutline"
				:disabled="!allowEdit || chapterRenaming || optionsActive"
				item-key="name"
				group="chapters"
				v-bind="outlineDragOptions"
				@end="updateChapterOrder"
			>
				<template #item="{ element: chapter }">
					<div class="chapter-item">
						<ChapterRow
							:key="`${chapter.name}:${expandEpoch}`"
							:chapter="chapter"
							:forceOpen="expandState"
							:dragDisabled="optionsActive"
							:courseName="courseName"
							:allowEdit="allowEdit"
							:inlineSelect="inlineSelect"
							:editorLinks="editorLinks"
							:selectedLessonNumber="selectedLessonNumber"
							@select-lesson="(payload) => emit('select-lesson', payload)"
							@edit-chapter="openChapterForm"
							@rename-chapter="renameChapter"
							@renaming-change="(v) => (chapterRenaming = v)"
							@delete-chapter="trashChapter"
							@delete-lesson="
								({ lesson, chapter: chapterName }) =>
									trashLesson(lesson, chapterName)
							"
							@move-lesson="updateOutline"
							@create-lesson="({ chapter }) => emit('add-lesson', { chapter })"
						/>
					</div>
				</template>
			</Draggable>
		</div>
	</div>
</template>

<script setup lang="ts">
import { Button, createResource, FormControl, toast } from 'frappe-ui'
import type { FrappeResourceError } from 'frappe-ui'
import { resourceErrorMessage } from '@/utils/resource'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Draggable from 'vuedraggable'

import ChapterRow from '@/components/ChapterRow.vue'
import { openFormRoute } from '@/composables/useFormRoute'
import type { OutlineChapter, OutlineLesson, Resource } from '@/types'
import { outlineDragOptions } from '@/utils/courseOutline'

interface DraggableEvent {
	item: { __draggable_context: { element: OutlineChapter | OutlineLesson } }
	from: { dataset: { chapter: string } }
	to: { dataset: { chapter: string } }
	newIndex: number
}

interface DialogAction {
	label: string
	theme?: string
	variant?: string
	onClick: (context: { close: () => void }) => void
}
type DialogFn = (opts: {
	title: string
	message: string
	actions: DialogAction[]
}) => void

import { getCurrentInstance } from 'vue'
const router = useRouter()
const route = useRoute()
// True while a ChapterRow is in inline-rename mode; locks chapter drag.
const chapterRenaming = ref<boolean>(false)
const { $dialog } = getCurrentInstance()!.appContext.config
	.globalProperties as {
	$dialog: DialogFn
}

const emit = defineEmits<{
	'select-lesson': [{ chapterNumber: string; lessonNumber: string }]
	// Keyed delete signals so the parent can match the open lesson precisely. The
	// name is carried per emit (no shared slot), so concurrent deletes can't name
	// the wrong doc and an unrelated reload can't consume the signal.
	'lesson-deleted': [{ lesson: string }]
	'chapter-deleted': [{ chapter: string }]
	// The parent opens a draft lesson; nothing is created until it has a title.
	'add-lesson': [{ chapter: OutlineChapter }]
}>()

const props = withDefaults(
	defineProps<{
		courseName: string
		showOutline?: boolean
		title?: string
		allowEdit?: boolean
		getProgress?: boolean
		completedLesson?: string | null
		inlineSelect?: boolean
		editorLinks?: boolean
		selectedLessonNumber?: string
		hideHeader?: boolean
	}>(),
	{
		showOutline: false,
		title: '',
		allowEdit: false,
		getProgress: false,
		inlineSelect: false,
		editorLinks: false,
		selectedLessonNumber: '',
		completedLesson: null,
		hideHeader: false,
	}
)

defineExpose({ openChapterForm })

// ---- Outline toolbar (course designer only) ----
// get_lesson_icon (lms/lms/utils.py) stamps one icon on every lesson in the
// outline; the labels are the names the lesson editor already uses for the
// same kinds of content, so nothing new is coined here.
const LESSON_KINDS = [
	{ icon: 'icon-youtube', label: 'Video' },
	{ icon: 'icon-quiz', label: 'Quiz' },
	{ icon: 'icon-assignment', label: 'Assignment' },
	{ icon: 'icon-code', label: 'Programming Exercise' },
	{ icon: 'icon-list', label: 'Lesson' },
] as const

const searchInput = ref('')
// Applied only after the 300 ms debounce below, so typing doesn't re-filter
// the outline on every keystroke.
const search = ref('')
const kindFilter = ref('all')
const sortOrder = ref('course')

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchInput, (value) => {
	if (searchTimer) clearTimeout(searchTimer)
	searchTimer = setTimeout(() => {
		search.value = value.trim()
	}, 300)
})
onBeforeUnmount(() => {
	if (searchTimer) clearTimeout(searchTimer)
})

const optionsActive = computed(
	() =>
		Boolean(search.value) ||
		kindFilter.value !== 'all' ||
		sortOrder.value !== 'course'
)

const presentKinds = computed(() => {
	const kinds = new Set<string>()
	for (const chapter of outline.data ?? []) {
		for (const lesson of chapter.lessons ?? []) {
			if (lesson.icon) kinds.add(lesson.icon)
		}
	}
	return kinds
})

const hasScheduled = computed(() =>
	(outline.data ?? []).some((c) => c.lessons?.some((l) => l.release_at))
)

const hasLocked = computed(() =>
	(outline.data ?? []).some((c) => c.lessons?.some((l) => l.locked))
)

// Only kinds (and states) this course actually contains get an entry; an
// option that would always match nothing is noise.
const filterOptions = computed(() => {
	const options = [{ label: __('All lessons'), value: 'all' }]
	for (const kind of LESSON_KINDS) {
		if (presentKinds.value.has(kind.icon)) {
			options.push({
				label: __(kind.label),
				value: `kind:${kind.icon}`,
			})
		}
	}
	if (hasScheduled.value) {
		options.push({ label: __('Scheduled lessons'), value: 'scheduled' })
	}
	if (hasLocked.value) {
		options.push({ label: __('Locked lessons'), value: 'locked' })
	}
	return options
})

const sortOptions = computed(() => [
	{ label: __('Course order'), value: 'course' },
	{ label: __('Title A–Z'), value: 'title-asc' },
	{ label: __('Title Z–A'), value: 'title-desc' },
])

// What the outline shows. With no search, filter or sort this is `outline.data`
// itself — the very object, so the Draggable keeps reordering it in place as it
// always has. Otherwise it is a fresh copy of chapters with fresh lesson lists
// (the lesson objects are shared, so progress/completion updates still land):
// Draggable would otherwise write a filtered view back onto the course order.
const visibleOutline = computed<OutlineChapter[] | null>(() => {
	const chapters = outline.data
	if (!chapters || !optionsActive.value) return chapters

	const query = search.value.toLowerCase()
	const narrowed = Boolean(query) || kindFilter.value !== 'all'
	const result: OutlineChapter[] = []
	for (const chapter of chapters) {
		let lessons = (chapter.lessons ?? []).filter((lesson) => {
			if (query && !lesson.title.toLowerCase().includes(query)) return false
			if (kindFilter.value.startsWith('kind:')) {
				return lesson.icon === kindFilter.value.slice('kind:'.length)
			}
			if (kindFilter.value === 'scheduled' && !lesson.release_at) return false
			if (kindFilter.value === 'locked' && !lesson.locked) return false
			return true
		})
		if (sortOrder.value === 'title-asc') {
			lessons = [...lessons].sort((a, b) => a.title.localeCompare(b.title))
		} else if (sortOrder.value === 'title-desc') {
			lessons = [...lessons].sort((a, b) => b.title.localeCompare(a.title))
		}
		if (narrowed && !lessons.length) continue
		result.push({ ...chapter, lessons })
	}
	return result
})

const totalLessons = computed(() =>
	(outline.data ?? []).reduce((sum, c) => sum + (c.lessons?.length ?? 0), 0)
)

const shownLessons = computed(() =>
	optionsActive.value
		? (visibleOutline.value ?? []).reduce(
				(sum, c) => sum + (c.lessons?.length ?? 0),
				0
		  )
		: totalLessons.value
)

// Four sentences rather than one with counts dropped in, so that "1 lesson in
// 1 chapter" never reads "1 lessons in 1 chapters"; each stays translatable whole.
const countLine = computed(() => {
	const shown = shownLessons.value
	const total = totalLessons.value
	const chapters = (outline.data ?? []).length
	if (shown < total) {
		return total === 1
			? __('{0} of 1 lesson').format(shown)
			: __('{0} of {1} lessons').format(shown, total)
	}
	if (total === 1 && chapters === 1) return __('1 lesson in 1 chapter')
	if (total === 1) return __('1 lesson in {0} chapters').format(chapters)
	if (chapters === 1) return __('{0} lessons in 1 chapter').format(total)
	return __('{0} lessons in {1} chapters').format(total, chapters)
})

function resetOutlineOptions() {
	if (searchTimer) {
		clearTimeout(searchTimer)
		searchTimer = null
	}
	searchInput.value = ''
	search.value = ''
	kindFilter.value = 'all'
	sortOrder.value = 'course'
}

// Expand/collapse all remounts every ChapterRow with a forced defaultOpen (the
// headless Disclosure owns its state once mounted, so the only way in is a
// remount via the changed key). A rename caught mid-flight dies with the row,
// so release the chapter-drag lock it holds. The forced state then stays in
// force until the next Expand all or Collapse all, so a chapter that comes
// back after a search, or is added afterwards, arrives the way the designer
// last asked every chapter to be.
const expandState = ref<boolean | null>(null)
const expandEpoch = ref(0)

function expandAll() {
	chapterRenaming.value = false
	expandState.value = true
	expandEpoch.value++
}

function collapseAll() {
	chapterRenaming.value = false
	expandState.value = false
	expandEpoch.value++
}

const outline = createResource({
	url: 'lms.lms.utils.get_course_outline',
	cache: ['course_outline', props.courseName],
	makeParams() {
		return { course: props.courseName, progress: props.getProgress }
	},
	auto: Boolean(props.courseName),
}) as Resource<OutlineChapter[] | null>

watch(
	() => props.courseName,
	() => {
		if (props.courseName) outline.reload()
	}
)

watch(
	() => props.completedLesson,
	(lessonName) => {
		if (!lessonName || !outline.data) return
		for (const chapter of outline.data) {
			const found = chapter.lessons?.find((l) => l.name === lessonName)
			if (found) {
				found.is_complete = true
				break
			}
		}
	}
)

const deleteLesson = createResource({
	url: 'lms.lms.api.delete_lesson',
	makeParams(values: { lesson: string; chapter: string }) {
		return values
	},
	onSuccess() {
		outline.reload()
		toast.success(__('Lesson deleted successfully'))
	},
	onError(err: FrappeResourceError) {
		toast.error(resourceErrorMessage(err, __('Error')))
	},
})

const updateLessonIndex = createResource({
	url: 'lms.lms.api.update_lesson_index',
	makeParams(values: {
		lesson: string
		sourceChapter: string
		targetChapter: string
		idx: number
	}) {
		return values
	},
	onSuccess() {
		outline.reload()
		toast.success(__('Lesson moved successfully'))
	},
})

const updateChapterIndex = createResource({
	url: 'lms.lms.api.update_chapter_index',
	makeParams(values: { chapter: string; course: string; idx: number }) {
		return values
	},
	onSuccess() {
		outline.reload()
		toast.success(__('Chapter moved successfully'))
	},
})

const deleteChapter = createResource({
	url: 'lms.lms.api.delete_chapter',
	makeParams(values: { chapter: string }) {
		return values
	},
	onSuccess() {
		outline.reload()
		toast.success(__('Chapter deleted successfully'))
	},
	onError(err: FrappeResourceError) {
		toast.error(resourceErrorMessage(err, __('Error')))
	},
})

const renameChapterResource = createResource({
	url: 'lms.lms.api.upsert_chapter',
	makeParams(values: { chapter: OutlineChapter; title: string }) {
		return {
			name: values.chapter.name,
			title: values.title,
			course: props.courseName,
			is_scorm_package: values.chapter.is_scorm_package ?? 0,
			scorm_package: values.chapter.scorm_package ?? null,
		}
	},
	onSuccess() {
		outline.reload()
		toast.success(__('Chapter renamed successfully'))
	},
	onError(err: FrappeResourceError) {
		outline.reload()
		toast.error(resourceErrorMessage(err, 'Error'))
	},
})

function renameChapter(payload: { chapter: OutlineChapter; title: string }) {
	renameChapterResource.submit(payload)
}

function trashLesson(lessonName: string, chapterName: string) {
	$dialog({
		title: __('Delete this lesson?'),
		message: __(
			'Deleting this lesson will permanently remove it from the course. This action cannot be undone. Are you sure you want to continue?'
		),
		actions: [
			{
				label: __('Delete'),
				theme: 'red',
				variant: 'solid',
				onClick({ close }) {
					// Per-call onSuccess closes over this lessonName, so the editor is
					// told exactly which lesson went: no shared slot to drift on
					// concurrent deletes. Runs alongside the resource-level reload.
					deleteLesson.submit(
						{ lesson: lessonName, chapter: chapterName },
						{ onSuccess: () => emit('lesson-deleted', { lesson: lessonName }) }
					)
					close()
				},
			},
		],
	})
}

function trashChapter(chapterName: string) {
	$dialog({
		title: __('Delete this chapter?'),
		message: __(
			'Deleting this chapter will also delete all its lessons and permanently remove it from the course. This action cannot be undone. Are you sure you want to continue?'
		),
		actions: [
			{
				label: __('Delete'),
				theme: 'red',
				variant: 'solid',
				onClick({ close }) {
					deleteChapter.submit(
						{ chapter: chapterName },
						{
							onSuccess: () =>
								emit('chapter-deleted', { chapter: chapterName }),
						}
					)
					close()
				},
			},
		],
	})
}

// openFormRoute, not a bare router.push: it stamps the history entry so the
// form's own back/Escape pops that one entry instead of replacing to the parent
// and leaving a duplicate behind.
//
// route.hash and route.query travel with it because CourseDetail reads its
// active tab off the hash and CourseEditor reads the open lesson off the query
// (design doc C2). Dropping either would reset the page behind the open form.
function openChapterForm(chapter: OutlineChapter | null = null) {
	openFormRoute(router, {
		name: 'ChapterForm',
		params: {
			courseName: props.courseName,
			chapterName: chapter?.name ?? 'new',
		},
		hash: route.hash,
		query: { ...route.query },
	})
}

function updateOutline(e: DraggableEvent) {
	updateLessonIndex.submit({
		lesson: e.item.__draggable_context.element.name,
		sourceChapter: e.from.dataset.chapter,
		targetChapter: e.to.dataset.chapter,
		idx: e.newIndex,
	})
}

function updateChapterOrder(e: DraggableEvent) {
	updateChapterIndex.submit({
		chapter: e.item.__draggable_context.element.name,
		course: props.courseName,
		idx: e.newIndex,
	})
}
</script>
