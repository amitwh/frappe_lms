import dayjs from '@/utils/dayjs'

/**
 * The session report of one training — a course or a batch — as the dialog
 * `SessionReportDialog.vue` draws it: every person against every session of
 * the training, with what they did in each and whether they finished.
 *
 * `get_training_report` answers one page of rows plus the sessions and
 * courses the grid's columns are built from; `export_training_report`
 * answers the same report as a file. Both are GETs.
 *
 * Every translated string is produced inside a function, never at module
 * scope: `__` is installed on window only after main.js finishes importing.
 */

export const TRAINING_REPORT_METHOD =
	'lms.lms.dashboard.training_report.get_training_report'

export const TRAINING_REPORT_EXPORT_METHOD =
	'lms.lms.dashboard.training_report.export_training_report'

export const TRAINING_REPORT_PAGE_LENGTH = 50

export type TrainingType = 'course' | 'batch'

/** What an export answers with. */
export type ReportFormat = 'xlsx' | 'csv'

/** The columns a report may be ordered by; the server owns the order. */
export type ReportSortKey =
	| 'member_name'
	| 'last_active'
	| 'progress'
	| 'attendance'

export type ReportOrder = 'asc' | 'desc'

export interface ReportSession {
	key: string
	kind: 'lesson' | 'live_class'
	title: string
	/** The heading its column sits under: a chapter, or a course and chapter. */
	group: string
	date: string | null
	duration: number | null
	ended: boolean
}

export interface ReportCourse {
	name: string
	title: string
}

export interface ReportAssessment {
	type: 'quiz' | 'assignment' | 'exercise'
	status: 'passed' | 'failed' | 'to_review' | 'not_attempted'
	score: number | null
}

export interface ReportLessonCell {
	status: 'complete' | 'partial' | 'incomplete'
	/** When the lesson was last changed, for a complete one. */
	on: string | null
	watch_minutes: number | null
	assessments: ReportAssessment[]
}

export interface ReportLiveClassCell {
	status: 'attended' | 'absent' | 'pending'
	minutes: number | null
	joined_at: string | null
}

export type ReportSessionCell = ReportLessonCell | ReportLiveClassCell

/** One course's completion figures, as the progress grid reports them. */
export interface ReportProgress {
	lessons_completed: number
	total_lessons: number
	percent: number
	completed_on: string | null
	certificate: string | null
	certificate_expires: string | null
}

/** A batch's held and attended live classes. */
export interface ReportAttendance {
	held: number
	attended: number
	minutes: number
}

export interface ReportRow {
	member: string
	member_name: string
	email: string | null
	last_active: string | null
	/** A course's own figures; a batch reports one per course, keyed by name. */
	progress: ReportProgress | Record<string, ReportProgress>
	attendance: ReportAttendance | null
	/** The names of the certificates the member holds for the training's courses. */
	certificates: string[]
	sessions: Record<string, ReportSessionCell>
}

/** One page of the report, with the columns the grid is built from. */
export interface TrainingReport {
	training: string
	training_type: TrainingType
	title: string
	total: number
	sessions: ReportSession[]
	courses: ReportCourse[]
	rows: ReportRow[]
}

/** What a refused report call should say: the server's words when it has any. */
export const reportError = (error: unknown, fallback: string): string => {
	const failure = error as { messages?: string[]; message?: string }
	const first = failure?.messages?.[0] || failure?.message
	return first ? String(first) : fallback
}

export interface ReportSessionGroup {
	group: string
	sessions: ReportSession[]
}

/**
 * The sessions under their headings, consecutive runs kept apart: two
 * chapters that share a name read as two groups, and the server's order —
 * a batch's live classes before its lessons — is the grid's order.
 */
export const sessionGroups = (
	sessions: ReportSession[]
): ReportSessionGroup[] => {
	const groups: ReportSessionGroup[] = []
	for (const session of sessions) {
		const current = groups[groups.length - 1]
		if (current?.group === session.group) {
			current.sessions.push(session)
		} else {
			groups.push({ group: session.group, sessions: [session] })
		}
	}
	return groups
}

/** The completion columns below the sessions, five to a course. */
export const COMPLETION_COLUMN_KEYS = [
	'lessons_done',
	'progress',
	'completed_on',
	'certificate',
	'expires',
] as const

export type CompletionColumnKey = (typeof COMPLETION_COLUMN_KEYS)[number]

/** The course figures a row's completion columns read; a batch reports one
 * per course, keyed by the course's name. */
export const progressOf = (
	row: ReportRow,
	course?: string
): ReportProgress | null => {
	const progress = course
		? (row.progress as Record<string, ReportProgress>)[course]
		: (row.progress as ReportProgress)
	return progress ?? null
}

export const dateLabel = (value: string | null): string =>
	value ? dayjs(value).format('DD/MM/YYYY') : '—'

/** Datetimes read with the time, e.g. a member's last activity. */
export const dateTimeLabel = (value: string | null): string =>
	value ? dayjs(value).format('DD/MM/YYYY HH:mm') : '—'

export const lessonsDoneLabel = (progress: ReportProgress): string =>
	`${progress.lessons_completed} of ${progress.total_lessons}`

export const attendanceLabel = (attendance: ReportAttendance): string =>
	`${attendance.attended} of ${attendance.held}`

/** What a lesson's session cell reads on its first line. */
export const lessonCellLabel = (cell: ReportLessonCell): string => {
	if (cell.status === 'complete') return dateLabel(cell.on)
	if (cell.status === 'partial') return __('In progress')
	return ''
}

/** One assessment result, on the cell's second line. */
export const assessmentLabel = (assessment: ReportAssessment): string => {
	const kind = __(
		assessment.type.charAt(0).toUpperCase() + assessment.type.slice(1)
	)
	if (assessment.status === 'passed') {
		return assessment.score == null
			? __('{0} passed').format(kind)
			: __('{0} passed {1}%').format(kind, assessment.score)
	}
	if (assessment.status === 'failed') {
		return assessment.score == null
			? __('{0} failed').format(kind)
			: __('{0} failed {1}%').format(kind, assessment.score)
	}
	if (assessment.status === 'to_review') {
		return __('{0} to review').format(kind)
	}
	return __('Not attempted')
}

/** What a live class's session cell reads. */
export const liveClassCellLabel = (
	cell: ReportLiveClassCell,
	duration: number | null
): string => {
	if (cell.status === 'attended') {
		return duration
			? __('Attended {0} of {1} min').format(cell.minutes, duration)
			: __('Attended {0} min').format(cell.minutes)
	}
	if (cell.status === 'absent') return __('Absent')
	return __('Not yet held')
}

/** The minutes of video a member got through, on the cell's second line;
 * nothing when there were none. */
export const watchMinutesLabel = (minutes: number | null): string =>
	minutes ? __('Watched {0} min').format(minutes) : ''
