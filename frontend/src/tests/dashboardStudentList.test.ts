import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
	config,
	enableAutoUnmount,
	flushPromises,
	mount,
} from '@vue/test-utils'
import { translate } from './helpers/translate'

config.global.mocks = { __: translate }

// The students list rides a createResource; the stub hands the mock through.
const { submitMock, downloadMock } = vi.hoisted(() => ({
	submitMock: vi.fn(),
	downloadMock: vi.fn(),
}))

// jsdom has no layout, so it does not implement scrolling.
HTMLElement.prototype.scrollIntoView = () => {}

vi.mock('frappe-ui', () => ({
	call: vi.fn(),
	createResource: () => ({
		loading: false,
		error: null,
		promise: null,
		submit: submitMock,
	}),
	toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
	Button: {
		inheritAttrs: false,
		props: [
			'icon',
			'iconRight',
			'label',
			'variant',
			'theme',
			'tooltip',
			'loading',
			'disabled',
		],
		emits: ['click'],
		template: `<button v-bind="$attrs" :data-variant="variant" :disabled="disabled || loading" @click="$emit('click')"><span v-if="icon" :class="icon" /><span v-if="iconRight" :class="iconRight" />{{ label }}<slot name="prefix" /><slot name="suffix" /><slot /></button>`,
	},
	// The real Dropdown opens a menu; the section's choices are reached by
	// clicking an option, so the stub lays the options out as buttons.
	Dropdown: {
		props: ['options', 'align'],
		template: `<div data-testid="dropdown"><button v-for="o in options" :key="o.label" type="button" :data-label="o.label" @click="o.onClick && o.onClick()">{{ o.label }}</button></div>`,
	},
	TextInput: {
		inheritAttrs: false,
		props: ['modelValue', 'type', 'debounce', 'placeholder'],
		emits: ['update:modelValue'],
		template: `<span><slot name="prefix" /><input data-testid="students-search" :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" /></span>`,
	},
	Checkbox: { template: `<span />` },
	Skeleton: { template: `<span />` },
	Dialog: {
		props: ['open', 'title', 'message', 'size'],
		emits: ['update:open'],
		template: `<div v-if="open" role="dialog">{{ title }}<slot /></div>`,
	},
}))

vi.mock('frappe-ui/charts', () => ({
	ChartCard: { template: `<div><slot /></div>` },
}))

// The desk header: the controlled sort cell reports its clicks, the plain
// items draw their labels.
vi.mock('frappe-ui/experimental', () => ({
	ListFooter: {
		template: `<div data-testid="list-footer"><slot name="right" /></div>`,
	},
	ListHeader: { template: `<div data-testid="list-header"><slot /></div>` },
	ListHeaderItem: {
		props: ['item'],
		template: `<span data-testid="list-header-item">{{ item.label }}</span>`,
	},
	ListRow: { template: `<div><slot /></div>` },
	ListRowItem: { template: `<div><slot /></div>` },
	// The rows' cells are the panels' own markup and not what these tests read;
	// drawing none keeps the stubs from needing frappe-ui's slot props.
	ListRows: { template: `<div />` },
	ListSelectBanner: { template: `<div />` },
	ListView: { template: `<div><slot /></div>` },
}))

vi.mock('frappe-ui/list', () => ({
	ListHeaderCellSort: {
		props: ['direction'],
		emits: ['click'],
		template: `<button data-testid="sort-header" :data-direction="direction" @click="$emit('click', $event)"><slot /></button>`,
	},
}))

// The exports answer with a file through the shared download helper; the
// tests hear the method, the params and the filename instead of a browser
// download.
vi.mock('@/utils/dashboard/export', () => ({
	downloadMethodFile: downloadMock,
}))

vi.mock('@/composables/dashboard/useDashboard', () => ({
	useStudentReminder: () => ({ sendReminder: vi.fn() }),
}))

// The cells are the panels' own markup, not what these tests read.
vi.mock('@/pages/Courses/components/StudentRowCell.vue', () => ({
	default: {
		props: ['columnKey', 'student', 'actions', 'compact'],
		template: `<div data-testid="student-cell">{{ student.member_name }}</div>`,
	},
}))

vi.mock('@/pages/Batches/components/BatchStudentRowCell.vue', () => ({
	default: {
		props: ['columnKey', 'student', 'actions', 'compact'],
		template: `<div data-testid="student-cell">{{ student.member_name }}</div>`,
	},
}))

import BatchStudentsPanel from '@/pages/Batches/components/BatchStudentsPanel.vue'
import CourseStudentsPanel from '@/pages/Courses/components/CourseStudentsPanel.vue'

const COURSE_EXPORT = 'lms.lms.dashboard.course.export_course_students'
const BATCH_EXPORT = 'lms.lms.dashboard.batch.export_batch_students'

const courseRow = (member: string, name: string) => ({
	enrollment: `ENR-${member}`,
	member,
	member_name: name,
	member_image: null,
	email: member,
	progress: 50,
	lessons_completed: 2,
	stage: 'in_progress',
	certificate: null,
	payment_status: 'Free',
	amount: null,
	currency: null,
	last_active: '2026-12-08 10:00:00',
	enrolled_on: '2026-12-01 09:00:00',
})

const coursePage = () => ({
	total: 3,
	rows: [
		courseRow('ada@acme.com', 'Ada Lovelace'),
		courseRow('bob@acme.com', 'Bob Bool'),
		courseRow('cara@acme.com', 'Cara Curl'),
	],
})

const batchRow = (member: string, name: string) => ({
	enrollment: `BENR-${member}`,
	member,
	member_name: name,
	member_image: null,
	email: member,
	progress: 40,
	courses: [],
	courses_completed: 0,
	total_courses: 1,
	attended: 1,
	held: 2,
	assessments_passed: 1,
	total_assessments: 2,
	evaluation: { status: 'not_requested', date: null },
	certificate: null,
	certificate_course: null,
	on_track: true,
	at_risk: false,
	track: 'on_track',
	payment_status: 'Free',
	amount: null,
	currency: null,
	last_active: '2026-12-08 10:00:00',
	enrolled_on: '2026-12-01 09:00:00',
})

const batchPage = () => ({
	total: 2,
	rows: [
		batchRow('ada@acme.com', 'Ada Lovelace'),
		batchRow('bob@acme.com', 'Bob Bool'),
	],
})

const MOUNT = { stubs: { teleport: true } }

const mountCourse = async (paid = false) => {
	submitMock.mockResolvedValue(coursePage())
	const wrapper = mount(CourseStudentsPanel, {
		props: { courseName: 'COURSE-1', totalLessons: 4, paid },
		global: MOUNT,
	})
	await flushPromises()
	return wrapper
}

const mountBatch = async () => {
	submitMock.mockResolvedValue(batchPage())
	const wrapper = mount(BatchStudentsPanel, {
		props: { batchName: 'BATCH-1' },
		global: MOUNT,
	})
	await flushPromises()
	return wrapper
}

const headerOf = (wrapper, label) =>
	wrapper
		.findAll('[data-testid="sort-header"]')
		.find((button) => button.text().trim() === label)

const dropdownOptions = (wrapper) =>
	wrapper.findAll('[data-testid="dropdown"]')[0].findAll('button')

describe('CourseStudentsPanel', () => {
	beforeEach(() => {
		submitMock.mockReset()
		downloadMock.mockReset()
	})

	it('clicking_a_sortable_header_sends_order_by_and_order_and_reloads_from_page_0', async () => {
		const wrapper = await mountCourse()

		expect(submitMock).toHaveBeenCalledWith(
			expect.objectContaining({ order_by: null, order: null })
		)

		await headerOf(wrapper, 'Name').trigger('click')
		expect(submitMock).toHaveBeenLastCalledWith(
			expect.objectContaining({
				order_by: 'member_name',
				order: 'asc',
				start: 0,
			})
		)

		await headerOf(wrapper, 'Name').trigger('click')
		expect(submitMock).toHaveBeenLastCalledWith(
			expect.objectContaining({
				order_by: 'member_name',
				order: 'desc',
				start: 0,
			})
		)

		// A reading column opens newest first, the server's own default for it.
		await headerOf(wrapper, 'Progress').trigger('click')
		expect(submitMock).toHaveBeenLastCalledWith(
			expect.objectContaining({ order_by: 'progress', order: 'desc', start: 0 })
		)

		// The Enrolled column only sits in the table on a wide screen.
		window.innerWidth = 1600
		window.dispatchEvent(new Event('resize'))
		await flushPromises()
		await headerOf(wrapper, 'Enrolled').trigger('click')
		expect(submitMock).toHaveBeenLastCalledWith(
			expect.objectContaining({
				order_by: 'enrolled_on',
				order: 'desc',
				start: 0,
			})
		)
		window.innerWidth = 1024
		window.dispatchEvent(new Event('resize'))
		await flushPromises()

		// The actions column and Payment stay unsortable.
		expect(headerOf(wrapper, 'Payment')).toBeUndefined()
	})

	it('the_stage_dropdown_lists_every_filter_and_applies_one', async () => {
		const wrapper = await mountCourse()
		const labels = dropdownOptions(wrapper).map((button) => button.text())
		expect(labels).toEqual([
			'Not started',
			'In progress',
			'Completed, not certified',
			'Certified',
			'Inactive 14+ days',
			'Active in the last 7 days',
			'Started a lesson',
			'Halfway or further',
			'Finished all lessons',
			'Evaluation requested',
		])

		await dropdownOptions(wrapper)
			.find((button) => button.text() === 'Inactive 14+ days')
			.trigger('click')
		expect(submitMock).toHaveBeenLastCalledWith(
			expect.objectContaining({ stage: 'inactive', start: 0 })
		)
		await flushPromises()

		// The applied filter still shows as the removable label with its group swap.
		const dropdowns = wrapper.findAll('[data-testid="dropdown"]')
		expect(dropdowns).toHaveLength(2)
		expect(
			dropdowns[1].findAll('button').map((button) => button.text())
		).toEqual(['Active in the last 7 days', 'Inactive 14+ days'])
	})

	it('a_free_course_has_no_payment_dropdown', async () => {
		const wrapper = await mountCourse()
		expect(wrapper.findAll('[data-testid="dropdown"]')).toHaveLength(1)
	})

	it('a_paid_course_narrows_by_payment_and_back_to_all', async () => {
		const wrapper = await mountCourse(true)

		const paymentOptions = wrapper
			.findAll('[data-testid="dropdown"]')[1]
			.findAll('button')
			.map((button) => button.text())
		expect(paymentOptions).toEqual(['All', 'Paid', 'Pending', 'Free'])

		await wrapper
			.findAll('[data-testid="dropdown"]')[1]
			.findAll('button')
			.find((button) => button.text() === 'Paid')
			.trigger('click')
		expect(submitMock).toHaveBeenLastCalledWith(
			expect.objectContaining({ payment: 'Paid', start: 0 })
		)

		await wrapper
			.findAll('[data-testid="dropdown"]')[1]
			.findAll('button')
			.find((button) => button.text() === 'All')
			.trigger('click')
		expect(submitMock).toHaveBeenLastCalledWith(
			expect.objectContaining({ payment: null })
		)
	})

	it('the_export_button_calls_the_reader_with_the_current_params', async () => {
		const wrapper = await mountCourse(true)

		await wrapper.get('[data-testid="students-search"]').setValue('ada')
		await flushPromises()
		await headerOf(wrapper, 'Name').trigger('click')
		await flushPromises()

		await wrapper.find('button[aria-label="Export"]').trigger('click')
		await flushPromises()
		expect(downloadMock).toHaveBeenCalledTimes(1)
		expect(downloadMock).toHaveBeenCalledWith(
			COURSE_EXPORT,
			{
				course: 'COURSE-1',
				search: 'ada',
				order_by: 'member_name',
				order: 'asc',
			},
			'COURSE-1-students.xlsx'
		)
	})

	it('a_refused_export_reads_the_server_s_words', async () => {
		const { toast } = await import('frappe-ui')
		downloadMock.mockRejectedValue(
			Object.assign(new Error('The list holds 12,000 students.'), {})
		)
		const wrapper = await mountCourse()
		await wrapper.find('button[aria-label="Export"]').trigger('click')
		await flushPromises()
		expect(toast.error).toHaveBeenCalledWith('The list holds 12,000 students.')
	})
})

describe('BatchStudentsPanel', () => {
	beforeEach(() => {
		submitMock.mockReset()
		downloadMock.mockReset()
	})

	it('the_stage_dropdown_lists_every_batch_filter_and_applies_one', async () => {
		const wrapper = await mountBatch()
		expect(dropdownOptions(wrapper).map((button) => button.text())).toEqual([
			'On track',
			'Behind',
			'At risk',
			'Not started',
			'Completed courses',
			'Certified',
			'Started a course',
			'Evaluation requested',
			'No evaluation yet',
		])

		await dropdownOptions(wrapper)
			.find((button) => button.text() === 'Behind')
			.trigger('click')
		expect(submitMock).toHaveBeenLastCalledWith(
			expect.objectContaining({ stage: 'behind', start: 0 })
		)
	})

	it('sorting_and_the_export_reach_the_batch_reader', async () => {
		const wrapper = await mountBatch()

		await headerOf(wrapper, 'Progress').trigger('click')
		expect(submitMock).toHaveBeenLastCalledWith(
			expect.objectContaining({ order_by: 'progress', order: 'desc', start: 0 })
		)
		// Attendance and the actions column stay unsortable.
		expect(headerOf(wrapper, 'Attendance')).toBeUndefined()

		await wrapper.find('button[aria-label="Export"]').trigger('click')
		await flushPromises()
		expect(downloadMock).toHaveBeenCalledWith(
			BATCH_EXPORT,
			// The export carries the sort the list is reading in.
			{ batch: 'BATCH-1', order_by: 'progress', order: 'desc' },
			'BATCH-1-students.xlsx'
		)
	})
})

enableAutoUnmount(afterEach)
