import { call } from 'frappe-ui'
import dayjs from '@/utils/dayjs'
import { request, save } from '@/utils/dashboard/export'
import type { BadgeTheme, SettingsListBadge } from '@/types'

/**
 * Settings > Organisation progress: one dashboard call for the counts, one
 * paged call for the member × course grid, the bulk certificate issue, the
 * organisation's nudge switches, and the two file exports. The page and its
 * two children (OrganisationProgressGrid.vue, OrganisationNudgeSettings.vue)
 * read everything through this module.
 *
 * Every translated string is produced inside a function: `__` is installed
 * on window after main.js finishes importing the settings tree, so a
 * `__()` call at module scope would throw.
 */

export const ORG_DASHBOARD_METHOD =
	'lms.lms.dashboard.organisation.get_organisation_dashboard'

export const ORG_PROGRESS_METHOD =
	'lms.lms.dashboard.organisation.get_organisation_progress'

export const ORG_ISSUE_METHOD =
	'lms.lms.organisation_certificates.issue_organisation_certificates'

export const ORG_NUDGES_METHOD = 'lms.lms.nudges.set_organisation_nudges'

export const ORG_PROGRESS_EXPORT_METHOD =
	'lms.lms.dashboard.organisation.export_organisation_progress'

export const ORG_RECORDS_EXPORT_METHOD =
	'lms.lms.organisation_certificates.export_organisation_records'

/** Rows a page of the grid holds, the settings lists' size. */
export const PROGRESS_PAGE_LENGTH = 50

export interface OrganisationMemberCounts {
	total: number
	signed_in: number
	never_signed_in: number
	active_7d: number
	stalled: number
	completed: number
	certified: number
}

export interface OrganisationCourseSummary {
	name: string
	title: string
	enrolled: number
	started: number
	completed: number
	certified: number
	total_lessons: number
}

export interface OrganisationCertificateCounts {
	valid: number
	expiring_90d: number
	expired: number
}

/** What `set_organisation_nudges` stores; the Check fields are ints. */
export interface OrganisationNudges {
	never_signed_in: 0 | 1
	after_days: number
	stalled: 0 | 1
	interval_days: number
	weekly_digest: 0 | 1
	expiring_certificates?: 0 | 1
}

export interface OrganisationDashboard {
	organisation: string
	organisation_name: string
	members: OrganisationMemberCounts
	courses: OrganisationCourseSummary[]
	certificates: OrganisationCertificateCounts
	nudges: OrganisationNudges
}

export type ProgressStage =
	| 'never_signed_in'
	| 'not_started'
	| 'not_enrolled'
	| 'in_progress'
	| 'stalled'
	| 'completed'
	| 'certified'

/** The stages the stage filter offers, in the order the filter lists them. */
export const PROGRESS_STAGES: ProgressStage[] = [
	'never_signed_in',
	'not_started',
	'not_enrolled',
	'in_progress',
	'stalled',
	'completed',
	'certified',
]

export interface CourseProgress {
	enrolled: boolean
	lessons_completed: number
	total_lessons: number
	percent: number | null
	completed_on: string | null
	certificate: string | null
	certificate_expires: string | null
}

export interface OrganisationProgressRow {
	member: string
	member_name: string
	role: string
	stage: ProgressStage
	last_login: string | null
	last_active: string | null
	last_nudge: string | null
	mobile_no: string | null
	/** One entry for every course of the organisation; `enrolled` says whether the member is in it. */
	progress: Record<string, CourseProgress>
}

export interface OrganisationProgressResult {
	total: number
	/** The grid's course columns, in the order the server lists them. */
	courses: string[]
	rows: OrganisationProgressRow[]
}

export interface ProgressQuery {
	organisation: string
	course?: string
	stage?: ProgressStage
	search?: string
	start: number
	page_length: number
	order_by?: string
	order?: 'asc' | 'desc'
}

export interface IssueCertificatesResult {
	issued: number
	skipped: number
}

export const getDashboard = (
	organisation: string,
): Promise<OrganisationDashboard> =>
	call(ORG_DASHBOARD_METHOD, { organisation })

export const getProgress = (
	query: ProgressQuery,
): Promise<OrganisationProgressResult> => call(ORG_PROGRESS_METHOD, query)

export const issueCertificates = (
	organisation: string,
	course: string,
): Promise<IssueCertificatesResult> =>
	call(ORG_ISSUE_METHOD, { organisation, course })

/** The switches, under the names the settings carry on the document. */
export const setNudges = (
	organisation: string,
	nudges: OrganisationNudges,
): Promise<OrganisationNudges> =>
	call(ORG_NUDGES_METHOD, {
		organisation,
		nudge_never_signed_in: nudges.never_signed_in,
		nudge_after_days: nudges.after_days,
		nudge_stalled: nudges.stalled,
		nudge_interval_days: nudges.interval_days,
		weekly_digest: nudges.weekly_digest,
		nudge_expiring_certificates: nudges.expiring_certificates,
	})

// Stages
// ------

export const stageLabel = (stage: ProgressStage): string =>
	__(
		{
			never_signed_in: 'Never signed in',
			not_started: 'Not started',
			not_enrolled: 'Not enrolled',
			in_progress: 'In progress',
			stalled: 'Stalled',
			completed: 'Completed',
			certified: 'Certified',
		}[stage],
	)

/** Red for the unreachable, amber for the stalled, green for a finish. */
const STAGE_THEMES: Record<ProgressStage, BadgeTheme> = {
	never_signed_in: 'red',
	not_started: 'gray',
	not_enrolled: 'gray',
	in_progress: 'blue',
	stalled: 'amber',
	completed: 'green',
	certified: 'green',
}

export const stageBadge = (stage: ProgressStage): SettingsListBadge => ({
	label: stageLabel(stage),
	theme: STAGE_THEMES[stage],
})

// Sorting
// -------

export interface ProgressSort {
	/** A server `order_by` key: a field, or `progress:<course name>`. */
	key: string
	order: 'asc' | 'desc'
}

/** The `order_by` key of a course column. */
export const progressOrderKey = (course: string): string => `progress:${course}`

/**
 * The three-state cycle the grid sorts in: first click ascending, second
 * descending, third back to the server's own order (no sort at all). The
 * two-state `nextSort` of `@/utils/sort` has no third state to return to;
 * this grid does.
 */
export const cycleSort = (
	current: ProgressSort | null,
	key: string,
): ProgressSort | null => {
	if (current?.key !== key) return { key, order: 'asc' }
	if (current.order === 'asc') return { key, order: 'desc' }
	return null
}

// Reading the grid
// ----------------

/** The member's cell for a course, or null when the row names no entry. */
export const courseProgress = (
	row: OrganisationProgressRow,
	course: string,
): CourseProgress | null => row.progress?.[course] ?? null

export const isEnrolled = (cell: CourseProgress | null): boolean =>
	Boolean(cell?.enrolled)

export const DATETIME_FORMAT = 'DD/MM/YYYY HH:mm'
export const DATE_FORMAT = 'DD/MM/YYYY'

/** `DD/MM/YYYY HH:mm`, or the empty string when the member has no date. */
export const formatDateTime = (value: string | null): string =>
	value ? dayjs(value).format(DATETIME_FORMAT) : ''

export const formatDate = (value: string | null): string =>
	value ? dayjs(value).format(DATE_FORMAT) : ''

/** The dash a cell draws when there is nothing to read. */
export const NO_VALUE = '–'

// Exports
// -------

export type ExportFormat = 'xlsx' | 'csv'

export interface ProgressExportParams {
	organisation: string
	course?: string
	stage?: ProgressStage
	search?: string
	order_by?: string
	order?: 'asc' | 'desc'
}

/** The full URL a GET asks for the file with, query included. */
export const exportMethodUrl = (
	method: string,
	params: Record<string, string>,
): string => `/api/method/${method}?${new URLSearchParams(params).toString()}`

/** The applied filters travel with the export, the sort included. */
export const progressExportUrl = (
	params: ProgressExportParams,
	file_format: ExportFormat,
): string => {
	const query: Record<string, string> = { organisation: params.organisation }
	if (params.course) query.course = params.course
	if (params.stage) query.stage = params.stage
	if (params.search) query.search = params.search
	if (params.order_by) {
		query.order_by = params.order_by
		query.order = params.order ?? 'asc'
	}
	query.file_format = file_format
	return exportMethodUrl(ORG_PROGRESS_EXPORT_METHOD, query)
}

export const recordsExportUrl = (
	organisation: string,
	file_format: ExportFormat,
): string =>
	exportMethodUrl(ORG_RECORDS_EXPORT_METHOD, {
		organisation,
		file_format,
	})

const fileSlug = (name: string): string =>
	name.replace(/[^A-Za-z0-9_-]+/g, '-') || 'organisation'

/** The progress grid of every matching member, not just the page on screen. */
export const downloadProgressExport = async (
	organisationName: string,
	params: ProgressExportParams,
	file_format: ExportFormat,
): Promise<void> => {
	const response = await request(progressExportUrl(params, file_format))
	save(
		await response.blob(),
		`${fileSlug(organisationName)}-progress.${file_format}`,
	)
}

/** One row per certificate of the organisation. */
export const downloadRecordsExport = async (
	organisationName: string,
	organisation: string,
	file_format: ExportFormat,
): Promise<void> => {
	const response = await request(recordsExportUrl(organisation, file_format))
	save(
		await response.blob(),
		`${fileSlug(organisationName)}-certificates.${file_format}`,
	)
}
