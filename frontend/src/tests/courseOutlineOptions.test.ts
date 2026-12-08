import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, reactive } from 'vue'
import CourseOutline from '@/components/CourseOutline.vue'
import type { OutlineChapter } from '@/types'

const createResourceMock = vi.hoisted(() => vi.fn())

vi.mock('vue-router', () => ({
	useRoute: () => ({ params: {}, query: {} }),
	useRouter: () => ({ push: vi.fn() }),
}))

// The toolbar's search box and the two dropdowns are FormControls; the select
// variant renders a native select here so tests can drive it with setValue().
vi.mock('frappe-ui', () => ({
	createResource: createResourceMock,
	toast: { success: vi.fn(), error: vi.fn() },
	Button: {
		inheritAttrs: false,
		template: `<button v-bind="$attrs"><slot name="prefix" /><slot name="icon" /><slot /></button>`,
	},
	TextInput: {
		props: ['modelValue', 'type', 'placeholder'],
		emits: ['update:modelValue'],
		template: `<input :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" />`,
	},
	FormControl: {
		inheritAttrs: false,
		props: ['modelValue', 'type', 'options', 'placeholder', 'label'],
		emits: ['update:modelValue'],
		template: `
			<select
				v-if="type === 'select'"
				v-bind="$attrs"
				:value="modelValue"
				@change="$emit('update:modelValue', $event.target.value)"
			>
				<option
					v-for="option in options"
					:key="option.value"
					:value="option.value"
				>
					{{ option.label }}
				</option>
			</select>
			<input
				v-else
				v-bind="$attrs"
				:placeholder="placeholder"
				:value="modelValue"
				@input="$emit('update:modelValue', $event.target.value)"
			/>
		`,
	},
	Tooltip: {
		props: ['text'],
		template: `<span :data-tooltip="text"><slot /></span>`,
	},
}))

// Keeps the `list` prop readable off the component, so tests can tell the
// outline's own array from a derived copy, and disabled from enabled.
vi.mock('vuedraggable', () => ({
	default: {
		name: 'DraggableStub',
		props: ['list', 'disabled', 'itemKey', 'group'],
		template: `
			<div>
				<div v-for="item in list" :key="item.name">
					<slot name="item" :element="item" />
				</div>
			</div>
		`,
	},
}))

const outlineResource = reactive({
	data: [] as OutlineChapter[],
	loading: false,
	fetch: vi.fn(),
	reload: vi.fn(),
})
createResourceMock.mockImplementation((options: { url: string }) =>
	options.url === 'lms.lms.utils.get_course_outline'
		? outlineResource
		: reactive({ loading: false, submit: vi.fn() })
)

// Two chapters, five lessons, every kind and both extra states present: one
// locked (the quiz) and one scheduled (the assignment).
const chapters: OutlineChapter[] = [
	{
		name: 'CH-1',
		title: 'Getting started',
		idx: 1,
		lessons: [
			{
				name: 'L-1',
				title: 'Welcome video',
				number: '1-1',
				icon: 'icon-youtube',
			},
			{
				name: 'L-2',
				title: 'Site safety quiz',
				number: '1-2',
				icon: 'icon-quiz',
				locked: 1,
			},
		],
	},
	{
		name: 'CH-2',
		title: 'Materials',
		idx: 2,
		lessons: [
			{
				name: 'L-3',
				title: 'Reading list',
				number: '2-1',
				icon: 'icon-list',
			},
			{
				name: 'L-4',
				title: 'Concrete assignment',
				number: '2-2',
				icon: 'icon-assignment',
				release_at: '2026-12-20 09:00:00',
			},
			{ name: 'L-5', title: 'Deep dive', number: '2-3', icon: 'icon-code' },
		],
	},
]

const mountOutline = (props: Record<string, unknown> = {}) =>
	mount(CourseOutline, {
		props: {
			courseName: 'COURSE-1',
			title: 'Chapters',
			allowEdit: true,
			...props,
		},
		global: {
			// `__` is read off globalProperties by the template's render context.
			mocks: { __: (text: string) => text, $dialog: vi.fn() },
			provide: { $user: { data: { name: 'admin@example.com' } } },
		},
	})

const drags = (wrapper: ReturnType<typeof mountOutline>) =>
	wrapper.findAllComponents({ name: 'DraggableStub' })

const chapterDrag = (wrapper: ReturnType<typeof mountOutline>) =>
	drags(wrapper)[0]

// Lesson draggables live inside open chapters' disclosure panels.
const lessonRows = (wrapper: ReturnType<typeof mountOutline>) =>
	wrapper.findAll('[data-testid="outline-lesson"]')

const optionLabels = (wrapper: ReturnType<typeof mountOutline>) =>
	wrapper
		.findAll('[data-testid="outline-filter"] option')
		.map((option) => option.text())

const expandAll = async (wrapper: ReturnType<typeof mountOutline>) => {
	await wrapper.get('[data-testid="outline-expand-all"]').trigger('click')
	await nextTick()
}

beforeEach(() => {
	outlineResource.data = chapters.map((chapter) => ({ ...chapter }))
})

afterEach(() => {
	vi.useRealTimers()
})

describe('CourseOutline toolbar visibility', () => {
	it('renders no toolbar in read-only mode', () => {
		const wrapper = mountOutline({ allowEdit: false })

		for (const id of [
			'outline-search',
			'outline-filter',
			'outline-sort',
			'outline-expand-all',
			'outline-collapse-all',
			'outline-count',
			'outline-reset',
		]) {
			expect(wrapper.find(`[data-testid="${id}"]`).exists()).toBe(false)
		}
		// The outline itself is untouched: lessons still list and drag stays off,
		// exactly as before the toolbar existed.
		expect(wrapper.text()).toContain('Welcome video')
		expect(chapterDrag(wrapper).props('disabled')).toBe(true)
	})
})

describe('CourseOutline count line', () => {
	it('counts every lesson and chapter when nothing is narrowed', () => {
		const wrapper = mountOutline()

		expect(wrapper.get('[data-testid="outline-count"]').text()).toBe(
			'5 lessons in 2 chapters'
		)
		// With no option active the Draggable holds the outline's own array, so
		// reordering keeps mutating outline.data in place as it always has.
		expect(chapterDrag(wrapper).props('list')).toBe(outlineResource.data)
		expect(chapterDrag(wrapper).props('disabled')).toBe(false)
	})

	it('reads correctly for one lesson in one chapter', () => {
		outlineResource.data = [
			{ ...chapters[0], lessons: [chapters[0].lessons![0]!] },
		]
		const wrapper = mountOutline()

		expect(wrapper.get('[data-testid="outline-count"]').text()).toBe(
			'1 lesson in 1 chapter'
		)
	})

	it('offers nothing to search, filter or sort while the course has no chapters', () => {
		outlineResource.data = []
		const wrapper = mountOutline()

		expect(wrapper.find('[data-testid="outline-search"]').exists()).toBe(false)
		expect(wrapper.find('[data-testid="outline-count"]').exists()).toBe(false)
		// Adding the first chapter is still one click away.
		expect(wrapper.text()).toContain('Add')
	})
})

describe('CourseOutline search', () => {
	it('applies after the 300 ms debounce and hides chapters without a match', async () => {
		vi.useFakeTimers()
		const wrapper = mountOutline()
		await expandAll(wrapper)
		await wrapper.get('[data-testid="outline-search"]').setValue('safety')

		// Before the debounce fires, nothing has moved yet.
		await vi.advanceTimersByTimeAsync(100)
		expect(wrapper.text()).toContain('Reading list')

		await vi.advanceTimersByTimeAsync(200)
		await nextTick()

		// "Materials" has no lesson matching "safety": the chapter is hidden.
		expect(wrapper.text()).not.toContain('Reading list')
		expect(wrapper.text()).toContain('Site safety quiz')
		expect(wrapper.get('[data-testid="outline-count"]').text()).toBe(
			'1 of 5 lessons'
		)
		expect(wrapper.text()).toContain(
			'Drag to reorder is off while the outline is searched, filtered or sorted.'
		)
		expect(chapterDrag(wrapper).props('disabled')).toBe(true)
		// The outline's own data is untouched by the search.
		expect(outlineResource.data[0].lessons).toHaveLength(2)
		expect(outlineResource.data[1].lessons).toHaveLength(3)

		await wrapper.get('[data-testid="outline-reset"]').trigger('click')
		await nextTick()
		expect(wrapper.text()).toContain('Reading list')
		expect(chapterDrag(wrapper).props('list')).toBe(outlineResource.data)
		expect(chapterDrag(wrapper).props('disabled')).toBe(false)
	})
})

describe('CourseOutline filter', () => {
	it('offers one entry per kind present plus the scheduled and locked states', () => {
		const wrapper = mountOutline()

		expect(optionLabels(wrapper)).toEqual([
			'All lessons',
			'Video',
			'Quiz',
			'Assignment',
			'Programming Exercise',
			'Lesson',
			'Scheduled lessons',
			'Locked lessons',
		])
	})

	it('offers only the entries this course can match', () => {
		outlineResource.data = [
			{
				name: 'CH-1',
				title: 'One',
				idx: 1,
				lessons: [
					{
						name: 'L-1',
						title: 'A video',
						number: '1-1',
						icon: 'icon-youtube',
					},
					{
						name: 'L-2',
						title: 'Plain notes',
						number: '1-2',
						icon: 'icon-list',
					},
				],
			},
		]
		const wrapper = mountOutline()

		expect(optionLabels(wrapper)).toEqual(['All lessons', 'Video', 'Lesson'])
	})

	it('narrows to one kind on a derived list without mutating the outline', async () => {
		const wrapper = mountOutline()
		await expandAll(wrapper)

		await wrapper
			.get('[data-testid="outline-filter"]')
			.setValue('kind:icon-assignment')
		await nextTick()

		expect(lessonRows(wrapper).map((row) => row.text())).toEqual([
			'Concrete assignment',
		])
		expect(wrapper.text()).not.toContain('Getting started')
		expect(wrapper.get('[data-testid="outline-count"]').text()).toBe(
			'1 of 5 lessons'
		)
		// Both drags are off while the view is not the course order.
		expect(chapterDrag(wrapper).props('disabled')).toBe(true)
		for (const drag of drags(wrapper)) {
			expect(drag.props('disabled')).toBe(true)
		}
		// The course order itself: five lessons, still in place.
		expect(outlineResource.data[0].lessons).toHaveLength(2)
		expect(outlineResource.data[1].lessons).toHaveLength(3)
	})

	it('picks the scheduled and locked lessons', async () => {
		const wrapper = mountOutline()
		await expandAll(wrapper)
		const filter = wrapper.get('[data-testid="outline-filter"]')

		await filter.setValue('scheduled')
		await nextTick()
		expect(lessonRows(wrapper).map((row) => row.text())).toEqual([
			'Concrete assignment',
		])

		await filter.setValue('locked')
		await nextTick()
		// A locked row also carries its lock reason, so match on the title.
		expect(lessonRows(wrapper).map((row) => row.text())).toEqual([
			expect.stringContaining('Site safety quiz'),
		])
	})
})

describe('CourseOutline sort', () => {
	it('orders lessons within each chapter and turns drag off', async () => {
		const wrapper = mountOutline()
		await expandAll(wrapper)

		await wrapper.get('[data-testid="outline-sort"]').setValue('title-asc')
		await nextTick()
		// The locked quiz row also carries its lock reason, so match titles only.
		expect(lessonRows(wrapper).map((row) => row.text())).toEqual([
			expect.stringContaining('Site safety quiz'),
			expect.stringContaining('Welcome video'),
			expect.stringContaining('Concrete assignment'),
			expect.stringContaining('Deep dive'),
			expect.stringContaining('Reading list'),
		])
		// Sorting hides nothing, so the count stays whole — but the order on
		// screen is no longer the course order, so drag is off.
		expect(wrapper.get('[data-testid="outline-count"]').text()).toBe(
			'5 lessons in 2 chapters'
		)
		expect(chapterDrag(wrapper).props('disabled')).toBe(true)

		await wrapper.get('[data-testid="outline-sort"]').setValue('title-desc')
		await nextTick()
		expect(lessonRows(wrapper).map((row) => row.text())).toEqual([
			expect.stringContaining('Welcome video'),
			expect.stringContaining('Site safety quiz'),
			expect.stringContaining('Reading list'),
			expect.stringContaining('Deep dive'),
			expect.stringContaining('Concrete assignment'),
		])
	})
})

describe('CourseOutline reset', () => {
	it('restores the original list object and re-enables drag', async () => {
		const wrapper = mountOutline()

		await wrapper
			.get('[data-testid="outline-filter"]')
			.setValue('kind:icon-quiz')
		await nextTick()
		expect(chapterDrag(wrapper).props('list')).not.toBe(outlineResource.data)

		await wrapper.get('[data-testid="outline-reset"]').trigger('click')
		await nextTick()

		expect(chapterDrag(wrapper).props('list')).toBe(outlineResource.data)
		expect(chapterDrag(wrapper).props('disabled')).toBe(false)
		expect(wrapper.find('[data-testid="outline-reset"]').exists()).toBe(false)
		expect(wrapper.get('[data-testid="outline-count"]').text()).toBe(
			'5 lessons in 2 chapters'
		)
		expect(wrapper.text()).toContain('Welcome video')
		// Chapter 2 is closed again after the reset, so its header is the probe.
		expect(wrapper.text()).toContain('Materials')
	})
})

describe('CourseOutline expand and collapse all', () => {
	it('opens and closes every chapter, then leaves each toggle working', async () => {
		const wrapper = mountOutline()

		// Default: only the first chapter opens.
		expect(wrapper.text()).toContain('Welcome video')
		expect(wrapper.text()).not.toContain('Reading list')

		await wrapper.get('[data-testid="outline-expand-all"]').trigger('click')
		await nextTick()
		expect(wrapper.text()).toContain('Reading list')
		expect(wrapper.text()).toContain('Deep dive')
		// Expand all is a view option, not a reorder option: drag stays on.
		expect(chapterDrag(wrapper).props('disabled')).toBe(false)

		await wrapper.get('[data-testid="outline-collapse-all"]').trigger('click')
		await nextTick()
		expect(wrapper.text()).not.toContain('Welcome video')
		expect(wrapper.text()).not.toContain('Reading list')

		// Each chapter's own toggle still works afterwards.
		const header = wrapper
			.findAll('button')
			.find((button) => button.text().includes('Materials'))
		expect(header).toBeDefined()
		await header!.trigger('click')
		await nextTick()

		expect(wrapper.text()).toContain('Reading list')
		expect(wrapper.text()).not.toContain('Welcome video')
	})

	it('keeps the forced state for chapters that come back after a search', async () => {
		const wrapper = mountOutline()
		await expandAll(wrapper)
		expect(wrapper.text()).toContain('Reading list')

		// The second chapter is hidden by a search and shown again: it is a new
		// row, and arrives as "Expand all" asked, not as its default.
		await wrapper.get('[data-testid="outline-search"]').setValue('welcome')
		await nextTick()
		await new Promise((resolve) => setTimeout(resolve, 350))
		await nextTick()
		expect(wrapper.text()).not.toContain('Materials')

		await wrapper.get('[data-testid="outline-reset"]').trigger('click')
		await nextTick()
		expect(wrapper.text()).toContain('Reading list')
	})
})
