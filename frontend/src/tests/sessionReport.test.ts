import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
	config,
	enableAutoUnmount,
	flushPromises,
	mount,
} from '@vue/test-utils'
import { toast } from 'frappe-ui'
import type { TrainingReport, TrainingType } from '@/components/Settings/Organisation/sessionReport'

// The identity `__`, the contract setup.ts already installs on window.
const translate = (message: string) => {
	if (!/{\d+}/.test(message)) return message
	return {
		format: (...args: unknown[]) =>
			message.replace(/{(\d+)}/g, (match, index) =>
				args[Number(index)] === undefined ? match : String(args[Number(index)])
			),
	}
}
vi.stubGlobal('__', translate)
config.global.mocks = { __: translate }
enableAutoUnmount(afterEach)

const { submitMock, downloadMock } = vi.hoisted(() => ({
	submitMock: vi.fn(),
	downloadMock: vi.fn(),
}))

vi.mock('frappe-ui', () => ({
	// The report rides a GET resource; the stub hands the mock through.
	createResource: () => ({ loading: false, submit: submitMock }),
	toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
	Button: {
		inheritAttrs: false,
		props: ['icon', 'label', 'variant', 'theme', 'loading', 'disabled'],
		emits: ['click'],
		template: `<button v-bind="$attrs" :data-variant="variant" :disabled="disabled || loading" @click="$emit('click')"><span v-if="icon" :class="icon" /><slot name="icon" /><slot name="prefix" />{{ label }}<slot name="suffix" /><slot /></button>`,
	},
	Dropdown: {
		props: ['options', 'button'],
		template: `<div data-testid="dropdown"><button v-for="o in options" :key="o.label" type="button" :data-label="o.label" @click="o.onClick && o.onClick()">{{ o.label }}</button></div>`,
	},
	TextInput: {
		inheritAttrs: false,
		props: ['modelValue', 'type', 'debounce', 'placeholder'],
		emits: ['update:modelValue'],
		template: `<span><slot name="prefix" /><input data-testid="report-search-input" :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" /></span>`,
	},
	LoadingIndicator: {
		template: `<span data-testid="loading" />`,
	},
	// The dialog is bare: the sheet with the header is all it renders, so the
	// stub carries the Title and Close members the sheet names.
	Dialog: {
		name: 'Dialog',
		props: ['open', 'title', 'size', 'bare'],
		emits: ['update:open'],
		template: `<div v-if="open" role="dialog"><slot /></div>`,
		Title: { name: 'DialogTitle', template: '<h2><slot /></h2>' },
		Close: { name: 'DialogClose', template: '<span><slot /></span>' },
	},
}))

vi.mock('@/utils/dashboard/export', () => ({
	downloadMethodFile: downloadMock,
}))

import SessionReportDialog from '@/components/Settings/Organisation/SessionReportDialog.vue'

const METHOD = 'lms.lms.dashboard.training_report.get_training_report'
const EXPORT = 'lms.lms.dashboard.training_report.export_training_report'

const lesson = (key: string, title: string, group: string) => ({
	key,
	kind: 'lesson' as const,
	title,
	group,
	date: '2026-12-01 10:00:00',
	duration: null,
	ended: false,
})

const liveClass = (key: string, title: string, group: string, duration = 60) => ({
	key,
	kind: 'live_class' as const,
	title,
	group,
	date: '2026-12-02 11:00:00',
	duration,
	ended: true,
})

const progress = (overrides: Record<string, unknown> = {}) => ({
	lessons_completed: 4,
	total_lessons: 4,
	percent: 100,
	completed_on: '2026-12-05',
	// The server names the certificate's record, and dates its expiry.
	certificate: 'CERT-1',
	certificate_expires: '2027-12-05',
	...overrides,
})

const memberRow = (
	member: string,
	member_name: string,
	overrides: Record<string, unknown> = {}
) => ({
	member,
	member_name,
	email: member,
	last_active: '2026-12-06 17:30:00',
	progress: progress(),
	attendance: null,
	certificates: ['CERT-1'],
	sessions: {},
	...overrides,
})

/** A course: two chapters of two lessons, three members at three stages. */
const courseReport = (): TrainingReport => ({
	training: 'COURSE-1',
	training_type: 'course',
	title: 'Concrete Basics',
	total: 3,
	sessions: [
		lesson('ch1-l1', 'Mix design', 'Chapter One'),
		lesson('ch1-l2', 'Water ratio', 'Chapter One'),
		lesson('ch2-l1', 'Curing', 'Chapter Two'),
		lesson('ch2-l2', 'Testing', 'Chapter Two'),
	],
	courses: [],
	rows: [
		memberRow('ada@acme.com', 'Ada Lovelace', {
			sessions: {
				'ch1-l1': {
					status: 'complete',
					on: '2026-12-01 10:00:00',
					watch_minutes: null,
					assessments: [
						{ type: 'quiz', status: 'passed', score: 80 },
					],
				},
				'ch1-l2': { status: 'complete', on: '2026-12-02 09:00:00', watch_minutes: null, assessments: [] },
				'ch2-l1': { status: 'complete', on: '2026-12-03 09:00:00', watch_minutes: null, assessments: [] },
				'ch2-l2': { status: 'complete', on: '2026-12-04 09:00:00', watch_minutes: null, assessments: [] },
			},
		}),
		memberRow('bob@acme.com', 'Bob Bool', {
			progress: progress({
				lessons_completed: 1,
				percent: 25,
				completed_on: null,
				certificate: null,
				certificate_expires: null,
			}),
			sessions: {
				'ch1-l1': {
					status: 'partial',
					on: null,
					watch_minutes: 12,
					assessments: [
						{ type: 'quiz', status: 'failed', score: 40 },
						{ type: 'assignment', status: 'to_review', score: null },
					],
				},
				'ch1-l2': { status: 'incomplete', on: null, watch_minutes: null, assessments: [] },
			},
		}),
		memberRow('cara@acme.com', 'Cara Curl', {
			progress: progress({
				lessons_completed: 0,
				percent: 0,
				completed_on: null,
				certificate: null,
				certificate_expires: null,
			}),
		}),
	],
})

/** A batch: three live classes first, then a lesson of each of its courses. */
const batchReport = (): TrainingReport => ({
	training: 'BATCH-1',
	training_type: 'batch',
	title: 'CCQS December',
	total: 2,
	sessions: [
		liveClass('live-1', 'Orientation', 'Live classes', 60),
		liveClass('live-2', 'Practical', 'Live classes', null),
		liveClass('live-3', 'Wrap-up', 'Live classes', 45),
		lesson('c1-l1', 'Mix design', 'Concrete Basics · Chapter One'),
		lesson('c2-l1', 'Curing', 'Admixtures · Chapter One'),
	],
	courses: [
		{ name: 'COURSE-1', title: 'Concrete Basics' },
		{ name: 'COURSE-2', title: 'Admixtures' },
	],
	rows: [
		memberRow('ada@acme.com', 'Ada Lovelace', {
			progress: {
				'COURSE-1': progress(),
				'COURSE-2': progress({ lessons_completed: 2, percent: 50 }),
			},
			attendance: { held: 3, attended: 2, minutes: 75 },
			sessions: {
				'live-1': { status: 'attended', minutes: 45, joined_at: '2026-12-02 11:00:00' },
				'live-2': { status: 'attended', minutes: 30, joined_at: '2026-12-03 11:00:00' },
				'live-3': { status: 'absent', minutes: null, joined_at: null },
			},
		}),
		memberRow('bob@acme.com', 'Bob Bool', {
			progress: {
				'COURSE-1': progress({
					lessons_completed: 0,
					percent: 0,
					completed_on: null,
					certificate: null,
					certificate_expires: null,
				}),
				'COURSE-2': progress({
					lessons_completed: 0,
					percent: 0,
					completed_on: null,
					certificate: null,
					certificate_expires: null,
				}),
			},
			attendance: { held: 3, attended: 0, minutes: 0 },
			sessions: {
				'live-3': { status: 'pending', minutes: null, joined_at: null },
			},
		}),
	],
})

const mountDialog = async (
	trainingType: TrainingType = 'course',
	answer: TrainingReport = courseReport()
) => {
	submitMock.mockResolvedValue(answer)
	const wrapper = mount(SessionReportDialog, {
		props: { open: true, trainingType, training: trainingType === 'course' ? 'COURSE-1' : 'BATCH-1' },
	})
	await flushPromises()
	return wrapper
}

describe('SessionReportDialog', () => {
	beforeEach(() => {
		submitMock.mockReset()
		downloadMock.mockReset()
		vi.mocked(toast.error).mockClear()
	})

	it('first_page_asks_for_the_training_at_fifty_rows', async () => {
		await mountDialog()

		expect(submitMock).toHaveBeenCalledTimes(1)
		expect(submitMock).toHaveBeenCalledWith({
			training_type: 'course',
			training: 'COURSE-1',
			start: 0,
			page_length: 50,
		})
	})

	it('grid_reads_the_group_headings_and_one_column_per_session_in_order', async () => {
		const wrapper = await mountDialog()

		expect(wrapper.get('[role="dialog"]').text()).toContain(
			'Concrete Basics — session report'
		)
		const headerRows = wrapper.findAll('thead tr')
		expect(
			headerRows[0].findAll('th').map((th) => th.text().trim())
		).toEqual([
			'Member',
			'Last active',
			'Chapter One',
			'Chapter Two',
			'Lessons done',
			'Progress',
			'Completed on',
			'Certificate',
			'Expires',
		])
		expect(
			headerRows[1].findAll('th').map((th) => th.text().trim())
		).toEqual(['Mix design', 'Water ratio', 'Curing', 'Testing'])

		const ada = wrapper.get('[data-member="ada@acme.com"]')
		expect(ada.text()).toContain('Ada Lovelace')
		expect(ada.text()).toContain('ada@acme.com')
		// The completion columns of a course: lessons done, percent, dates.
		expect(ada.text()).toContain('4 of 4')
		expect(ada.text()).toContain('100%')
		expect(ada.text()).toContain('05/12/2026')
		// A certificate is shown as held, with the day it expires; its record name is not a date.
		const completion = ada.findAll('[data-completion]').map((cell) => cell.text().trim())
		expect(completion.slice(-2)).toEqual(['Yes', '05/12/2027'])
	})

	it('lesson_cells_read_complete_in_progress_and_not_started', async () => {
		const wrapper = await mountDialog()

		const ada = wrapper.get('[data-member="ada@acme.com"]')
		const complete = ada.get('[data-session-key="ch1-l1"]')
		expect(complete.text()).toContain('01/12/2026')
		expect(complete.find('.lucide-circle-check').exists()).toBe(true)

		const bob = wrapper.get('[data-member="bob@acme.com"]')
		const partial = bob.get('[data-session-key="ch1-l1"]')
		expect(partial.text()).toContain('In progress')
		expect(partial.find('.lucide-circle-dashed').exists()).toBe(true)

		// Cara says nothing about any session: not started, a gray dash.
		const notStarted = wrapper
			.get('[data-member="cara@acme.com"]')
			.get('[data-session-key="ch1-l1"]')
		expect(notStarted.text()).toBe('')
		expect(notStarted.find('.lucide-minus').exists()).toBe(true)
	})

	it('assessment_results_and_watch_minutes_sit_on_the_second_line', async () => {
		const wrapper = await mountDialog()

		const cell = wrapper
			.get('[data-member="bob@acme.com"]')
			.get('[data-session-key="ch1-l1"]')
		expect(cell.text()).toContain('Quiz failed 40%')
		expect(cell.text()).toContain('Assignment to review')
		expect(cell.text()).toContain('Watched 12 min')
		// Ada's passed quiz reads with its score.
		expect(
			wrapper
				.get('[data-member="ada@acme.com"]')
				.get('[data-session-key="ch1-l1"]')
				.text()
		).toContain('Quiz passed 80%')
	})

	it('sorting_member_and_progress_sends_order_by_and_order', async () => {
		const wrapper = await mountDialog()

		await wrapper.get('[data-testid="report-sort-member_name"]').trigger('click')
		expect(submitMock).toHaveBeenLastCalledWith(
			expect.objectContaining({
				order_by: 'member_name',
				order: 'asc',
				start: 0,
			})
		)

		await wrapper.get('[data-testid="report-sort-member_name"]').trigger('click')
		expect(submitMock).toHaveBeenLastCalledWith(
			expect.objectContaining({ order_by: 'member_name', order: 'desc' })
		)

		// The third click hands the order back to the server.
		await wrapper.get('[data-testid="report-sort-member_name"]').trigger('click')
		expect(submitMock).toHaveBeenLastCalledWith(
			expect.not.objectContaining({ order_by: expect.anything() })
		)

		await wrapper.get('[data-testid="report-sort-progress"]').trigger('click')
		expect(submitMock).toHaveBeenLastCalledWith(
			expect.objectContaining({ order_by: 'progress', order: 'asc' })
		)
	})

	it('search_sends_the_term_and_restarts_at_the_first_page', async () => {
		const wrapper = await mountDialog()

		await wrapper.get('[data-testid="report-search-input"]').setValue('ada')
		await flushPromises()

		expect(submitMock).toHaveBeenLastCalledWith(
			expect.objectContaining({ search: 'ada', start: 0 })
		)
	})

	it('next_page_asks_for_start_50', async () => {
		const wrapper = await mountDialog('course', {
			...courseReport(),
			total: 67,
		})

		expect(wrapper.get('[data-testid="report-range"]').text()).toBe(
			'Showing 1–3 of 67'
		)
		await wrapper.get('[data-testid="report-next"]').trigger('click')
		await flushPromises()

		expect(submitMock).toHaveBeenLastCalledWith(
			expect.objectContaining({ start: 50 })
		)
	})

	it('export_hands_the_method_and_the_format_to_the_download_helper', async () => {
		const wrapper = await mountDialog()

		await wrapper.get('[data-label="Excel"]').trigger('click')
		await flushPromises()
		expect(downloadMock).toHaveBeenCalledTimes(1)
		expect(downloadMock).toHaveBeenCalledWith(
			EXPORT,
			expect.objectContaining({
				training_type: 'course',
				training: 'COURSE-1',
				file_format: 'xlsx',
			}),
			'Concrete-Basics-session-report.xlsx'
		)

		await wrapper.get('[data-label="CSV"]').trigger('click')
		await flushPromises()
		expect(downloadMock).toHaveBeenLastCalledWith(
			EXPORT,
			expect.objectContaining({ file_format: 'csv' }),
			'Concrete-Basics-session-report.csv'
		)
	})

	it('batch_grid_shows_live_classes_first_with_their_cells_read', async () => {
		const wrapper = await mountDialog('batch', batchReport())

		const headerRows = wrapper.findAll('thead tr')
		expect(
			headerRows[0].findAll('th').map((th) => th.text().trim())
		).toEqual([
			'Member',
			'Last active',
			'Live classes',
			'Concrete Basics · Chapter One',
			'Admixtures · Chapter One',
			'Sessions attended',
			'Concrete Basics',
			'Admixtures',
		])
		expect(
			headerRows[1].findAll('th').map((th) => th.text().trim())
		).toEqual([
			'Orientation',
			'Practical',
			'Wrap-up',
			'Mix design',
			'Curing',
			'Lessons done',
			'Progress',
			'Completed on',
			'Certificate',
			'Expires',
			'Lessons done',
			'Progress',
			'Completed on',
			'Certificate',
			'Expires',
		])

		const ada = wrapper.get('[data-member="ada@acme.com"]')
		expect(ada.get('[data-testid="attendance-cell"]').text()).toBe('2 of 3')
		expect(ada.get('[data-session-key="live-1"]').text()).toBe(
			'Attended 45 of 60 min'
		)
		// The class the server holds no duration for reads the plain minutes.
		expect(ada.get('[data-session-key="live-2"]').text()).toBe(
			'Attended 30 min'
		)
		expect(ada.get('[data-session-key="live-3"]').text()).toBe('Absent')
		expect(
			ada.get('[data-session-key="live-3"] span').classes()
		).toContain('text-ink-red-5')

		// A class not yet held reads gray, whatever the member's record.
		const bob = wrapper.get('[data-member="bob@acme.com"]')
		expect(bob.get('[data-session-key="live-3"]').text()).toBe(
			'Not yet held'
		)
		expect(
			bob.get('[data-session-key="live-3"] span').classes()
		).toContain('text-ink-gray-6')
	})

	it('an_empty_training_reads_nobody_has_enrolled_yet', async () => {
		const wrapper = await mountDialog('course', {
			...courseReport(),
			total: 0,
			rows: [],
		})

		expect(wrapper.get('[data-testid="report-empty"]').text()).toBe(
			'Nobody has enrolled yet'
		)
	})

	it('a_refused_call_reads_the_server_s_message', async () => {
		submitMock.mockRejectedValue(
			Object.assign(new Error('Forbidden'), {
				messages: ['You do not have access to this report'],
			})
		)
		const wrapper = mount(SessionReportDialog, {
			props: { open: true, trainingType: 'course', training: 'COURSE-1' },
		})
		await flushPromises()

		expect(wrapper.get('[data-testid="report-error"]').text()).toBe(
			'You do not have access to this report'
		)
	})
})
