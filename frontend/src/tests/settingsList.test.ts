/**
 * SettingsList: the one layout behind every settings panel.
 *
 * A panel declares columns and never writes cell markup, so what has to hold
 * here is that each column type reads its row through its own accessors, that
 * the cells a user operates do not also open the row, and that an empty result
 * says something different when a search caused it.
 */
import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { markRaw } from 'vue'
import type { SettingsListColumn, SettingsListRow } from '@/types'

vi.mock('frappe-ui', () => ({
	Avatar: {
		props: ['image', 'label'],
		template: `<span data-testid="avatar" :data-label="label" />`,
	},
	Badge: {
		props: ['theme'],
		template: `<span data-testid="badge" :data-theme="theme"><slot /></span>`,
	},
	Button: {
		emits: ['click'],
		template: `<button data-testid="button" @click="$emit('click')"><slot name="prefix" /><slot /></button>`,
	},
	Dropdown: {
		props: ['options'],
		template: `<div data-testid="dropdown"><button v-for="o in options" :key="o.label" :data-testid="'opt-' + o.label" @click="o.onClick()">{{ o.label }}</button></div>`,
	},
	FormControl: {
		props: ['modelValue'],
		template: `<input data-testid="search" :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" />`,
	},
	LoadingIndicator: { template: `<span data-testid="spinner" />` },
	Switch: {
		props: ['modelValue'],
		template: `<button data-testid="switch" @click="$emit('update:modelValue', !modelValue)"><slot name="label" /></button>`,
	},
}))

vi.mock('frappe-ui/list', () => ({
	List: { template: `<div data-testid="list" v-bind="$attrs"><slot /></div>` },
	ListHeader: { template: `<div data-testid="header"><slot /></div>` },
	ListHeaderCell: {
		template: `<div data-testid="header-cell"><slot /></div>`,
	},
	// The controlled sort cell: the table owns the rules, the cell draws the
	// state it is given and reports clicks back.
	ListHeaderCellSort: {
		props: ['direction'],
		emits: ['click'],
		template: `<button data-testid="sort-header" :data-direction="direction" @click="$emit('click', $event)"><slot /></button>`,
	},
	ListRows: {
		props: ['items', 'rowKey'],
		template: `<div><template v-for="item in items" :key="item.name"><slot :item="item" /></template></div>`,
	},
	ListRow: {
		props: ['onClick'],
		template: `<div data-testid="row" @click="onClick?.($event)"><slot /></div>`,
	},
	ListCell: { template: `<div data-testid="cell"><slot /></div>` },
}))

vi.mock('@/components/Layouts/settings/desktop/SettingsLayout.vue', () => ({
	default: {
		props: ['title', 'description', 'showBack'],
		template: `<div><div data-testid="title">{{ title }}</div><slot name="header-actions" /><slot name="header-bottom" /><slot /></div>`,
	},
}))

vi.mock('@/components/Layouts/EmptyStateLayout.vue', () => ({
	default: {
		props: ['name', 'title', 'description', 'icon'],
		template: `<div data-testid="empty" :data-title="title">{{ description }}</div>`,
	},
}))

const translate = (text: string) => text

vi.stubGlobal('__', translate)

// frappe patches String.prototype.format, which is what `__('{0}').format(x)`
// relies on at every call site.
;(String.prototype as any).format ??= function (...args: string[]) {
	return args.reduce((out, arg, i) => out.replace(`{${i}}`, arg), String(this))
}

import SettingsList from '@/components/Layouts/settings/desktop/SettingsList.vue'

const toggled: any[] = []

const columns: SettingsListColumn[] = [
	{
		key: 'account',
		label: 'Account',
		type: 'stacked',
		primary: (row) => row.account_name,
		secondary: (row) => row.account_id,
		avatar: (row) => ({ image: row.image, label: row.account_name }),
	},
	{
		key: 'amount',
		label: 'Amount',
		type: 'text',
		value: (row) => row.amount,
	},
	{
		key: 'status',
		label: 'Status',
		type: 'badge',
		badges: (row) => [{ label: row.status, theme: 'green' }],
	},
	{
		key: 'enabled',
		label: 'Enabled',
		type: 'switch',
		checked: (row) => Boolean(row.enabled),
		ariaLabel: (row) => `Enable ${row.account_name}`,
		onChange: (row, value) => toggled.push([row.name, value]),
	},
	{
		key: 'actions',
		type: 'actions',
		options: (row) => [
			{ label: 'Delete', onClick: () => toggled.push(row.name) },
		],
	},
]

const ROW = {
	name: 'zoom-1',
	account_name: 'Marketing',
	account_id: 'acc-9',
	image: '/m.png',
	amount: '$ 40',
	status: 'Paid',
	enabled: 1,
}

const build = (props: Record<string, any> = {}) =>
	mount(SettingsList, {
		props: { title: 'Zoom', columns, rows: [ROW], ...props },
		global: { mocks: { __: translate } },
	})

// One sortable column beside a plain one, over rows handed in scrambled, so
// a sort is visible wherever it happens.
const sortableColumns: SettingsListColumn[] = [
	{
		key: 'account',
		label: 'Account',
		type: 'stacked',
		primary: (row) => row.account_name,
		sortValue: (row) => row.account_name,
	},
	{
		key: 'plain',
		label: 'Plain',
		type: 'text',
		value: (row) => row.plain,
	},
]

const scrambledRows: SettingsListRow[] = [
	{ name: 'row-2', account_name: 'Zulu', plain: 'same' },
	{ name: 'row-1', account_name: 'alpha', plain: 'same' },
	{ name: 'row-3', account_name: 'Mango', plain: 'same' },
]

const buildSortable = (props: Record<string, any> = {}) =>
	mount(SettingsList, {
		props: {
			title: 'Zoom',
			columns: sortableColumns,
			rows: scrambledRows,
			...props,
		},
		global: { mocks: { __: translate } },
	})

const accountOrder = (wrapper: any): string[] =>
	wrapper
		.findAll('[data-testid="row"]')
		.map((row: any) => row.find('[data-testid="cell"]').text())
		.map((text: string) => text.trim())

describe('SettingsList', () => {
	it('opens the row on click', async () => {
		const wrapper = build()

		await wrapper.get('[data-testid="row"]').trigger('click')

		expect(wrapper.emitted('rowClick')).toHaveLength(1)
		expect(wrapper.emitted('rowClick')?.[0]).toEqual([ROW])
	})

	it('does not open the row from the switch or the menu', async () => {
		const wrapper = build()

		await wrapper.get('[data-testid="switch"]').trigger('click')
		await wrapper.get('[data-testid="opt-Delete"]').trigger('click')

		expect(wrapper.emitted('rowClick')).toBeUndefined()
		expect(toggled.at(-1)).toBe('zoom-1')
	})

	it('writes a switch through its column', async () => {
		const wrapper = build()

		await wrapper.get('[data-testid="switch"]').trigger('click')

		expect(toggled).toContainEqual(['zoom-1', false])
	})

	it('spins only while the first page is still coming', () => {
		expect(
			build({ rows: [], loading: true })
				.find('[data-testid="spinner"]')
				.exists(),
		).toBe(true)
		// A reload behind loaded rows keeps the rows on screen rather than
		// replacing the whole list with a spinner.
		expect(
			build({ loading: true }).find('[data-testid="spinner"]').exists(),
		).toBe(false)
	})

	it('tells an empty list from a search that matched nothing', () => {
		const empty = build({ rows: [], emptyName: 'Coupons' })
		expect(empty.get('[data-testid="empty"]').text()).toContain(
			'Add one to get started',
		)

		const noMatch = build({ rows: [], emptyName: 'Coupons', search: 'zzz' })
		expect(noMatch.get('[data-testid="empty"]').text()).toContain('zzz')
	})

	it('gives a column without sortValue no sort control', () => {
		const wrapper = build()

		expect(wrapper.findAll('[data-testid="sort-header"]')).toHaveLength(0)
		expect(wrapper.findAll('[data-testid="header-cell"]')).toHaveLength(5)
	})

	it('sorts the loaded rows when a sortable header is clicked', async () => {
		const wrapper = buildSortable()

		await wrapper.get('[data-testid="sort-header"]').trigger('click')

		expect(accountOrder(wrapper)).toEqual(['alpha', 'Mango', 'Zulu'])
		expect(
			wrapper.get('[data-testid="sort-header"]').attributes('data-direction'),
		).toBe('asc')
	})

	it('flips the sort on a second click', async () => {
		const wrapper = buildSortable()

		await wrapper.get('[data-testid="sort-header"]').trigger('click')
		await wrapper.get('[data-testid="sort-header"]').trigger('click')

		expect(accountOrder(wrapper)).toEqual(['Zulu', 'Mango', 'alpha'])
		expect(
			wrapper.get('[data-testid="sort-header"]').attributes('data-direction'),
		).toBe('desc')
	})

	it('sends a sort to the list resource and back to the first page', async () => {
		const update = vi.fn()
		const reload = vi.fn()
		const wrapper = buildSortable({ listResource: { update, reload } })

		await wrapper.get('[data-testid="sort-header"]').trigger('click')

		expect(update).toHaveBeenCalledWith({ orderBy: 'account asc', start: 0 })
		// update first, reload after: the order the request goes out in.
		expect(update.mock.invocationCallOrder[0]).toBeLessThan(
			reload.mock.invocationCallOrder[0],
		)
		// The server is paged and owns the order, so the loaded rows are
		// left exactly as they arrived.
		expect(accountOrder(wrapper)).toEqual(['Zulu', 'alpha', 'Mango'])
	})

	describe('emptyContent', () => {
		const EmptyContent = markRaw({
			emits: ['pick'],
			template: `<button data-testid="empty-content" @click="$emit('pick', 'GMail')" />`,
		})

		it('still shows the generic "no results" state for a search or filter', () => {
			const searched = build({
				rows: [],
				emptyName: 'Coupons',
				search: 'zzz',
				emptyContent: { component: EmptyContent },
			})
			expect(searched.find('[data-testid="empty-content"]').exists()).toBe(
				false,
			)
			expect(searched.get('[data-testid="empty"]').text()).toContain('zzz')

			const filtered = build({
				rows: [],
				emptyName: 'Coupons',
				filtered: true,
				emptyContent: { component: EmptyContent },
			})
			expect(filtered.find('[data-testid="empty-content"]').exists()).toBe(
				false,
			)
		})
	})
})
