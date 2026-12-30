<template>
	<div class="min-w-0 overflow-x-auto">
		<List :columns="tracks" :row-height="ROW_HEIGHT_PX">
			<ListHeader class="sticky top-0 z-10 bg-surface-elevation-1">
				<template v-for="column in columns" :key="column.key">
					<ListHeaderCellSort
						v-if="!column.course"
						:direction="directionOf(column.key)"
						:class="STICKY_MEMBER"
						@click="onSort(column.key)"
					>
						{{ column.label }}
					</ListHeaderCellSort>
					<ListHeaderCell v-else :aria-sort="ariaSortOf(column.key)">
						<div
							class="flex min-w-0 items-center gap-1"
							:data-course="column.course.name"
						>
							<button
								type="button"
								data-testid="progress-course-sort"
								class="group flex min-w-0 items-center gap-1 rounded-4 text-sm-medium leading-tighter text-ink-gray-6"
								@click="onSort(column.key)"
							>
								<span class="truncate">{{ column.label }}</span>
								<span
									class="block size-3.5 shrink-0"
									:class="arrowClass(column.key)"
									aria-hidden="true"
								/>
							</button>
							<Button
								variant="ghost"
								size="sm"
								icon="lucide-clipboard-list"
								:label="__('Session report')"
								:tooltip="__('Session report')"
								data-testid="progress-session-report"
								@click="
									emit('open-session-report', {
										trainingType: 'course',
										training: column.course.name,
									})
								"
							/>
							<Button
								variant="ghost"
								size="sm"
								icon="lucide-award"
								:label="__('Issue certificates')"
								:tooltip="__('Issue certificates')"
								data-testid="progress-issue-certificates"
								@click="openIssue(column.course)"
							/>
						</div>
					</ListHeaderCell>
				</template>
			</ListHeader>
			<div role="rowgroup">
				<ListRows :items="displayRows" row-key="member" v-slot="{ item: row }">
					<ListRow>
						<ListCell :class="STICKY_MEMBER">
							<div class="flex min-w-0 flex-col">
								<a
									class="truncate text-p-base text-ink-gray-8 underline-offset-2 hover:underline"
									:href="safeUrl(recordUrl(row.member))"
									:title="__('Training record')"
								>
									{{ row.member_name }}
								</a>
								<span class="truncate text-p-sm text-ink-gray-6">
									{{ row.member }}
								</span>
							</div>
						</ListCell>
						<ListCell class="text-p-base text-ink-gray-6">
							{{ row.role }}
						</ListCell>
						<ListCell>
							<Badge :theme="stageBadge(row.stage).theme">
								{{ stageBadge(row.stage).label }}
							</Badge>
						</ListCell>
						<ListCell class="text-p-base text-ink-gray-6">
							{{
								row.last_login ? formatDateTime(row.last_login) : __('Never')
							}}
						</ListCell>
						<ListCell class="text-p-base text-ink-gray-6">
							{{ row.last_active ? formatDateTime(row.last_active) : NO_VALUE }}
						</ListCell>
						<ListCell class="text-p-base text-ink-gray-6">
							{{ row.last_nudge ? formatDateTime(row.last_nudge) : NO_VALUE }}
						</ListCell>
						<ListCell
							v-for="course in courses"
							:key="course.name"
							class="text-p-base text-ink-gray-6"
						>
							<div
								v-if="isEnrolled(row.cells[course.name])"
								class="flex min-w-0 flex-col gap-1"
							>
								<span class="text-p-base text-ink-gray-8">
									{{ formatPercent(row.cells[course.name]?.percent ?? 0) }}
								</span>
								<Progress
									:value="row.cells[course.name]?.percent ?? 0"
									size="sm"
								/>
								<span
									v-if="row.cells[course.name]?.certificate_expires"
									class="text-p-sm text-ink-gray-6"
								>
									{{
										__('Expires {0}').format(
											formatDate(
												row.cells[course.name]?.certificate_expires ?? null
											)
										)
									}}
								</span>
							</div>
							<span v-else>{{ NO_VALUE }}</span>
						</ListCell>
					</ListRow>
				</ListRows>
			</div>
		</List>
	</div>

	<Dialog v-model:open="issueOpen" :title="__('Issue certificates')" size="sm">
		<p class="text-p-base text-ink-gray-6">
			{{
				__(
					'Issue certificates to every member who finished {0} and holds none?'
				).format(issueCourse?.title ?? '')
			}}
		</p>
		<template #actions>
			<Button
				variant="subtle"
				:label="__('Cancel')"
				@click="issueOpen = false"
			/>
			<Button
				variant="solid"
				data-testid="progress-issue-confirm"
				:label="__('Issue')"
				:loading="issuing"
				@click="issue"
			/>
		</template>
	</Dialog>
</template>

<script setup lang="ts">
import { getLmsRoute } from '@/utils/basePath'
import { safeUrl } from '@/utils/safeUrl'

const recordUrl = (member: string) =>
	getLmsRoute(`training-record/${encodeURIComponent(member)}`)
import { Badge, Button, Dialog, Progress, toast } from 'frappe-ui'
import {
	List,
	ListCell,
	ListHeader,
	ListHeaderCell,
	ListHeaderCellSort,
	ListRow,
	ListRows,
} from 'frappe-ui/list'
import type { FrappeResourceError } from 'frappe-ui'
import { computed, ref } from 'vue'
import {
	formatDate,
	formatDateTime,
	NO_VALUE,
	progressOrderKey,
	cycleSort,
	courseProgress,
	isEnrolled,
	stageBadge,
	issueCertificates,
} from '@/components/Settings/Organisation/progress'
import type {
	CourseProgress,
	OrganisationProgressRow,
	ProgressSort,
} from '@/components/Settings/Organisation/progress'
import { orgMemberError } from '@/components/Settings/Organisation/organisation'
import { formatCount, formatPercent } from '@/utils/analytics'

// The member × course grid of Settings > Organisation progress, without the
// page around it. The server owns the order (the list is paged), so a header
// click only reports the sort it wants; the page asks for the list again.
// Each course column also carries the two writes a course offers here: the
// session report (emitted, nobody listens yet) and the bulk certificate
// issue, confirmed in place.

const ROW_HEIGHT_PX = 56
const COURSE_TRACK = '16rem'

// The member stays put while the grid scrolls sideways under it; opaque, or the
// columns passing beneath would show through the name.
const STICKY_MEMBER = 'sticky left-0 z-[5] bg-surface-elevation-1'

const props = defineProps<{
	rows: OrganisationProgressRow[]
	/** The grid's course columns, in the order the server listed them. */
	courses: { name: string; title: string }[]
	organisation: string
	sort: ProgressSort | null
}>()

const emit = defineEmits<{
	'update:sort': [ProgressSort | null]
	'open-session-report': [{ trainingType: 'course'; training: string }]
	issued: []
}>()

interface GridColumn {
	key: string
	label: string
	course?: { name: string; title: string }
}

const columns = computed<GridColumn[]>(() => [
	{ key: 'member_name', label: __('Member') },
	{ key: 'role', label: __('Role') },
	{ key: 'stage', label: __('Stage') },
	{ key: 'last_login', label: __('Last sign-in') },
	{ key: 'last_active', label: __('Last active') },
	{ key: 'last_nudge', label: __('Last nudged') },
	...props.courses.map((course) => ({
		key: progressOrderKey(course.name),
		label: course.title,
		course,
	})),
])

// Fixed tracks or `fr`s: the header and every row resolve their grid
// independently, so a content-sized track would let them drift apart. The member
// keeps a floor: in the settings dialog the fixed columns alone are wider than the
// panel, and a floor-less `fr` is squeezed to nothing, which hid every name.
const TRACK_WIDTHS: Record<string, string> = {
	member_name: 'minmax(13rem, 1.6fr)',
	role: '6rem',
	stage: '8.5rem',
	last_login: '9.5rem',
	last_active: '9.5rem',
	last_nudge: '9.5rem',
}

const tracks = computed(() =>
	// A course column holds its title beside two actions, so it is wider than a date.
	columns.value.map((column) => TRACK_WIDTHS[column.key] ?? COURSE_TRACK)
)

// The course cells read once per render, so a row's progress record is
// walked a single time instead of once per template reference.
const displayRows = computed(() =>
	props.rows.map((row) => ({
		...row,
		cells: Object.fromEntries(
			props.courses.map(({ name }) => [name, courseProgress(row, name)])
		) as Record<string, CourseProgress | null>,
	}))
)

// Sorting

const directionOf = (key: string): 'asc' | 'desc' | null =>
	props.sort?.key === key ? props.sort.order : null

const ariaSortOf = (key: string): 'ascending' | 'descending' | undefined => {
	const direction = directionOf(key)
	return direction
		? direction === 'asc'
			? 'ascending'
			: 'descending'
		: undefined
}

const arrowClass = (key: string): string => {
	const direction = directionOf(key)
	if (!direction)
		return 'lucide-arrow-up-down opacity-0 group-hover:opacity-100'
	return direction === 'asc' ? 'lucide-arrow-up' : 'lucide-arrow-down'
}

const onSort = (key: string): void =>
	emit('update:sort', cycleSort(props.sort, key))

// Issuing certificates

const issueOpen = ref(false)
const issueCourse = ref<{ name: string; title: string } | null>(null)
const issuing = ref(false)

const openIssue = (course: { name: string; title: string }): void => {
	issueCourse.value = course
	issueOpen.value = true
}

const issue = async (): Promise<void> => {
	if (!issueCourse.value || issuing.value) return
	issuing.value = true
	try {
		const { issued, skipped } = await issueCertificates(
			props.organisation,
			issueCourse.value.name
		)
		toast.success(
			__('Issued {0} certificates ({1} skipped)').format(
				formatCount(issued),
				formatCount(skipped)
			)
		)
		emit('issued')
		issueOpen.value = false
	} catch (error) {
		toast.error(
			orgMemberError(
				error as FrappeResourceError,
				__('Could not issue the certificates')
			)
		)
		console.error(error)
	} finally {
		issuing.value = false
	}
}
</script>
