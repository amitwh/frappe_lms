/**
 * The badge cell of the settings table.
 *
 * A badge column takes whatever list the row gives it, a Raven workspace
 * member is in as many channels as a rule put them in, and the badges are flex
 * items whose automatic minimum size is their own label, so they never shrink.
 * Unbounded, they painted straight out of the cell and gave the settings dialog
 * a horizontal scrollbar.
 *
 * What is pinned here: that the cell draws a bounded number of badges, that the
 * rest are counted rather than dropped, and that a screen reader can find out
 * what the count stands for.
 */
import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import type { BadgeColumn, SettingsListRow, StackedColumn } from '@/types'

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
		template: `<div data-testid="dropdown" />`,
	},
	Switch: {
		props: ['modelValue', 'ariaLabel'],
		template: `<button data-testid="switch" :aria-label="ariaLabel" />`,
	},
}))

vi.mock('frappe-ui/list', () => ({
	List: { template: `<div data-testid="list" v-bind="$attrs"><slot /></div>` },
	ListHeader: { template: `<div data-testid="header"><slot /></div>` },
	ListHeaderCell: { template: `<div data-testid="header-cell"><slot /></div>` },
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

const translate = (text: string) => text

vi.stubGlobal('__', translate)

// frappe patches String.prototype.format, which `__('{0}').format(x)` relies on.
;(String.prototype as any).format ??= function (...args: string[]) {
	return args.reduce((out, arg, i) => out.replace(`{${i}}`, arg), String(this))
}

import SettingsTable from '@/components/Layouts/settings/desktop/SettingsTable.vue'

const channelsColumn = (over: Partial<BadgeColumn> = {}): BadgeColumn => ({
	key: 'channels',
	label: 'Channels',
	type: 'badge',
	badges: (row: SettingsListRow) =>
		(row.channels as string[]).map((channel) => ({
			label: `#${channel}`,
			theme: 'blue' as const,
		})),
	...over,
})

const rowIn = (count: number): SettingsListRow => ({
	name: 'ada@example.com',
	channels: Array.from({ length: count }, (_, i) => `channel-${i + 1}`),
})

const build = (count: number, over: Partial<BadgeColumn> = {}) =>
	mount(SettingsTable, {
		props: { columns: [channelsColumn(over)], rows: [rowIn(count)] },
		global: { mocks: { __: translate } },
	})

const labels = (wrapper: ReturnType<typeof build>) =>
	wrapper.findAll('[data-testid="badge"]').map((badge) => badge.text())

describe('SettingsTable: badge cell', () => {
	it('draws three badges and counts the rest', () => {
		const wrapper = build(10)

		expect(labels(wrapper)).toEqual(['#channel-1', '#channel-2', '#channel-3'])
		expect(wrapper.get('[data-testid="cell"]').text()).toContain('+7')
	})

	it('lets a wide column ask for more of them', () => {
		const wrapper = build(10, { maxBadges: 6 })

		expect(labels(wrapper)).toHaveLength(6)
		expect(wrapper.get('[data-testid="cell"]').text()).toContain('+4')
	})

	it('adds no indicator when every badge is drawn', () => {
		const wrapper = build(3)

		expect(labels(wrapper)).toHaveLength(3)
		expect(wrapper.get('[data-testid="cell"]').text()).not.toContain('+')
	})

	it('says what the count stands for, for a screen reader', () => {
		// `+7` names nothing on its own, and a title is not reachable from the
		// keyboard, the row is already a button, so a tooltip trigger inside it
		// would nest one control in another. The names are text instead.
		const wrapper = build(5)
		const cell = wrapper.get('[data-testid="cell"]').element
		const indicator = cell.children[1] as HTMLElement
		const summary = cell.children[2] as HTMLElement

		expect(indicator.getAttribute('aria-hidden')).toBe('true')
		expect(summary.className.split(' ')).toContain('sr-only')
		expect(summary.textContent).toContain('#channel-4')
		expect(summary.textContent).toContain('#channel-5')
		expect(summary.textContent).not.toContain('#channel-3')
	})
})

/**
 * The sortable header. The rows a settings list holds are one page of a
 * paged server query as often as not, so the same click has to do two
 * different things: reorder what was loaded, or hand the sort to whoever
 * pages — and never both.
 */
describe('SettingsTable: sorting', () => {
	const sortableColumn = (over: Partial<StackedColumn> = {}): StackedColumn => ({
		key: 'account',
		label: 'Account',
		type: 'stacked',
		primary: (row: SettingsListRow) => row.account,
		sortValue: (row: SettingsListRow) => row.account,
		...over,
	})

	const build = (columns: StackedColumn[], props: Record<string, any> = {}) =>
		mount(SettingsTable, {
			props: {
				columns,
				rows: [
					{ name: 'row-2', account: 'Zulu' },
					{ name: 'row-1', account: 'alpha' },
					{ name: 'row-3', account: 'Mango' },
				],
				...props,
			},
			global: { mocks: { __: translate } },
		})

	const accountOrder = (wrapper: any): string[] =>
		wrapper
			.findAll('[data-testid="row"]')
			.map((row: any) => row.find('[data-testid="cell"]').text())
			.map((text: string) => text.trim())

	it('sorts the rows in the browser and flips on the second click', async () => {
		const wrapper = build([sortableColumn()])

		await wrapper.get('[data-testid="sort-header"]').trigger('click')
		expect(accountOrder(wrapper)).toEqual(['alpha', 'Mango', 'Zulu'])
		expect(
			wrapper.get('[data-testid="sort-header"]').attributes('data-direction')
		).toBe('asc')

		await wrapper.get('[data-testid="sort-header"]').trigger('click')
		expect(accountOrder(wrapper)).toEqual(['Zulu', 'Mango', 'alpha'])
		expect(
			wrapper.get('[data-testid="sort-header"]').attributes('data-direction')
		).toBe('desc')
	})

	it('keeps the rows as they came when the server sorts, and reports the sort', async () => {
		const wrapper = build([sortableColumn()], { serverSort: true })

		await wrapper.get('[data-testid="sort-header"]').trigger('click')

		expect(accountOrder(wrapper)).toEqual(['Zulu', 'alpha', 'Mango'])
		expect(wrapper.emitted('update:sort')).toEqual([
			[{ key: 'account', direction: 'asc' }],
		])
	})

	it('gives a column without sortValue no sort control', () => {
		const plainColumn = (over: Partial<StackedColumn> = {}): StackedColumn => ({
			key: 'plain',
			label: 'Plain',
			type: 'stacked',
			primary: (row: SettingsListRow) => row.account,
			...over,
		})
		const wrapper = build([plainColumn()])

		expect(wrapper.findAll('[data-testid="sort-header"]')).toHaveLength(0)
		expect(wrapper.findAll('[data-testid="header-cell"]')).toHaveLength(1)
	})
})
