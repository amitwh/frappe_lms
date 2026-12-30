import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import { defineComponent, h } from 'vue'

vi.stubGlobal('__', (text: string) => text)

// The list the page reads from, held so a test can move its sort the way
// ListPage's header sort does: update() lands as Object.assign on this object.
const listState = {
	data: [] as Record<string, unknown>[],
	orderBy: 'creation desc',
	update: vi.fn(),
	reload: vi.fn(),
	list: { loading: false },
	loading: false,
	hasNextPage: false,
	next: vi.fn(),
	pageLength: 24,
}

const { toastMock, downloadMethodFileMock } = vi.hoisted(() => ({
	toastMock: { success: vi.fn(), error: vi.fn() },
	downloadMethodFileMock: vi.fn(),
}))

vi.mock('frappe-ui', () => ({
	Button: defineComponent({
		props: ['label'],
		emits: ['click'],
		setup:
			(p, { emit, slots }) =>
			() =>
				h(
					'button',
					{ onClick: () => emit('click') },
					p.label ?? slots.default?.()
				),
	}),
	usePageMeta: vi.fn(),
	toast: toastMock,
	call: vi.fn(),
	createListResource: vi.fn(() => listState),
	createResource: vi.fn(() => ({ data: null, reload: vi.fn(), submit: vi.fn() })),
}))

// Only what the assertions read: the filter strip and the header actions row.
vi.mock('@/components/Layouts/pages/ListPage.vue', () => ({
	default: defineComponent({
		name: 'ListPageStub',
		props: ['breadcrumbs', 'title', 'rows', 'columns'],
		setup:
			(_, { slots }) =>
			() =>
				h('div', [
					h('div', { 'data-testid': 'filters' }, slots.filters?.()),
					h('div', { 'data-testid': 'actions' }, slots.actions?.()),
				]),
	}),
}))

vi.mock('@/components/Controls/Link.vue', () => ({
	default: defineComponent({
		props: ['doctype', 'modelValue', 'placeholder'],
		emits: ['update:modelValue'],
		setup:
			(p, { emit }) =>
			() =>
				h('input', {
					'data-testid': `link-${p.doctype}`,
					value: p.modelValue,
					onInput: (e: Event) =>
						emit('update:modelValue', (e.target as HTMLInputElement).value),
				}),
	}),
}))

// sessionStore imports frappe-ui itself and would bypass the mock above.
vi.mock('@/stores/session', () => ({
	sessionStore: () => ({ brand: { favicon: '' } }),
}))

vi.mock('@/utils/dashboard/export', () => ({
	downloadMethodFile: downloadMethodFileMock,
}))

import QuizSubmissions from '@/pages/QuizSubmissions.vue'

const Stub = defineComponent({ render: () => h('div') })

const makeRouter = (): Router =>
	createRouter({
		history: createMemoryHistory(),
		routes: [
			{ path: '/courses', name: 'Courses', component: Stub },
			{ path: '/quizzes', name: 'Quizzes', component: Stub },
			{
				path: '/quizzes/submissions',
				name: 'QuizSubmissions',
				component: Stub,
			},
		],
	})

const mountPage = async (
	router: Router,
	user: Record<string, unknown> = {
		name: 'staff@example.com',
		is_moderator: 1,
	}
) => {
	await router.push('/quizzes/submissions')
	const wrapper = mount(QuizSubmissions, {
		global: {
			plugins: [router],
			// vi.stubGlobal doesn't reach a template's `_ctx.__`.
			mocks: { __: (text: string) => text },
			provide: {
				$user: { data: user },
				$dayjs: () => ({ format: () => '01 Jan 2026' }),
			},
		},
	})
	await flushPromises()
	return wrapper
}

const exportButton = (wrapper: VueWrapper) =>
	wrapper.find('[data-testid="actions"] button[aria-label="Export"]')

const setFilter = async (
	wrapper: VueWrapper,
	doctype: string,
	value: string
) => {
	await wrapper.find(`[data-testid="link-${doctype}"]`).setValue(value)
	await flushPromises()
}

beforeEach(() => {
	vi.clearAllMocks()
	listState.data = []
	listState.orderBy = 'creation desc'
	downloadMethodFileMock.mockResolvedValue(undefined)
})

// The page is staff-only by construction: onMounted turns a learner away, so
// whoever reaches the page may see every control on it — the export inherits
// that gate rather than re-deriving it. These tests mount as staff.
describe('QuizSubmissions export control', () => {
	it('renders the export button for a staff caller', async () => {
		const wrapper = await mountPage(makeRouter())

		expect(exportButton(wrapper).exists()).toBe(true)
		// Next to the filters, on a page that rendered its list machinery.
		expect(wrapper.find('[data-testid="link-LMS Quiz"]').exists()).toBe(true)
	})

	// A learner is turned away by the page's own onMounted check; the control
	// never reaches one because the page never stays up for one.
	it('redirects a learner away from the page', async () => {
		const router = makeRouter()
		await router.push('/quizzes/submissions')
		await mountPage(router, { name: 'learner@example.com' })

		expect(router.currentRoute.value.path).toBe('/courses')
	})

	it('sends the endpoint the current filters and the default format', async () => {
		const router = makeRouter()
		await router.push('/quizzes/submissions')
		const wrapper = await mountPage(router)

		await setFilter(wrapper, 'LMS Quiz', 'QZ-1')
		await setFilter(wrapper, 'User', 'member@example.com')
		await setFilter(wrapper, 'LMS Course', 'CRS-1')
		await exportButton(wrapper).trigger('click')
		await flushPromises()

		expect(downloadMethodFileMock).toHaveBeenCalledTimes(1)
		expect(downloadMethodFileMock).toHaveBeenCalledWith(
			'lms.lms.dashboard.quiz.export_quiz_submissions',
			{
				quiz: 'QZ-1',
				member: 'member@example.com',
				course: 'CRS-1',
				order_by: 'creation',
				order: 'desc',
				file_format: 'xlsx',
			},
			'quiz-submissions.xlsx'
		)
	})

	it('omits the filters left empty rather than sending blank ones', async () => {
		const wrapper = await mountPage(makeRouter())

		await exportButton(wrapper).trigger('click')
		await flushPromises()

		const params = downloadMethodFileMock.mock.calls[0][1] as Record<
			string,
			string
		>
		expect(params.quiz).toBeUndefined()
		expect(params.member).toBeUndefined()
		expect(params.course).toBeUndefined()
		expect(params.file_format).toBe('xlsx')
	})

	it('carries the list sort the header last set, and omits a cleared one', async () => {
		const wrapper = await mountPage(makeRouter())

		// What ListPage's onSort writes into the resource for a header click.
		listState.orderBy = 'member_name asc'
		await exportButton(wrapper).trigger('click')
		await flushPromises()

		expect(downloadMethodFileMock).toHaveBeenCalledWith(
			'lms.lms.dashboard.quiz.export_quiz_submissions',
			expect.objectContaining({ order_by: 'member_name', order: 'asc' }),
			'quiz-submissions.xlsx'
		)

		// A cleared sort goes out as an empty string; the export then sends no
		// order at all and the server falls back to its own creation desc.
		listState.orderBy = ''
		await exportButton(wrapper).trigger('click')
		await flushPromises()

		const last = downloadMethodFileMock.mock.calls.at(-1) as unknown[]
		expect(last[1]).not.toHaveProperty('order_by')
		expect(last[1]).not.toHaveProperty('order')
	})

	// A refusal comes back as the error's message; the export reads it out
	// rather than dying quietly, the way the dashboard's export reports.
	it('reports a failed export in a toast', async () => {
		downloadMethodFileMock.mockRejectedValue({ message: 'Too many rows' })
		const wrapper = await mountPage(makeRouter())

		await exportButton(wrapper).trigger('click')
		await flushPromises()

		expect(toastMock.error).toHaveBeenCalledWith('Too many rows')
	})

	// downloadMethodFile always rejects with an Error whose message is filled —
	// the server's words or a status fallback — so the generic words here are
	// for the exotic rejection that carries no message at all.
	it('falls back to its own words when a refusal carries none', async () => {
		downloadMethodFileMock.mockRejectedValue({
			messages: ['Refused by the export cap'],
		})
		const wrapper = await mountPage(makeRouter())

		await exportButton(wrapper).trigger('click')
		await flushPromises()

		expect(toastMock.error).toHaveBeenCalledWith(
			'Could not export the submissions'
		)
	})
})
