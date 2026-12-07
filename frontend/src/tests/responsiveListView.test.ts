/** Selection in ResponsiveListView. */
import { describe, expect, it, vi } from 'vitest'
import { h, nextTick, ref } from 'vue'
import { mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'

const { mobile } = vi.hoisted(() => ({ mobile: { value: true } }))

vi.mock('@/utils/composables', async () => {
	const { computed } = await import('vue')
	return {
		MOBILE_BREAKPOINT: 640,
		useScreenSize: () => ({ isMobile: computed(() => mobile.value) }),
	}
})

// The stubs below are trimmed copies of the frappe-ui components they stand in for, kept faithful on the one thing under test: where the selection lives.
vi.mock('frappe-ui/experimental', async () => {
	const { computed, defineComponent, inject, provide, reactive, watch } =
		await import('vue')

	const ListView = defineComponent({
		name: 'ListView',
		inheritAttrs: false,
		props: {
			columns: { type: Array, default: () => [] },
			rows: { type: Array, default: () => [] },
			rowKey: { type: String, required: true },
			options: { type: Object, default: () => ({}) },
		},
		emits: ['update:selections'],
		setup(props, { emit, expose }) {
			const selections = reactive(new Set())
			watch(selections, (value) => emit('update:selections', value))

			function toggleRow(rowKey: unknown) {
				if (!selections.delete(rowKey)) selections.add(rowKey)
			}

			function toggleAllRows(select: boolean) {
				if (!select) {
					selections.clear()
					return
				}
				for (const row of props.rows as Record<string, unknown>[]) {
					selections.add(row[props.rowKey])
				}
			}

			// ListSelectBanner reads the selection by injection, including when it is written into the default slot the way this component writes it.
			provide(
				'list',
				computed(() => ({
					rowKey: props.rowKey,
					rows: props.rows,
					columns: props.columns,
					options: props.options,
					selections,
					allRowsSelected: selections.size === props.rows.length,
					toggleRow,
					toggleAllRows,
				}))
			)

			expose({ selections, toggleRow, toggleAllRows })
			return {}
		},
		// Both wrappers are copied verbatim from frappe-ui's ListView.vue, class lists included.
		template: `<div class="relative flex w-full flex-1 flex-col overflow-x-auto">
			<div
				class="flex w-max min-w-full flex-col overflow-y-hidden"
				data-testid="listview"
				v-bind="$attrs"
			><slot /></div>
		</div>`,
	})

	const ListSelectBanner = defineComponent({
		name: 'ListSelectBanner',
		inheritAttrs: false,
		setup() {
			const list = inject<{ value: Record<string, any> }>('list')!
			const bannerProps = computed(() => ({
				selections: list.value.selections,
				allRowsSelected: list.value.allRowsSelected,
				selectAll: () => list.value.toggleAllRows(true),
				unselectAll: () => list.value.toggleAllRows(false),
			}))
			return { list, bannerProps }
		},
		template: `<div
			v-if="list.selections.size"
			data-testid="select-banner"
			v-bind="$attrs"
		><slot name="actions" v-bind="bannerProps" /></div>`,
	})

	const passthrough = (testid: string) => ({
		inheritAttrs: false,
		template: `<div data-testid="${testid}" v-bind="$attrs"><slot /></div>`,
	})

	return {
		ListView,
		ListSelectBanner,
		ListHeader: passthrough('list-header'),
		// The default slot falls back to the label, the way frappe-ui's own
		// ListHeaderItem does, and the root is a single node so `role` and
		// `aria-sort` fall through to it.
		ListHeaderItem: {
			props: ['item'],
			template:
				'<div><slot name="prefix" :item="item" /><slot>{{ item.label }}</slot></div>',
		},
		ListRows: { template: '<div data-testid="list-rows" />' },
		ListRowItem: { template: '<div><slot /></div>' },
	}
})

vi.mock('frappe-ui', async () => {
	const { defineComponent } = await import('vue')

	const Checkbox = defineComponent({
		name: 'Checkbox',
		inheritAttrs: false,
		props: { modelValue: Boolean, size: String },
		emits: ['update:modelValue'],
		setup(_props, { emit }) {
			function onChange(event: Event) {
				emit('update:modelValue', (event.target as HTMLInputElement).checked)
			}
			return { onChange }
		},
		template: `<input
			type="checkbox"
			data-testid="row-checkbox"
			v-bind="$attrs"
			:checked="modelValue"
			@change="onChange"
		/>`,
	})

	return { Checkbox }
})

vi.stubGlobal('__', (text: string) => text)

// frappe's translation layer patches String.prototype.format onto the page at runtime; every list page in this app calls it, so the tests get it too.
String.prototype.format = function (this: string, ...args: unknown[]): string {
	return this.replace(/{(\d+)}/g, (match, index) =>
		args[Number(index)] === undefined ? match : String(args[Number(index)])
	)
}

const ROWS = [
	{ name: 'a', title: 'Alpha', modified: '01 Jan 2026' },
	{ name: 'b', title: 'Beta', modified: '02 Jan 2026' },
]

const COLUMNS = [
	{ label: 'Title', key: 'title', width: 2 },
	{ label: 'Updated On', key: 'modified', width: 1 },
]

type BannerProps = {
	selections: Set<unknown>
	allRowsSelected: boolean
	selectAll: () => void
	unselectAll: () => void
}

async function mountList(options?: Record<string, unknown>, withBanner = true) {
	const { default: ResponsiveListView } = await import(
		'@/components/ResponsiveListView.vue'
	)
	const banner = ref<BannerProps | null>(null)
	const wrapper = mount(ResponsiveListView, {
		props: { columns: COLUMNS, rows: ROWS, rowKey: 'name', options },
		slots: withBanner
			? {
					'selection-actions': (props: BannerProps) => {
						banner.value = props
						return h('button', { class: 'bulk-delete' }, 'Delete')
					},
			  }
			: {},
		// `__` in a template compiles to `_ctx.__`, which resolves through the instance rather than globalThis, so stubGlobal alone does not reach it.
		global: {
			mocks: { __: (text: string) => text },
			stubs: { 'router-link': { template: '<a><slot /></a>' } },
		},
	})
	await nextTick()
	return { wrapper, banner }
}

const routedOptions = {
	selectable: true,
	getRowRoute: (row: Record<string, unknown>) => `/quizzes/${row.name}`,
}

async function selectFirstRow(wrapper: VueWrapper) {
	await wrapper.findAll('[data-testid="row-checkbox"]')[0].setValue(true)
	await nextTick()
}

function clickCard(wrapper: VueWrapper, index: number) {
	const event = new MouseEvent('click', { bubbles: true, cancelable: true })
	wrapper
		.findAll('li')
		[index].element.querySelector('[data-list-card]')!
		.dispatchEvent(event)
	return event
}

describe('ResponsiveListView selection on a phone', () => {
	it('offers a named checkbox per card and opens the page banner from it', async () => {
		mobile.value = true
		const { wrapper, banner } = await mountList(routedOptions)

		const boxes = wrapper.findAll('[data-testid="row-checkbox"]')
		expect(boxes).toHaveLength(ROWS.length)
		// A bare checkbox says nothing about what it selects.
		expect(boxes[0].attributes('aria-label')).toBe('Select Alpha')
		expect(wrapper.find('[data-testid="select-banner"]').exists()).toBe(false)

		await selectFirstRow(wrapper)

		expect(wrapper.find('[data-testid="select-banner"]').exists()).toBe(true)
		expect(wrapper.find('button.bulk-delete').exists()).toBe(true)
		expect(Array.from(banner.value!.selections)).toEqual(['a'])
	})

	it('toggles one row per tap, and a second tap clears it', async () => {
		mobile.value = true
		const { wrapper, banner } = await mountList(routedOptions)
		const box = () => wrapper.findAll('[data-testid="row-checkbox"]')[0]

		await selectFirstRow(wrapper)
		expect(Array.from(banner.value!.selections)).toEqual(['a'])
		expect((box().element as HTMLInputElement).checked).toBe(true)

		await box().setValue(false)
		await nextTick()
		expect(banner.value?.selections.size ?? 0).toBe(0)
		expect((box().element as HTMLInputElement).checked).toBe(false)
	})

	it('clears the selection from the slot, the way a page ends a bulk action', async () => {
		mobile.value = true
		const { wrapper, banner } = await mountList(routedOptions)
		await selectFirstRow(wrapper)

		banner.value!.unselectAll()
		await nextTick()

		expect(banner.value!.selections.size).toBe(0)
		expect(wrapper.find('[data-testid="select-banner"]').exists()).toBe(false)
	})

	it('selects every row when the banner asks for all of them', async () => {
		mobile.value = true
		const { wrapper, banner } = await mountList(routedOptions)
		await selectFirstRow(wrapper)

		banner.value!.selectAll()
		await nextTick()

		expect(Array.from(banner.value!.selections)).toEqual(['a', 'b'])
	})
})

describe('ResponsiveListView cards and row navigation', () => {
	it('leaves a card free to navigate while nothing is selected', async () => {
		mobile.value = true
		const { wrapper } = await mountList(routedOptions)

		expect(clickCard(wrapper, 1).defaultPrevented).toBe(false)
	})

	// A card is the row's own link; once a selection is open, following it would throw the moderator off the page and drop what they had picked.
	it('turns a card into a selection target while a selection is open', async () => {
		mobile.value = true
		const { wrapper, banner } = await mountList(routedOptions)
		await selectFirstRow(wrapper)

		const card = wrapper
			.findAll('li')[1]
			.element.querySelector('[data-list-card]') as HTMLElement
		expect(card.tagName).toBe('DIV')
		expect(card.getAttribute('href')).toBeNull()

		clickCard(wrapper, 1)
		await nextTick()

		expect(Array.from(banner.value!.selections)).toEqual(['a', 'b'])
	})

	it('holds back the page row handler while a selection is open', async () => {
		mobile.value = true
		const onRowClick = vi.fn()
		const { wrapper, banner } = await mountList({
			selectable: true,
			onRowClick,
		})

		clickCard(wrapper, 0)
		await nextTick()
		expect(onRowClick).toHaveBeenCalledTimes(1)

		await selectFirstRow(wrapper)
		clickCard(wrapper, 1)
		await nextTick()

		expect(onRowClick).toHaveBeenCalledTimes(1)
		expect(Array.from(banner.value!.selections)).toEqual(['a', 'b'])
	})
})

describe('ResponsiveListView without selection', () => {
	it('gives a page that never asked to be selectable no checkbox', async () => {
		mobile.value = true
		const { wrapper } = await mountList({
			getRowRoute: (row: Record<string, unknown>) => `/courses/${row.name}`,
		})

		expect(wrapper.find('[data-testid="row-checkbox"]').exists()).toBe(false)
		expect(wrapper.findAll('li')).toHaveLength(ROWS.length)
		expect(wrapper.findAll('li')[0].text()).toContain('Alpha')
	})

	it('gives a selectable page with no bulk actions no dead-end checkbox', async () => {
		mobile.value = true
		const { wrapper } = await mountList({ selectable: true }, false)

		expect(wrapper.find('[data-testid="row-checkbox"]').exists()).toBe(false)
	})
})

/** frappe-ui hands its rows a box it has already clipped (`overflow-y-hidden`), and supplies the scrolling itself in ListRows. */
describe('ResponsiveListView card scrolling', () => {
	it('leaves the selection banner outside the rows, so it does not scroll away', async () => {
		mobile.value = true
		const { wrapper } = await mountList(routedOptions)
		await selectFirstRow(wrapper)

		const banner = wrapper.find('[data-testid="select-banner"]').element
		const list = wrapper.find('ul').element
		expect(banner.contains(list)).toBe(false)
	})
})

/** Sorting lives in the desk header alone: the phone cards have no heads. */
describe('ResponsiveListView sorting in the desk header', () => {
	const SORTABLE_COLUMNS = [
		{ label: 'Title', key: 'title', width: 2, sortable: true },
		{
			label: 'Updated On',
			key: 'modified',
			width: 1,
			sortable: { defaultDirection: 'desc' },
		},
	]

	async function mountSortable(
		props: Record<string, unknown> = {},
		phone = false
	) {
		const { default: ResponsiveListView } = await import(
			'@/components/ResponsiveListView.vue'
		)
		mobile.value = phone
		const wrapper = mount(ResponsiveListView, {
			props: {
				columns: SORTABLE_COLUMNS,
				rows: ROWS,
				rowKey: 'name',
				...props,
			},
			global: {
				mocks: { __: (text: string) => text },
				stubs: { 'router-link': { template: '<a><slot /></a>' } },
			},
		})
		await nextTick()
		return wrapper
	}

	const header = (wrapper: any) =>
		wrapper.find('[data-testid="list-header"]')
	const sortButtons = (wrapper: any) =>
		header(wrapper).findAll('button[type="button"]')

	it('turns a sortable column header into a button, and leaves a plain column a label', async () => {
		const mixed = [
			{ label: 'Title', key: 'title', width: 2, sortable: true },
			{ label: 'Updated On', key: 'modified', width: 1 },
		]
		const { default: ResponsiveListView } = await import(
			'@/components/ResponsiveListView.vue'
		)
		mobile.value = false
		const wrapper = mount(ResponsiveListView, {
			props: {
				columns: mixed,
				rows: ROWS,
				rowKey: 'name',
				canSort: true,
			},
			global: { mocks: { __: (t: string) => t } },
		})
		await nextTick()

		expect(sortButtons(wrapper)).toHaveLength(1)
		expect(sortButtons(wrapper)[0].text()).toContain('Title')
		// The plain column keeps the frappe-ui label rendering.
		expect(header(wrapper).text()).toContain('Updated On')
	})

	it('offers no button, even for a sortable column, when the caller cannot sort', async () => {
		const wrapper = await mountSortable()

		expect(sortButtons(wrapper)).toHaveLength(0)
	})

	it('emits the ascending state on the first click', async () => {
		const wrapper = await mountSortable({ canSort: true })

		await sortButtons(wrapper)[0].trigger('click')

		expect(wrapper.emitted('update:sort')).toEqual([
			[{ key: 'title', direction: 'asc' }],
		])
	})

	it('flips the sorted column to descending on the next click', async () => {
		const wrapper = await mountSortable({
			canSort: true,
			sort: { key: 'title', direction: 'asc' },
		})

		await sortButtons(wrapper)[0].trigger('click')

		expect(wrapper.emitted('update:sort')?.at(-1)).toEqual([
			{ key: 'title', direction: 'desc' },
		])
	})

	it('opens a column that asks for it in descending order', async () => {
		const wrapper = await mountSortable({ canSort: true })

		await sortButtons(wrapper)[1].trigger('click')

		expect(wrapper.emitted('update:sort')?.at(-1)).toEqual([
			{ key: 'modified', direction: 'desc' },
		])
	})

	it('marks the sorted column ascending and a sortable unsorted one none', async () => {
		const wrapper = await mountSortable({
			canSort: true,
			sort: { key: 'title', direction: 'asc' },
		})
		const items = header(wrapper).findAll('[aria-sort]')

		expect(items).toHaveLength(2)
		expect(items[0].attributes('aria-sort')).toBe('ascending')
		expect(items[0].attributes('role')).toBe('columnheader')
		expect(items[1].attributes('aria-sort')).toBe('none')
		expect(items[1].attributes('role')).toBe('columnheader')

		await wrapper.setProps({ sort: { key: 'title', direction: 'desc' } })
		await nextTick()
		expect(items[0].attributes('aria-sort')).toBe('descending')
	})

	it('adds no role or aria-sort when the caller cannot sort', async () => {
		const wrapper = await mountSortable()

		expect(header(wrapper).findAll('[role="columnheader"]')).toHaveLength(0)
		expect(header(wrapper).findAll('[aria-sort]')).toHaveLength(0)
	})

	it('keeps the phone cards free of any sort control', async () => {
		const wrapper = await mountSortable({ canSort: true }, true)

		expect(wrapper.findAll('button[type="button"]')).toHaveLength(0)
	})
})
