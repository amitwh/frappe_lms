<template>
	<Dialog :open="open" size="5xl" bare @update:open="onOpenChange">
		<div
			data-testid="report-sheet"
			class="flex h-[min(720px,calc(100vh-96px))] flex-col text-ink-gray-8"
		>
			<header class="flex shrink-0 items-center gap-3 pb-4 pe-4 ps-6 pt-6">
				<Dialog.Title
					class="min-w-0 flex-1 truncate text-[16px] font-semibold text-ink-gray-8"
				>
					{{ titleText }}
				</Dialog.Title>
				<Dropdown :options="exportOptions" align="end">
					<Button
						variant="subtle"
						data-testid="report-export"
						:disabled="!rows.length"
					>
						<template #prefix>
							<span class="lucide-download size-4" aria-hidden="true" />
						</template>
						{{ __('Export') }}
						<template #suffix>
							<span class="lucide-chevron-down size-4" aria-hidden="true" />
						</template>
					</Button>
				</Dropdown>
				<Dialog.Close as-child>
					<Button variant="ghost" :aria-label="__('Close')">
						<template #icon>
							<span class="lucide-x size-4" aria-hidden="true" />
						</template>
					</Button>
				</Dialog.Close>
			</header>

			<div class="flex shrink-0 px-6 pb-3">
				<TextInput
					v-model="search"
					type="text"
					:debounce="300"
					:placeholder="__('Search by name or email')"
					:aria-label="__('Search members')"
					data-testid="report-search"
					class="w-full sm:max-w-xs"
				>
					<template #prefix>
						<span
							class="lucide-search size-4 text-ink-gray-5"
							aria-hidden="true"
						/>
					</template>
				</TextInput>
			</div>

			<div class="min-h-0 flex-1 overflow-auto border-t border-outline-gray-1">
				<div
					v-if="report.loading"
					data-testid="report-loading"
					class="flex flex-1 items-center justify-center py-20"
				>
					<LoadingIndicator class="size-5 text-ink-gray-5" />
				</div>
				<p
					v-else-if="loadError"
					data-testid="report-error"
					class="px-6 py-10 text-center text-p-base text-ink-red-7"
				>
					{{ loadError }}
				</p>
				<p
					v-else-if="loaded && !rows.length"
					data-testid="report-empty"
					class="px-6 py-10 text-center text-p-base text-ink-gray-6"
				>
					{{ __('Nobody has enrolled yet') }}
				</p>
				<table
					v-else-if="rows.length"
					data-testid="report-grid"
					class="w-full border-collapse"
				>
					<thead class="sticky top-0 z-20 bg-surface-elevation-1">
						<tr>
							<th
								scope="col"
								rowspan="2"
								:aria-sort="ariaSort('member_name')"
								class="sticky start-0 z-30 border-b border-outline-gray-2 bg-surface-elevation-1 px-3 py-2 text-start text-sm-medium text-ink-gray-6"
							>
								<button
									type="button"
									data-testid="report-sort-member_name"
									class="inline-flex items-center gap-1"
									@click="cycleSort('member_name')"
								>
									{{ __('Member') }}
									<span
										v-if="sortOrder('member_name')"
										:class="sortArrowClass('member_name')"
										class="size-3.5"
										aria-hidden="true"
									/>
								</button>
							</th>
							<th
								scope="col"
								rowspan="2"
								:aria-sort="ariaSort('last_active')"
								class="border-b border-outline-gray-2 bg-surface-elevation-1 px-3 py-2 text-start text-sm-medium text-ink-gray-6"
							>
								<button
									type="button"
									data-testid="report-sort-last_active"
									class="inline-flex items-center gap-1"
									@click="cycleSort('last_active')"
								>
									{{ __('Last active') }}
									<span
										v-if="sortOrder('last_active')"
										:class="sortArrowClass('last_active')"
										class="size-3.5"
										aria-hidden="true"
									/>
								</button>
							</th>
							<th
								v-for="group in sessionColumnGroups"
								:key="group.group"
								scope="colgroup"
								:colspan="group.sessions.length"
								class="border-b border-outline-gray-2 bg-surface-elevation-1 px-3 py-2 text-start text-sm-medium text-ink-gray-6"
							>
								{{ group.group }}
							</th>
							<template v-if="isCourse">
								<th
									scope="col"
									rowspan="2"
									class="border-b border-outline-gray-2 bg-surface-elevation-1 px-3 py-2 text-start text-sm-medium text-ink-gray-6"
								>
									{{ __('Lessons done') }}
								</th>
								<th
									scope="col"
									rowspan="2"
									:aria-sort="ariaSort('progress')"
									class="border-b border-outline-gray-2 bg-surface-elevation-1 px-3 py-2 text-start text-sm-medium text-ink-gray-6"
								>
									<button
										type="button"
										data-testid="report-sort-progress"
										class="inline-flex items-center gap-1"
										@click="cycleSort('progress')"
									>
										{{ __('Progress') }}
										<span
											v-if="sortOrder('progress')"
											:class="sortArrowClass('progress')"
											class="size-3.5"
											aria-hidden="true"
										/>
									</button>
								</th>
								<th
									v-for="columnKey in COMPLETION_COLUMN_KEYS.slice(2)"
									:key="columnKey"
									scope="col"
									rowspan="2"
									class="border-b border-outline-gray-2 bg-surface-elevation-1 px-3 py-2 text-start text-sm-medium text-ink-gray-6"
								>
									{{ completionColumnLabel(columnKey) }}
								</th>
							</template>
							<template v-else>
								<th
									scope="col"
									rowspan="2"
									:aria-sort="ariaSort('attendance')"
									class="border-b border-outline-gray-2 bg-surface-elevation-1 px-3 py-2 text-start text-sm-medium text-ink-gray-6"
								>
									<button
										type="button"
										data-testid="report-sort-attendance"
										class="inline-flex items-center gap-1"
										@click="cycleSort('attendance')"
									>
										{{ __('Sessions attended') }}
										<span
											v-if="sortOrder('attendance')"
											:class="sortArrowClass('attendance')"
											class="size-3.5"
											aria-hidden="true"
										/>
									</button>
								</th>
								<th
									v-for="course in courses"
									:key="course.name"
									scope="colgroup"
									:colspan="COMPLETION_COLUMN_KEYS.length"
									class="border-b border-outline-gray-2 bg-surface-elevation-1 px-3 py-2 text-start text-sm-medium text-ink-gray-6"
								>
									{{ course.title }}
								</th>
							</template>
						</tr>
						<tr v-if="hasSecondHeaderRow">
							<th
								v-for="session in sessions"
								:key="session.key"
								scope="col"
								class="min-w-[9rem] border-b border-outline-gray-2 bg-surface-elevation-1 px-3 py-2 text-start text-sm-medium text-ink-gray-6"
							>
								{{ session.title }}
							</th>
							<template v-if="!isCourse">
								<template v-for="course in courses" :key="course.name">
									<th
										v-for="columnKey in COMPLETION_COLUMN_KEYS"
										:key="`${course.name}-${columnKey}`"
										scope="col"
										class="border-b border-outline-gray-2 bg-surface-elevation-1 px-3 py-2 text-start text-sm-medium text-ink-gray-6"
									>
										{{ completionColumnLabel(columnKey) }}
									</th>
								</template>
							</template>
						</tr>
					</thead>
					<tbody>
						<tr
							v-for="row in rows"
							:key="row.member"
							data-testid="report-row"
							:data-member="row.member"
							class="border-b border-outline-gray-1"
						>
							<th
								scope="row"
								class="sticky start-0 z-10 bg-surface-elevation-1 px-3 py-2 text-start"
							>
								<div class="flex min-w-0 flex-col">
									<span class="truncate text-p-base text-ink-gray-8">
										{{ row.member_name }}
									</span>
									<span class="truncate text-p-sm text-ink-gray-6">
										{{ row.email }}
									</span>
								</div>
							</th>
							<td class="px-3 py-2 align-top text-p-sm text-ink-gray-7">
								{{ dateTimeLabel(row.last_active) }}
							</td>
							<td
								v-for="session in sessions"
								:key="session.key"
								:data-session-key="session.key"
								data-testid="session-cell"
								class="px-3 py-2 align-top text-p-sm"
							>
								<template v-if="session.kind === 'lesson'">
									<div class="flex items-center gap-1.5">
										<span
											v-if="lessonStatus(row, session) === 'complete'"
											class="lucide-circle-check size-4 shrink-0 text-ink-green-8"
											aria-hidden="true"
										/>
										<span
											v-else-if="lessonStatus(row, session) === 'partial'"
											class="lucide-circle-dashed size-4 shrink-0 text-ink-amber-5"
											aria-hidden="true"
										/>
										<span
											v-else
											class="lucide-minus size-4 shrink-0 text-ink-gray-4"
											aria-hidden="true"
										/>
										<span
											v-if="lessonMainLabel(row, session)"
											class="text-ink-gray-7"
										>
											{{ lessonMainLabel(row, session) }}
										</span>
									</div>
									<div
										v-if="lessonCellLines(row, session).length"
										class="flex flex-col text-p-xs text-ink-gray-6"
									>
										<span
											v-for="(line, index) in lessonCellLines(row, session)"
											:key="index"
										>
											{{ line }}
										</span>
									</div>
								</template>
								<template v-else>
									<span :class="liveClassTheme(row, session)">
										{{ liveClassLabel(row, session) }}
									</span>
								</template>
							</td>
							<template v-if="isCourse">
								<td class="px-3 py-2 align-top text-p-sm text-ink-gray-7">
									{{ lessonsDoneOf(row) }}
								</td>
								<td class="px-3 py-2 align-top text-p-sm text-ink-gray-7">
									{{ percentOf(row) }}
								</td>
								<td
									v-for="columnKey in COMPLETION_COLUMN_KEYS.slice(2)"
									:key="columnKey"
									:data-completion="columnKey"
									class="px-3 py-2 align-top text-p-sm text-ink-gray-7"
								>
									{{ completionValue(columnKey, row) }}
								</td>
							</template>
							<template v-else>
								<td
									data-testid="attendance-cell"
									:class="attendanceTheme(row)"
									class="px-3 py-2 align-top text-p-sm"
								>
									{{ attendanceOf(row) }}
								</td>
								<template v-for="course in courses" :key="course.name">
									<td class="px-3 py-2 align-top text-p-sm text-ink-gray-7">
										{{ lessonsDoneOf(row, course.name) }}
									</td>
									<td class="px-3 py-2 align-top text-p-sm text-ink-gray-7">
										{{ percentOf(row, course.name) }}
									</td>
									<td
										v-for="columnKey in COMPLETION_COLUMN_KEYS.slice(2)"
										:key="`${course.name}-${columnKey}`"
										:data-completion="`${course.name}-${columnKey}`"
										class="px-3 py-2 align-top text-p-sm text-ink-gray-7"
									>
										{{ completionValue(columnKey, row, course.name) }}
									</td>
								</template>
							</template>
						</tr>
					</tbody>
				</table>
			</div>

			<footer
				v-if="total"
				class="flex shrink-0 items-center gap-3 border-t border-outline-gray-1 px-6 py-3"
			>
				<span
					data-testid="report-range"
					class="text-sm tabular-nums text-ink-gray-6"
				>
					{{ rangeText }}
				</span>
				<div class="ms-auto flex gap-2">
					<Button
						variant="subtle"
						data-testid="report-prev"
						:label="__('Previous')"
						:disabled="!hasPreviousPage"
						@click="goTo(start - TRAINING_REPORT_PAGE_LENGTH)"
					/>
					<Button
						variant="subtle"
						data-testid="report-next"
						:label="__('Next')"
						:disabled="!hasNextPage"
						@click="goTo(start + TRAINING_REPORT_PAGE_LENGTH)"
					/>
				</div>
			</footer>
		</div>
	</Dialog>
</template>

<script setup lang="ts">
import {
	Button,
	Dialog,
	Dropdown,
	LoadingIndicator,
	TextInput,
	createResource,
	toast,
} from 'frappe-ui'
import { computed, ref, watch } from 'vue'
import {
	COMPLETION_COLUMN_KEYS,
	TRAINING_REPORT_EXPORT_METHOD,
	TRAINING_REPORT_METHOD,
	TRAINING_REPORT_PAGE_LENGTH,
	assessmentLabel,
	dateLabel,
	dateTimeLabel,
	lessonCellLabel,
	lessonsDoneLabel,
	liveClassCellLabel,
	progressOf,
	reportError,
	sessionGroups,
	watchMinutesLabel,
} from '@/components/Settings/Organisation/sessionReport'
import type {
	CompletionColumnKey,
	ReportFormat,
	ReportLessonCell,
	ReportLiveClassCell,
	ReportOrder,
	ReportRow,
	ReportSession,
	ReportSessionCell,
	ReportSortKey,
	TrainingReport,
	TrainingType,
} from '@/components/Settings/Organisation/sessionReport'
import { downloadMethodFile } from '@/utils/dashboard/export'

/**
 * Settings: the session report of one training. Every person of the training
 * against every session of it — a column per lesson and live class under
 * their group headings, the completion figures after them — paged and
 * ordered by the server, with the same report as a workbook behind Export.
 * The parent owns the open state and hands over the training; the dialog
 * fetches for itself.
 */

const props = defineProps<{
	open: boolean
	trainingType: TrainingType
	training: string
}>()

const emit = defineEmits<{ close: [] }>()

// The Dialog asks whether to close; the parent owns the open state, so the
// answer goes out as an event rather than a write into the prop.
const onOpenChange = (value: boolean): void => {
	if (!value) emit('close')
}

const report = createResource({
	url: TRAINING_REPORT_METHOD,
	method: 'GET',
}) as {
	loading: boolean
	submit: (params: Record<string, unknown>) => Promise<TrainingReport | null>
}

const title = ref('')
const sessions = ref<ReportSession[]>([])
const courses = ref<TrainingReport['courses']>([])
const rows = ref<ReportRow[]>([])
const total = ref(0)
const start = ref(0)
const search = ref('')
const sort = ref<{ key: ReportSortKey; order: ReportOrder } | null>(null)
// The training kind the loaded report answers for, which decides the
// completion columns; the props only choose what is asked for.
const loadedType = ref<TrainingType | null>(null)
const loaded = ref(false)
const loadError = ref('')

const isCourse = computed(() => loadedType.value !== 'batch')

// Switching the search, the sort or the page while a request is out starts
// another; whichever answers last must not put its rows under the newest one.
let loads = 0

const fetchPage = async (offset: number): Promise<void> => {
	const load = ++loads
	const params: Record<string, unknown> = {
		training_type: props.trainingType,
		training: props.training,
		start: offset,
		page_length: TRAINING_REPORT_PAGE_LENGTH,
	}
	const term = search.value.trim()
	if (term) params.search = term
	if (sort.value) {
		params.order_by = sort.value.key
		params.order = sort.value.order
	}
	try {
		const data = await report.submit(params)
		if (load !== loads || !data) return
		title.value = data.title
		loadedType.value = data.training_type
		total.value = data.total
		sessions.value = data.sessions
		courses.value = data.courses
		rows.value = data.rows
		start.value = offset
		loadError.value = ''
		loaded.value = true
	} catch (error) {
		if (load !== loads) return
		loadError.value = reportError(error, __('Could not load the report'))
		rows.value = []
		total.value = 0
	}
}

// Resetting while closed, not while opening, so the search watcher does not
// send a second request behind the first page. Immediate, so a parent that
// mounts the dialog already open still gets its first page.
watch(
	() => props.open,
	(isOpen) => {
		if (isOpen) {
			fetchPage(0)
			return
		}
		loads++
		search.value = ''
		sort.value = null
		title.value = ''
		loadedType.value = null
		total.value = 0
		start.value = 0
		rows.value = []
		sessions.value = []
		courses.value = []
		loaded.value = false
		loadError.value = ''
	},
	{ immediate: true }
)

// The box itself debounces, so this runs once per settled term.
watch(search, (term, previous) => {
	if (!props.open || term === previous) return
	fetchPage(0)
})

// Sorting is a three-step walk: ascending, descending, then back to the
// server's own order. Every step restarts at the first page.
const cycleSort = (key: ReportSortKey): void => {
	if (sort.value?.key !== key) {
		sort.value = { key, order: 'asc' }
	} else if (sort.value.order === 'asc') {
		sort.value = { key, order: 'desc' }
	} else {
		sort.value = null
	}
	fetchPage(0)
}

const sortOrder = (key: ReportSortKey): ReportOrder | null =>
	sort.value?.key === key ? sort.value.order : null

const ariaSort = (key: ReportSortKey): 'ascending' | 'descending' | 'none' => {
	const order = sortOrder(key)
	return order === 'asc'
		? 'ascending'
		: order === 'desc'
		? 'descending'
		: 'none'
}

const sortArrowClass = (key: ReportSortKey): string =>
	sortOrder(key) === 'asc' ? 'lucide-arrow-up' : 'lucide-arrow-down'

const goTo = (offset: number): void => {
	if (offset < 0) return
	fetchPage(offset)
}

const hasPreviousPage = computed(() => start.value > 0)
const hasNextPage = computed(
	() => start.value + rows.value.length < total.value
)

const rangeText = computed(() =>
	__('Showing {0}–{1} of {2}').format(
		String(start.value + 1),
		String(start.value + rows.value.length),
		total.value.toLocaleString('en-IN')
	)
)

const titleText = computed(() =>
	title.value
		? __('{0} — session report').format(title.value)
		: __('Session report')
)

const sessionColumnGroups = computed(() => sessionGroups(sessions.value))

// A second header row is needed when anything sits under a group heading:
// the sessions, or a batch's five columns per course.
const hasSecondHeaderRow = computed(
	() =>
		sessions.value.length > 0 || (!isCourse.value && courses.value.length > 0)
)

const completionColumnLabel = (key: CompletionColumnKey): string => {
	switch (key) {
		case 'lessons_done':
			return __('Lessons done')
		case 'progress':
			return __('Progress')
		case 'completed_on':
			return __('Completed on')
		case 'certificate':
			return __('Certificate')
		default:
			return __('Expires')
	}
}

// The session cells below, read by flat helpers so the template carries no
// narrowing of its own. A session a row says nothing about reads as not
// started, which is what has not been touched.
const cellOf = (
	row: ReportRow,
	session: ReportSession
): ReportSessionCell | null => row.sessions[session.key] ?? null

const lessonCellOf = (
	row: ReportRow,
	session: ReportSession
): ReportLessonCell | null => {
	if (session.kind !== 'lesson') return null
	const cell = cellOf(row, session)
	return cell ? (cell as ReportLessonCell) : null
}

const liveClassCellOf = (
	row: ReportRow,
	session: ReportSession
): ReportLiveClassCell | null => {
	if (session.kind !== 'live_class') return null
	const cell = cellOf(row, session)
	return cell ? (cell as ReportLiveClassCell) : null
}

const lessonStatus = (
	row: ReportRow,
	session: ReportSession
): ReportLessonCell['status'] | null =>
	lessonCellOf(row, session)?.status ?? null

const lessonMainLabel = (row: ReportRow, session: ReportSession): string => {
	const cell = lessonCellOf(row, session)
	return cell ? lessonCellLabel(cell) : ''
}

const lessonCellLines = (row: ReportRow, session: ReportSession): string[] => {
	const cell = lessonCellOf(row, session)
	if (!cell) return []
	const lines = (cell.assessments ?? []).map((assessment) =>
		assessmentLabel(assessment)
	)
	const watched = watchMinutesLabel(cell.watch_minutes)
	if (watched) lines.push(watched)
	return lines
}

const liveClassLabel = (row: ReportRow, session: ReportSession): string => {
	const cell = liveClassCellOf(row, session)
	return cell ? liveClassCellLabel(cell, session.duration) : '—'
}

const liveClassTheme = (row: ReportRow, session: ReportSession): string => {
	const cell = liveClassCellOf(row, session)
	if (!cell) return 'text-ink-gray-6'
	if (cell.status === 'attended') return 'text-ink-green-8'
	return cell.status === 'absent' ? 'text-ink-red-5' : 'text-ink-gray-6'
}

const lessonsDoneOf = (row: ReportRow, course?: string): string => {
	const progress = progressOf(row, course)
	return progress ? lessonsDoneLabel(progress) : '—'
}

const percentOf = (row: ReportRow, course?: string): string => {
	const progress = progressOf(row, course)
	return progress ? `${progress.percent}%` : '—'
}

const completionValue = (
	key: CompletionColumnKey,
	row: ReportRow,
	course?: string
): string => {
	const progress = progressOf(row, course)
	if (!progress) return '—'
	if (key === 'completed_on') return dateLabel(progress.completed_on)
	// The server names the certificate's record; whether one is held is the question here.
	if (key === 'certificate') return progress.certificate ? __('Yes') : '—'
	return dateLabel(progress.certificate_expires)
}

const attendanceOf = (row: ReportRow): string =>
	row.attendance
		? __('{0} of {1}').format(row.attendance.attended, row.attendance.held)
		: '—'

// A member who sat through everything reads green; one who missed a held
// class reads red, until they are ahead of the classes held so far.
const attendanceTheme = (row: ReportRow): string => {
	if (!row.attendance) return 'text-ink-gray-6'
	return row.attendance.attended >= row.attendance.held
		? 'text-ink-green-8'
		: 'text-ink-red-5'
}

const exporting = ref(false)

const exportOptions = computed(() => [
	{
		label: __('Excel'),
		icon: 'lucide-file-spreadsheet',
		onClick: () => runExport('xlsx'),
	},
	{
		label: __('CSV'),
		icon: 'lucide-file-text',
		onClick: () => runExport('csv'),
	},
])

const runExport = async (format: ReportFormat): Promise<void> => {
	if (exporting.value) return
	exporting.value = true
	const params: Record<string, string> = {
		training_type: props.trainingType,
		training: props.training,
		file_format: format,
	}
	const term = search.value.trim()
	if (term) params.search = term
	if (sort.value) {
		params.order_by = sort.value.key
		params.order = sort.value.order
	}
	try {
		// Named from the training's title, the way downloadCourseReport names
		// the course's workbook from its own name.
		const name = (title.value || props.training).replace(
			/[^A-Za-z0-9_-]+/g,
			'-'
		)
		await downloadMethodFile(
			TRAINING_REPORT_EXPORT_METHOD,
			params,
			`${name}-session-report.${format}`
		)
	} catch (error) {
		toast.error(reportError(error, __('Could not export the report')))
		console.error(error)
	} finally {
		exporting.value = false
	}
}
</script>
