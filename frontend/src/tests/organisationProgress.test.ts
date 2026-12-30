import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
	config,
	enableAutoUnmount,
	flushPromises,
	mount,
} from '@vue/test-utils'
import { toast } from 'frappe-ui'
import { translate } from './helpers/translate'
import type {
	OrganisationDashboard,
	OrganisationProgressResult,
} from '@/components/Settings/Organisation/progress'

vi.stubGlobal('__', translate)
config.global.mocks = { __: translate }
enableAutoUnmount(afterEach)

const { callMock, requestMock, saveMock } = vi.hoisted(() => ({
	callMock: vi.fn(),
	requestMock: vi.fn(),
	saveMock: vi.fn(),
}))

// organisation.ts pulls cleanError from the util barrel, whose import chain
// is far wider than this section needs. The section reads the server's words
// back, so the identity is the honest stand-in.
vi.mock('@/utils', () => ({ cleanError: (message: unknown) => message }))

// The exports answer with a file through the shared request/save pair; the
// tests hear the URL and the save instead of a browser download.
vi.mock('@/utils/dashboard/export', () => ({
	request: requestMock,
	save: saveMock,
}))

vi.mock('frappe-ui', () => ({
	call: callMock,
	toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
	Button: {
		inheritAttrs: false,
		props: ['icon', 'label', 'variant', 'theme', 'loading', 'disabled'],
		emits: ['click'],
		template: `<button v-bind="$attrs" :data-variant="variant" :data-theme="theme" :disabled="disabled || loading" @click="$emit('click')"><span v-if="icon" :class="icon" />{{ label }}<slot name="icon" /><slot name="prefix" /><slot /></button>`,
	},
	Badge: {
		props: ['label', 'theme', 'variant'],
		template: `<span data-testid="badge" :data-theme="theme" :data-variant="variant">{{ label }}<slot /></span>`,
	},
	// The real Dropdown opens a menu; the section's actions are reached by
	// clicking an option, so the stub lays the options out as buttons.
	Dropdown: {
		props: ['options', 'button'],
		template: `<div data-testid="dropdown"><button v-for="o in options" :key="o.label" type="button" :data-label="o.label" @click="o.onClick && o.onClick()">{{ o.label }}</button></div>`,
	},
	Select: {
		props: ['modelValue', 'options'],
		emits: ['update:modelValue'],
		template: `<select :value="modelValue" @change="$emit('update:modelValue', $event.target.value)"><option v-for="o in options" :key="o.value" :value="o.value">{{ o.label }}</option></select>`,
	},
	Switch: {
		inheritAttrs: false,
		props: ['modelValue', 'label', 'disabled'],
		emits: ['update:modelValue'],
		template: `<label><span>{{ label }}</span><button type="button" v-bind="$attrs" :aria-checked="String(Boolean(modelValue))" @click="$emit('update:modelValue', !modelValue)" /></label>`,
	},
	FormControl: {
		inheritAttrs: false,
		props: ['modelValue', 'label', 'type', 'placeholder', 'required', 'options'],
		emits: ['update:modelValue'],
		template: `<label v-bind="$attrs" :data-field="label" :data-value="modelValue">{{ label }}<select v-if="type === 'select'" @change="$emit('update:modelValue', $event.target.value)"><option v-for="o in options" :key="o.value" :value="o.value">{{ o.label }}</option></select><input v-else :value="modelValue" :type="type" :placeholder="placeholder" @input="$emit('update:modelValue', $event.target.value)" /></label>`,
	},
	Dialog: {
		props: ['open', 'title', 'size'],
		emits: ['update:open'],
		template: `<div v-if="open" role="dialog"><h2>{{ title }}</h2><slot /><slot name="actions" /></div>`,
	},
	Skeleton: {
		template: `<div data-testid="skeleton" />`,
	},
	Progress: {
		props: ['value', 'size'],
		template: `<div data-testid="progress-bar" :data-value="value" />`,
	},
}))

vi.mock('frappe-ui/list', () => ({
	List: { template: `<div data-testid="list" v-bind="$attrs"><slot /></div>` },
	ListHeader: { template: `<div data-testid="header"><slot /></div>` },
	ListHeaderCell: {
		template: `<div data-testid="header-cell"><slot /></div>`,
	},
	// The controlled sort cell: the grid owns the rules, the cell draws the
	// state it is given and reports clicks back.
	ListHeaderCellSort: {
		props: ['direction'],
		emits: ['click'],
		template: `<button data-testid="sort-header" :data-direction="direction" @click="$emit('click', $event)"><slot /></button>`,
	},
	ListRows: {
		props: ['items', 'rowKey'],
		template: `<div><template v-for="(item, index) in items" :key="index"><slot :item="item" /></template></div>`,
	},
	ListRow: {
		template: `<div data-testid="row"><slot /></div>`,
	},
	ListCell: { template: `<div data-testid="cell"><slot /></div>` },
}))

vi.mock('@/components/Layouts/settings/desktop/SettingsLayout.vue', () => ({
	default: {
		props: ['title', 'description'],
		template: `<div><div data-testid="title">{{ title }}</div><slot name="header-actions" /><slot /></div>`,
	},
}))

vi.mock('@/components/Dashboard/DashboardKpiCards.vue', () => ({
	default: {
		props: ['kpis', 'loading'],
		template: `<div data-testid="kpis"><div v-for="k in kpis" :key="k.key" data-testid="kpi" :data-key="k.key" :data-title="k.title" :data-value="String(k.value)" :data-caption="k.fallbackCaption" /></div>`,
	},
}))

import OrganisationProgress from '@/components/Settings/Organisation/OrganisationProgress.vue'
// The dialog fetches for itself and has its own tests; here only the hand-over matters.
vi.mock('@/components/Settings/Organisation/SessionReportDialog.vue', () => ({
	default: {
		name: 'SessionReportDialog',
		props: ['open', 'trainingType', 'training'],
		emits: ['close'],
		template:
			'<div data-testid="session-report-stub" :data-training="training" :data-type="trainingType" />',
	},
}))
import OrganisationProgressGrid from '@/components/Settings/Organisation/OrganisationProgressGrid.vue'

const GET_MEMBERS = 'lms.lms.organisation_members.get_organisation_members'
const DASHBOARD = 'lms.lms.dashboard.organisation.get_organisation_dashboard'
const PROGRESS = 'lms.lms.dashboard.organisation.get_organisation_progress'
const ISSUE = 'lms.lms.organisation_certificates.issue_organisation_certificates'
const NUDGES = 'lms.lms.nudges.set_organisation_nudges'

const memberRow = (overrides: Record<string, unknown> = {}) => ({
	organisation: 'ORG-ACME',
	organisation_name: 'Acme Ltd',
	member: 'ada@acme.com',
	member_name: 'Ada Lovelace',
	email: 'ada@acme.com',
	role: 'Learner',
	active: 1,
	from_date: null,
	to_date: null,
	last_login: '2026-12-01 10:00:00',
	user_enabled: 1,
	...overrides,
})

const dashboard = (
	overrides: Partial<OrganisationDashboard> = {}
): OrganisationDashboard => ({
	organisation: 'ORG-ACME',
	organisation_name: 'Acme Ltd',
	members: {
		total: 67,
		signed_in: 43,
		never_signed_in: 24,
		active_7d: 12,
		stalled: 9,
		completed: 20,
		certified: 15,
	},
	courses: [
		{
			name: 'COURSE-1',
			title: 'Concrete Basics',
			enrolled: 40,
			started: 30,
			completed: 20,
			certified: 15,
			total_lessons: 10,
		},
		{
			name: 'COURSE-2',
			title: 'Site Safety',
			enrolled: 25,
			started: 18,
			completed: 10,
			certified: 8,
			total_lessons: 5,
		},
	],
	certificates: { valid: 15, expiring_90d: 4, expired: 2 },
	nudges: {
		never_signed_in: 1,
		after_days: 2,
		stalled: 0,
		interval_days: 7,
		weekly_digest: 0,
	},
	...overrides,
})

const progressRow = (overrides: Record<string, unknown> = {}) => ({
	member: 'ada@acme.com',
	member_name: 'Ada Lovelace',
	role: 'Learner',
	stage: 'in_progress',
	last_login: '2026-12-01 10:00:00',
	last_active: '2026-12-05 18:30:00',
	last_nudge: null,
	mobile_no: null,
	progress: {
		'COURSE-1': {
			enrolled: true,
			lessons_completed: 4,
			total_lessons: 10,
			percent: 40,
			completed_on: null,
			certificate: null,
			certificate_expires: null,
		},
		'COURSE-2': {
			enrolled: true,
			lessons_completed: 5,
			total_lessons: 5,
			percent: 100,
			completed_on: '2026-12-06',
			certificate: 'CERT-1',
			certificate_expires: '2027-03-01',
		},
	},
	...overrides,
})

const progress = (
	overrides: Partial<OrganisationProgressResult> = {}
): OrganisationProgressResult => ({
	total: 67,
	courses: ['COURSE-1', 'COURSE-2'],
	rows: [progressRow()],
	...overrides,
})

// The shape frappe's call() throws: the method names the exception, the
// server's own text lives in `messages`, and the exception class in `exc_type`.
const failure = (excType: string, message: string) =>
	Object.assign(new Error(`method ${excType}`), {
		exc_type: excType,
		messages: [message],
	})

/** One seam: what each endpoint answers for this test. */
const answer = (handlers: Record<string, () => unknown>) => {
	callMock.mockImplementation((url: string) => {
		const handler = handlers[url]
		if (!handler) throw new Error(`unexpected endpoint: ${url}`)
		return handler()
	})
}

/** The happy page: one organisation, two courses, one member on each. */
const standard = (
	extra: Record<string, () => unknown> = {},
	dash: Partial<OrganisationDashboard> = {},
	grid: Partial<OrganisationProgressResult> = {}
) => ({
	[GET_MEMBERS]: () =>
		Promise.resolve({ readonly: false, members: [memberRow()] }),
	[DASHBOARD]: () => Promise.resolve(dashboard(dash)),
	[PROGRESS]: () => Promise.resolve(progress(grid)),
	...extra,
})

const mountPage = async (
	handlers: Record<string, () => unknown> = standard()
) => {
	answer(handlers)
	const wrapper = mount(OrganisationProgress, {
		props: { label: 'Organisation progress' },
	})
	await flushPromises()
	await flushPromises()
	return wrapper
}

/** The params the grid last asked with (or the nth, counting from 0). */
const gridCall = (call = -1): Record<string, unknown> => {
	const calls = callMock.mock.calls.filter(
		([url]) => url === PROGRESS
	) as [string, Record<string, unknown>][]
	return calls.at(call)?.[1] ?? {}
}

const blobResponse = () => ({ blob: () => Promise.resolve(new Blob(['x'])) })

describe('OrganisationProgress', () => {
	beforeEach(() => {
	// The component logs a refused call for support; the refusal itself is asserted.
	vi.spyOn(console, 'error').mockImplementation(() => {})
		callMock.mockReset()
		requestMock.mockReset()
		saveMock.mockReset()
		vi.mocked(toast.success).mockClear()
		vi.mocked(toast.error).mockClear()
	})

	it('shows_the_four_kpi_cards_of_the_dashboard', async () => {
		const wrapper = await mountPage()

		const cards = wrapper.findAll('[data-testid="kpi"]')
		expect(cards.map((card) => card.attributes('data-key'))).toEqual([
			'members',
			'never-signed-in',
			'stalled',
			'certificates',
		])
		expect(cards[0].attributes('data-value')).toBe('67')
		expect(cards[0].attributes('data-caption')).toBe('43 signed in')
		expect(cards[1].attributes('data-value')).toBe('24')
		// 24 of 67 members, as a whole-number share.
		expect(cards[1].attributes('data-caption')).toBe('36% of members')
		expect(cards[2].attributes('data-value')).toBe('9')
		expect(cards[3].attributes('data-value')).toBe('15')
		expect(cards[3].attributes('data-caption')).toBe(
			'4 expiring within 90 days · 2 expired'
		)
	})

	it('renders_one_column_per_course_with_percent_and_certificate_expiry', async () => {
		const wrapper = await mountPage()

		const headers = wrapper
			.findAll('[data-testid="header-cell"]')
			.map((cell) => cell.text())
			.join(' ')
		expect(headers).toContain('Concrete Basics')
		expect(headers).toContain('Site Safety')

		const row = wrapper.get('[data-testid="row"]')
		expect(row.text()).toContain('40%')
		expect(row.text()).toContain('100%')
		expect(row.text()).toContain('Expires 01/03/2027')
		// The thin bars sit beside the percents, one per enrolled course.
		expect(
			wrapper
				.findAll('[data-testid="progress-bar"]')
				.map((bar) => bar.attributes('data-value'))
		).toEqual(['40', '100'])
	})

	it('reads_a_dash_for_a_member_enrolled_in_nothing', async () => {
		const wrapper = await mountPage(
			standard(
				{},
				{},
				{
					rows: [
						progressRow({
							member: 'bob@acme.com',
							member_name: 'Bob Bool',
							progress: {},
						}),
					],
				}
			)
		)

		const row = wrapper.get('[data-testid="row"]')
		expect(row.text()).toContain('–')
		expect(row.text()).not.toContain('%')
	})

	it('sorts_by_member_ascending_then_descending_then_back', async () => {
		const wrapper = await mountPage()

		const memberHeader = () =>
			wrapper
				.findAll('[data-testid="sort-header"]')
				.find((header) => header.text() === 'Member')!

		await memberHeader().trigger('click')
		expect(gridCall()).toMatchObject({
			order_by: 'member_name',
			order: 'asc',
			start: 0,
		})

		await memberHeader().trigger('click')
		expect(gridCall()).toMatchObject({ order_by: 'member_name', order: 'desc' })

		// The third click hands the order back to the server.
		await memberHeader().trigger('click')
		expect(gridCall().order_by).toBeUndefined()
		expect(gridCall().order).toBeUndefined()
	})

	it('sorts_a_course_column_by_progress_order_key', async () => {
		const wrapper = await mountPage()

		await wrapper
			.get('[data-course="COURSE-2"] [data-testid="progress-course-sort"]')
			.trigger('click')

		expect(gridCall()).toMatchObject({
			order_by: 'progress:COURSE-2',
			order: 'asc',
		})
	})

	it('emits_the_session_report_event', async () => {
		const wrapper = await mountPage()

		await wrapper
			.get('[data-course="COURSE-1"] [data-testid="progress-session-report"]')
			.trigger('click')

		expect(
			wrapper
				.getComponent(OrganisationProgressGrid)
				.emitted('open-session-report')
		).toEqual([[{ trainingType: 'course', training: 'COURSE-1' }]])
	})

	it('opens_the_session_report_of_that_course_and_closes_it', async () => {
		const wrapper = await mountPage()
		expect(wrapper.find('[data-testid="session-report-stub"]').exists()).toBe(false)

		await wrapper
			.get('[data-course="COURSE-1"] [data-testid="progress-session-report"]')
			.trigger('click')

		const dialog = wrapper.get('[data-testid="session-report-stub"]')
		expect(dialog.attributes('data-training')).toBe('COURSE-1')
		expect(dialog.attributes('data-type')).toBe('course')

		wrapper.getComponent({ name: 'SessionReportDialog' }).vm.$emit('close')
		await flushPromises()
		expect(wrapper.find('[data-testid="session-report-stub"]').exists()).toBe(false)
	})

	it('filters_by_stage_and_restarts_at_the_first_page', async () => {
		const wrapper = await mountPage()

		await wrapper.get('[data-testid="progress-next"]').trigger('click')
		expect(gridCall().start).toBe(50)

		await wrapper
			.get('[data-testid="progress-stage-filter"] select')
			.setValue('stalled')

		expect(gridCall()).toMatchObject({ stage: 'stalled', start: 0 })
	})

	it('searches_and_restarts_at_the_first_page', async () => {
		const wrapper = await mountPage()

		await wrapper.get('[data-testid="progress-next"]').trigger('click')
		await wrapper.get('[data-testid="progress-search"] input').setValue('ada')

		expect(gridCall()).toMatchObject({ search: 'ada', start: 0 })
	})

	it('filters_by_course', async () => {
		const wrapper = await mountPage()

		await wrapper
			.get('[data-testid="progress-course-filter"] select')
			.setValue('COURSE-2')

		expect(gridCall()).toMatchObject({ course: 'COURSE-2', start: 0 })
	})

	it('pages_through_the_list_50_rows_at_a_time', async () => {
		const wrapper = await mountPage()

		expect(wrapper.get('[data-testid="progress-paging"]').text()).toBe(
			'Showing 1–50 of 67'
		)
		expect(
			wrapper.get('[data-testid="progress-prev"]').attributes('disabled')
		).toBeDefined()

		await wrapper.get('[data-testid="progress-next"]').trigger('click')
		expect(gridCall().start).toBe(50)
		expect(wrapper.get('[data-testid="progress-paging"]').text()).toBe(
			'Showing 51–67 of 67'
		)
		// 67 rows in two pages: the next button has nowhere left to go.
		expect(
			wrapper.get('[data-testid="progress-next"]').attributes('disabled')
		).toBeDefined()
	})

	it('exports_the_progress_with_the_applied_filters', async () => {
		requestMock.mockResolvedValue(blobResponse())
		const wrapper = await mountPage()

		await wrapper
			.get('[data-testid="progress-stage-filter"] select')
			.setValue('stalled')
		await wrapper.get('[data-testid="progress-search"] input').setValue('ada')
		await wrapper
			.findAll('[data-testid="sort-header"]')
			.find((header) => header.text() === 'Member')!
			.trigger('click')

		await wrapper.get('[data-label="Progress as Excel"]').trigger('click')
		await flushPromises()

		expect(requestMock).toHaveBeenCalledWith(
			'/api/method/lms.lms.dashboard.organisation.export_organisation_progress?organisation=ORG-ACME&stage=stalled&search=ada&order_by=member_name&order=asc&file_format=xlsx'
		)
		expect(saveMock).toHaveBeenCalledWith(
			expect.any(Blob),
			'Acme-Ltd-progress.xlsx'
		)
	})

	it('exports_the_progress_as_csv', async () => {
		requestMock.mockResolvedValue(blobResponse())
		const wrapper = await mountPage()

		await wrapper.get('[data-label="Progress as CSV"]').trigger('click')
		await flushPromises()

		expect(requestMock).toHaveBeenCalledWith(
			'/api/method/lms.lms.dashboard.organisation.export_organisation_progress?organisation=ORG-ACME&file_format=csv'
		)
		expect(saveMock).toHaveBeenCalledWith(
			expect.any(Blob),
			'Acme-Ltd-progress.csv'
		)
	})

	it('exports_the_certificate_records', async () => {
		requestMock.mockResolvedValue(blobResponse())
		const wrapper = await mountPage()

		await wrapper.get('[data-label="Certificates as Excel"]').trigger('click')
		await flushPromises()
		await wrapper.get('[data-label="Certificates as CSV"]').trigger('click')
		await flushPromises()

		expect(requestMock).toHaveBeenCalledWith(
			'/api/method/lms.lms.organisation_certificates.export_organisation_records?organisation=ORG-ACME&file_format=xlsx'
		)
		expect(requestMock).toHaveBeenCalledWith(
			'/api/method/lms.lms.organisation_certificates.export_organisation_records?organisation=ORG-ACME&file_format=csv'
		)
		expect(saveMock).toHaveBeenCalledWith(
			expect.any(Blob),
			'Acme-Ltd-certificates.xlsx'
		)
		expect(saveMock).toHaveBeenCalledWith(
			expect.any(Blob),
			'Acme-Ltd-certificates.csv'
		)
	})

	it('issues_certificates_after_confirmation_and_reloads', async () => {
		const wrapper = await mountPage(
			standard({ [ISSUE]: () => Promise.resolve({ issued: 2, skipped: 1 }) })
		)

		await wrapper
			.get('[data-course="COURSE-2"] [data-testid="progress-issue-certificates"]')
			.trigger('click')

		expect(wrapper.get('[role="dialog"]').text()).toContain(
			'Issue certificates to every member who finished Site Safety and holds none?'
		)

		await wrapper.get('[data-testid="progress-issue-confirm"]').trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(ISSUE, {
			organisation: 'ORG-ACME',
			course: 'COURSE-2',
		})
		expect(toast.success).toHaveBeenCalledWith('Issued 2 certificates (1 skipped)')
		expect(wrapper.find('[role="dialog"]').exists()).toBe(false)
		// The dashboard and the grid are both read again.
		expect(
			callMock.mock.calls.filter(([url]) => url === DASHBOARD)
		).toHaveLength(2)
		expect(
			callMock.mock.calls.filter(([url]) => url === PROGRESS)
		).toHaveLength(2)
	})

	it('issue_error_keeps_the_dialog_open', async () => {
		const wrapper = await mountPage(
			standard({
				[ISSUE]: () =>
					Promise.reject(failure('PermissionError', 'You may not certify.')),
			})
		)

		await wrapper
			.get('[data-course="COURSE-1"] [data-testid="progress-issue-certificates"]')
			.trigger('click')
		await wrapper.get('[data-testid="progress-issue-confirm"]').trigger('click')
		await flushPromises()

		expect(toast.error).toHaveBeenCalledWith('You may not certify.')
		expect(wrapper.find('[role="dialog"]').exists()).toBe(true)
	})

	it('saves_the_five_nudge_values_and_shows_saved', async () => {
		const wrapper = await mountPage(
			standard({
				[NUDGES]: () =>
					Promise.resolve({
						never_signed_in: 0,
						after_days: 5,
						stalled: 1,
						interval_days: 14,
						weekly_digest: 1,
					}),
			})
		)

		// The switches start from the dashboard's nudges.
		expect(
			wrapper.get('[data-testid="nudge-never"]').attributes('aria-checked')
		).toBe('true')
		expect(
			wrapper.get('[data-testid="nudge-stalled"]').attributes('aria-checked')
		).toBe('false')

		await wrapper.get('[data-testid="nudge-never"]').trigger('click')
		await wrapper.get('[data-testid="nudge-stalled"]').trigger('click')
		await wrapper.get('[data-testid="nudge-weekly"]').trigger('click')
		await wrapper.get('[data-testid="nudge-after-days"] input').setValue('5')
		await wrapper.get('[data-testid="nudge-interval"] input').setValue('14')
		await wrapper.get('[data-testid="nudge-save"]').trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(NUDGES, {
			organisation: 'ORG-ACME',
			nudge_never_signed_in: 0,
			nudge_after_days: 5,
			nudge_stalled: 1,
			nudge_interval_days: 14,
			weekly_digest: 1,
			nudge_expiring_certificates: 0,
		})
		expect(toast.success).toHaveBeenCalledWith('Saved')
	})

	it('switches_organisation_and_reloads_from_scratch', async () => {
		const wrapper = await mountPage({
			[GET_MEMBERS]: () =>
				Promise.resolve({
					readonly: false,
					members: [
						memberRow(),
						memberRow({
							organisation: 'ORG-ZEN',
							organisation_name: 'Zenith Pvt',
							member: 'omar@zen.com',
							member_name: 'Omar Zen',
							email: 'omar@zen.com',
						}),
					],
				}),
			[DASHBOARD]: () =>
				Promise.resolve(dashboard({ organisation: 'ORG-ZEN' })),
			[PROGRESS]: () => Promise.resolve(progress()),
		})

		expect(wrapper.find('[data-testid="progress-org-select"]').exists()).toBe(
			true
		)
		await wrapper.get('[data-testid="progress-org-select"]').setValue('ORG-ZEN')
		await flushPromises()
		await flushPromises()

		const lastDashboard = callMock.mock.calls.filter(
			([url]) => url === DASHBOARD
		).at(-1)
		expect(lastDashboard).toEqual([DASHBOARD, { organisation: 'ORG-ZEN' }])
		expect(gridCall()).toMatchObject({ organisation: 'ORG-ZEN', start: 0 })
	})

	it('shows_a_skeleton_while_the_dashboard_is_pending', async () => {
		answer({
			[GET_MEMBERS]: () =>
				Promise.resolve({ readonly: false, members: [memberRow()] }),
			[DASHBOARD]: () => new Promise(() => {}),
			[PROGRESS]: () => new Promise(() => {}),
		})
		const wrapper = mount(OrganisationProgress, {
			props: { label: 'Organisation progress' },
		})
		await flushPromises()

		expect(wrapper.find('[data-testid="progress-loading"]').exists()).toBe(true)
		expect(wrapper.find('[data-testid="progress-paging"]').exists()).toBe(false)
	})

	it('says_so_when_the_organisation_owns_no_course', async () => {
		const wrapper = await mountPage(
			standard({}, { courses: [] }, { courses: [], rows: [], total: 0 })
		)

		expect(wrapper.get('[data-testid="progress-empty"]').text()).toBe(
			'This organisation owns no course yet.'
		)
		expect(wrapper.find('[data-testid="header-cell"]').exists()).toBe(false)
	})

	it('refuses_a_caller_without_an_organisation_role', async () => {
		answer({
			[GET_MEMBERS]: () =>
				Promise.reject(
					failure('PermissionError', 'You do not have an organisation role.')
				),
		})
		const wrapper = mount(OrganisationProgress, {
			props: { label: 'Organisation progress' },
		})
		await flushPromises()

		expect(wrapper.get('[data-testid="progress-refusal"]').text()).toBe(
			'You do not have an organisation role.'
		)
		expect(wrapper.find('[data-testid="dropdown"]').exists()).toBe(false)
	})
})
