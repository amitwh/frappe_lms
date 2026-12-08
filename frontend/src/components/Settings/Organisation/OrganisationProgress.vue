<template>
	<SettingsLayout :title="title" :description="description">
		<template #header-actions>
			<Select
				v-if="!refused && orgOptions.length > 1"
				v-model="organisation"
				:options="orgOptions"
				:aria-label="__('Organisation')"
				data-testid="progress-org-select"
				class="w-44"
			/>
			<Dropdown
				v-if="!refused && dashboard"
				data-testid="progress-export"
				:options="exportOptions"
				:button="{
					label: __('Export'),
					variant: 'subtle',
					iconLeft: 'lucide-download',
				}"
			/>
		</template>

		<div
			v-if="refused"
			data-testid="progress-refusal"
			class="text-p-base text-ink-gray-6"
		>
			{{ __('You do not have an organisation role.') }}
		</div>
		<div
			v-else-if="loadFailed"
			data-testid="progress-error"
			class="flex items-center gap-3 text-p-base text-ink-gray-6"
		>
			{{ __('Could not load the dashboard.') }}
			<Button variant="subtle" :label="__('Retry')" @click="reloadViews" />
		</div>
		<div
			v-else-if="!orgOptions.length && !loading"
			data-testid="progress-no-org"
			class="text-p-base text-ink-gray-6"
		>
			{{ __('No organisation to report on.') }}
		</div>
		<template v-else>
			<DashboardKpiCards :kpis="kpis" :loading="!dashboard" />
			<div
				v-if="!dashboard"
				data-testid="progress-loading"
				class="mt-6 flex flex-col gap-3"
				aria-hidden="true"
			>
				<Skeleton class="h-10 w-full rounded-2" />
				<Skeleton class="h-10 w-full rounded-2" />
				<Skeleton class="h-10 w-2/3 rounded-2" />
			</div>
			<template v-else>
				<div
					v-if="!dashboard.courses.length"
					data-testid="progress-empty"
					class="mt-6 text-p-base text-ink-gray-6"
				>
					{{ __('This organisation owns no course yet.') }}
				</div>
				<template v-else>
					<div class="mt-6 flex flex-wrap items-center gap-2">
						<FormControl
							v-model="courseFilter"
							type="select"
							:options="courseOptions"
							:aria-label="__('Course')"
							data-testid="progress-course-filter"
							class="w-52"
							@update:model-value="refilter"
						/>
						<FormControl
							v-model="stageFilter"
							type="select"
							:options="stageOptions"
							:aria-label="__('Stage')"
							data-testid="progress-stage-filter"
							class="w-44"
							@update:model-value="refilter"
						/>
						<FormControl
							v-model="search"
							type="text"
							:debounce="300"
							:placeholder="__('Search')"
							:aria-label="__('Search')"
							data-testid="progress-search"
							class="w-64"
							@update:model-value="refilter"
						>
							<template #prefix>
								<span class="lucide-search size-4 text-ink-gray-5" />
							</template>
						</FormControl>
					</div>
					<div class="mt-4">
						<OrganisationProgressGrid
							:rows="progressRows"
							:courses="gridCourses"
							:organisation="organisation"
							:sort="sort"
							@update:sort="onSort"
							@issued="reloadViews"
							@open-session-report="sessionReport = $event"
						/>
					</div>
					<div
						v-if="total"
						class="mt-4 flex items-center gap-3"
						data-testid="progress-paging"
					>
						<span class="text-p-sm text-ink-gray-6" aria-live="polite">
							{{ showingLabel }}
						</span>
						<Button
							variant="ghost"
							icon="lucide-chevron-left"
							:aria-label="__('Previous')"
							:disabled="start === 0 || loadingGrid"
							data-testid="progress-prev"
							@click="goTo(start - PROGRESS_PAGE_LENGTH)"
						/>
						<Button
							variant="ghost"
							icon="lucide-chevron-right"
							:aria-label="__('Next')"
							:disabled="!hasNext || loadingGrid"
							data-testid="progress-next"
							@click="goTo(start + PROGRESS_PAGE_LENGTH)"
						/>
					</div>
				</template>
				<OrganisationNudgeSettings
					:organisation="organisation"
					:nudges="dashboard?.nudges"
				/>
			</template>
		</template>
	</SettingsLayout>
	<!-- The grid names the training; the dialog fetches the report for itself. -->
	<SessionReportDialog
		v-if="sessionReport"
		open
		:training-type="sessionReport.trainingType"
		:training="sessionReport.training"
		@close="sessionReport = null"
	/>
</template>

<script setup lang="ts">
import {
	Button,
	Dropdown,
	FormControl,
	Select,
	Skeleton,
	toast,
} from 'frappe-ui'
import type { FrappeResourceError } from 'frappe-ui'
import { computed, onMounted, ref, watch } from 'vue'
import SettingsLayout from '@/components/Layouts/settings/desktop/SettingsLayout.vue'
import DashboardKpiCards from '@/components/Dashboard/DashboardKpiCards.vue'
import OrganisationProgressGrid from '@/components/Settings/Organisation/OrganisationProgressGrid.vue'
import OrganisationNudgeSettings from '@/components/Settings/Organisation/OrganisationNudgeSettings.vue'
import SessionReportDialog from '@/components/Settings/Organisation/SessionReportDialog.vue'
import {
	getMembers,
	isPermissionError,
	organisationOptions,
	orgMemberError,
} from '@/components/Settings/Organisation/organisation'
import {
	downloadProgressExport,
	downloadRecordsExport,
	getDashboard,
	getProgress,
	PROGRESS_PAGE_LENGTH,
	PROGRESS_STAGES,
	stageLabel,
} from '@/components/Settings/Organisation/progress'
import type {
	OrganisationDashboard,
	OrganisationProgressResult,
	ProgressExportParams,
	ProgressQuery,
	ProgressSort,
	ProgressStage,
} from '@/components/Settings/Organisation/progress'
import { formatCount } from '@/utils/analytics'
import type { DashboardKpi, DropdownOption, SelectOption } from '@/types'

// Settings > Organisation progress: every member of a client organisation
// against every course the organisation owns. The counts come from one
// dashboard call, the grid from a paged one the filters and the sort drive,
// and the writes are the bulk certificate issue on a course column and the
// organisation's nudge switches below the grid. The organisations the caller
// may see are the sibling members screen's; three files per page (config
// lives in settings.ts, page, grid, nudge card), like Members.

const props = defineProps<{ label: string }>()

// The organisation on show, from the sibling members screen's list.
const orgOptions = ref<SelectOption[]>([])
const organisation = ref('')

const dashboard = ref<OrganisationDashboard | null>(null)
const grid = ref<OrganisationProgressResult | null>(null)

const loading = ref(false)
const loadingGrid = ref(false)
const refused = ref(false)
const loadFailed = ref(false)

const title = computed(
	() => dashboard.value?.organisation_name || __(props.label)
)
const description = __(
	'Every member of the organisation against every course it owns.'
)

// Loading, then switching

onMounted(async () => {
	try {
		const result = await getMembers()
		refused.value = false
		orgOptions.value = organisationOptions(result.members ?? [])
		organisation.value = orgOptions.value[0]?.value ?? ''
	} catch (error) {
		if (isPermissionError(error)) refused.value = true
		else handleLoadError(error, __('Could not load the members'))
	}
})

// A switch shows the other organisation from scratch: filters and sort were
// answered for the previous one, and nothing is remembered across the switch.
watch(organisation, (value, previous) => {
	if (!value || value === previous) return
	dashboard.value = null
	grid.value = null
	resetFilters()
	loadViews()
})

// Errors

const handleLoadError = (error: unknown, fallback: string): void => {
	if (isPermissionError(error)) {
		refused.value = true
		return
	}
	loadFailed.value = true
	toast.error(orgMemberError(error as FrappeResourceError, fallback))
	console.error(error)
}

// The two reads

const loadDashboard = async (): Promise<void> => {
	try {
		dashboard.value = await getDashboard(organisation.value)
	} catch (error) {
		handleLoadError(error, __('Could not load the dashboard'))
	}
}

const loadGrid = async (): Promise<void> => {
	loadingGrid.value = true
	try {
		grid.value = await getProgress(gridQuery())
	} catch (error) {
		handleLoadError(error, __('Could not load the progress'))
	} finally {
		loadingGrid.value = false
	}
}

const reloadViews = async (): Promise<void> => {
	loadFailed.value = false
	await Promise.all([loadDashboard(), loadGrid()])
}

const loadViews = async (): Promise<void> => {
	loading.value = true
	try {
		await reloadViews()
	} finally {
		loading.value = false
	}
}

// KPI cards

const kpis = computed<DashboardKpi[]>(() => {
	const data = dashboard.value
	if (!data) return []
	const members = data.members
	const share = (count: number): string =>
		String(members.total ? Math.round((count / members.total) * 100) : 0)
	return [
		{
			key: 'members',
			title: __('Members'),
			value: members.total,
			delta: null,
			fallbackCaption: __('{0} signed in').format(
				formatCount(members.signed_in)
			),
		},
		{
			key: 'never-signed-in',
			title: __('Never signed in'),
			value: members.never_signed_in,
			delta: null,
			fallbackCaption: __('{0}% of members').format(
				share(members.never_signed_in)
			),
		},
		{
			key: 'stalled',
			title: __('Stalled'),
			value: members.stalled,
			delta: null,
			fallbackCaption: __('{0}% of members').format(share(members.stalled)),
		},
		{
			key: 'certificates',
			title: __('Certificates'),
			value: data.certificates.valid,
			delta: null,
			fallbackCaption: __('{0} expiring within 90 days · {1} expired').format(
				formatCount(data.certificates.expiring_90d),
				formatCount(data.certificates.expired)
			),
		},
	]
})

// Filters

const courseFilter = ref('')
const stageFilter = ref<'' | ProgressStage>('')
const search = ref('')
const sort = ref<ProgressSort | null>(null)
/** The training whose session report is open, or none. */
const sessionReport = ref<{
	trainingType: 'course' | 'batch'
	training: string
} | null>(null)
const start = ref(0)

const courseOptions = computed<SelectOption[]>(() => [
	{ label: __('All courses'), value: '' },
	...(dashboard.value?.courses ?? []).map((course) => ({
		label: course.title,
		value: course.name,
	})),
])

const stageOptions = computed<SelectOption[]>(() => [
	{ label: __('All'), value: '' },
	...PROGRESS_STAGES.map((stage) => ({
		label: stageLabel(stage),
		value: stage,
	})),
])

const resetFilters = (): void => {
	courseFilter.value = ''
	stageFilter.value = ''
	search.value = ''
	sort.value = null
	start.value = 0
}

// A filter change restarts the list at its first page.
const refilter = (): void => {
	start.value = 0
	loadGrid()
}

const onSort = (next: ProgressSort | null): void => {
	sort.value = next
	start.value = 0
	loadGrid()
}

const gridQuery = (): ProgressQuery => {
	const query: ProgressQuery = {
		organisation: organisation.value,
		start: start.value,
		page_length: PROGRESS_PAGE_LENGTH,
	}
	if (courseFilter.value) query.course = courseFilter.value
	if (stageFilter.value) query.stage = stageFilter.value
	const term = search.value.trim()
	if (term) query.search = term
	if (sort.value) {
		query.order_by = sort.value.key
		query.order = sort.value.order
	}
	return query
}

// The grid

const progressRows = computed(() => grid.value?.rows ?? [])

/** The columns the server listed this round, named by the dashboard. */
const gridCourses = computed(() =>
	(grid.value?.courses ?? []).map((name) => ({
		name,
		title: courseTitle(name),
	}))
)

const courseTitle = (name: string): string =>
	dashboard.value?.courses.find((course) => course.name === name)?.title ?? name

// Paging

const total = computed(() => grid.value?.total ?? 0)
const hasNext = computed(() => start.value + PROGRESS_PAGE_LENGTH < total.value)

const showingLabel = computed(() =>
	__('Showing {0}–{1} of {2}').format(
		formatCount(start.value + 1),
		formatCount(Math.min(start.value + PROGRESS_PAGE_LENGTH, total.value)),
		formatCount(total.value)
	)
)

const goTo = (next: number): void => {
	start.value = Math.max(0, next)
	loadGrid()
}

// Exports

const exporting = ref(false)

const currentExportParams = (): ProgressExportParams => {
	const params: ProgressExportParams = { organisation: organisation.value }
	if (courseFilter.value) params.course = courseFilter.value
	if (stageFilter.value) params.stage = stageFilter.value
	const term = search.value.trim()
	if (term) params.search = term
	if (sort.value) {
		params.order_by = sort.value.key
		params.order = sort.value.order
	}
	return params
}

const runExport = (download: () => Promise<void>): void => {
	if (exporting.value) return
	exporting.value = true
	download()
		.catch((error) => {
			toast.error(__('Could not export the file'))
			console.error(error)
		})
		.finally(() => {
			exporting.value = false
		})
}

const exportOptions = computed<DropdownOption[]>(() => [
	{
		label: __('Progress as Excel'),
		onClick: () =>
			withDashboard((data) =>
				runExport(() =>
					downloadProgressExport(
						data.organisation_name,
						currentExportParams(),
						'xlsx'
					)
				)
			),
	},
	{
		label: __('Progress as CSV'),
		onClick: () =>
			withDashboard((data) =>
				runExport(() =>
					downloadProgressExport(
						data.organisation_name,
						currentExportParams(),
						'csv'
					)
				)
			),
	},
	{
		label: __('Certificates as Excel'),
		onClick: () =>
			withDashboard((data) =>
				runExport(() =>
					downloadRecordsExport(
						data.organisation_name,
						data.organisation,
						'xlsx'
					)
				)
			),
	},
	{
		label: __('Certificates as CSV'),
		onClick: () =>
			withDashboard((data) =>
				runExport(() =>
					downloadRecordsExport(
						data.organisation_name,
						data.organisation,
						'csv'
					)
				)
			),
	},
])

const withDashboard = (run: (data: OrganisationDashboard) => void): void => {
	if (dashboard.value) run(dashboard.value)
}
</script>
