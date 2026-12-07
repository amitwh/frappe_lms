/**
 * The sort primitives behind the settings grids.
 *
 * What has to hold: a click always leaves a definite order (there is no
 * unsorted state to fall back to), nulls stay last whichever way the column
 * is flipped, ties keep the server's order, and the orderBy sent to the
 * server names the field the row is really stored under.
 */
import { describe, expect, it } from 'vitest'
import {
	compareValues,
	firstDirectionOf,
	isSortable,
	nextSort,
	orderKeyOf,
	orderByFor,
	sortRows,
	type ListColumn,
	type SortableColumn,
} from '@/utils/sort'

describe('nextSort', () => {
	it('sorts a column that is not sorted yet at its first direction', () => {
		expect(nextSort(null, 'amount')).toEqual({ key: 'amount', direction: 'asc' })
	})

	it('flips the sorted column', () => {
		expect(nextSort({ key: 'amount', direction: 'asc' }, 'amount')).toEqual({
			key: 'amount',
			direction: 'desc',
		})
		expect(nextSort({ key: 'amount', direction: 'desc' }, 'amount')).toEqual({
			key: 'amount',
			direction: 'asc',
		})
	})

	it('starts another column at its own first direction, not the flip', () => {
		expect(nextSort({ key: 'amount', direction: 'asc' }, 'billing_name')).toEqual(
			{ key: 'billing_name', direction: 'asc' }
		)
	})

	it('honours the column asking to open descending', () => {
		expect(nextSort(null, 'created', 'desc')).toEqual({
			key: 'created',
			direction: 'desc',
		})
		// A first direction of desc still flips, through asc.
		expect(
			nextSort({ key: 'created', direction: 'desc' }, 'created', 'desc')
		).toEqual({ key: 'created', direction: 'asc' })
	})
})

describe('compareValues', () => {
	it('orders numbers numerically, not lexically', () => {
		expect(compareValues(2, 10)).toBeLessThan(0)
		expect(compareValues(10, 2)).toBeGreaterThan(0)
	})

	it('orders text with numbers inside numerically', () => {
		expect(compareValues('Lesson 2', 'Lesson 10')).toBeLessThan(0)
		expect(compareValues('item 10', 'item 9b')).toBeGreaterThan(0)
	})

	it('compares booleans by their words, case-blind', () => {
		expect(compareValues(true, false)).toBeGreaterThan(0)
		expect(compareValues('Paid', 'paid')).toBe(0)
	})

	it('puts null and undefined after everything', () => {
		expect(compareValues(null, 'anything')).toBeGreaterThan(0)
		expect(compareValues('anything', undefined)).toBeLessThan(0)
		expect(compareValues(null, undefined)).toBe(0)
		expect(compareValues(null, null)).toBe(0)
	})
})

describe('sortRows', () => {
	const columns: SortableColumn[] = [
		{
			key: 'name',
			sortValue: (row: any) => row.name,
		},
		{
			key: 'plain',
			// No sortValue: the column orders nothing.
		},
	]

	const rows = [
		{ name: 'lesson 10' },
		{ name: 'Lesson 2' },
		{ name: 'lesson 1' },
	]

	it('sorts text with numbers inside numerically, case-blind', () => {
		const sorted = sortRows(rows, columns, { key: 'name', direction: 'asc' })

		expect(sorted.map((row) => row.name)).toEqual([
			'lesson 1',
			'Lesson 2',
			'lesson 10',
		])
	})

	it('reverses the order on desc', () => {
		const sorted = sortRows(rows, columns, { key: 'name', direction: 'desc' })

		expect(sorted.map((row) => row.name)).toEqual([
			'lesson 10',
			'Lesson 2',
			'lesson 1',
		])
	})

	it('keeps nulls last in both directions', () => {
		const withNulls = [{ name: 'zeta' }, { name: null }, { name: 'alpha' }]

		expect(
			sortRows(withNulls, columns, { key: 'name', direction: 'asc' }).map(
				(row) => row.name
			)
		).toEqual(['alpha', 'zeta', null])
		expect(
			sortRows(withNulls, columns, { key: 'name', direction: 'desc' }).map(
				(row) => row.name
			)
		).toEqual(['zeta', 'alpha', null])
	})

	it('keeps ties in the order the input had them', () => {
		const tied = [
			{ name: 'same', order: 'first' },
			{ name: 'same', order: 'second' },
		]

		const sorted = sortRows(tied, columns, { key: 'name', direction: 'desc' })

		expect(sorted).toEqual(tied)
		expect(sorted[0]).toBe(tied[0])
	})

	it('returns the input array itself when there is nothing to sort by', () => {
		expect(sortRows(rows, columns, null)).toBe(rows)
		expect(sortRows(rows, columns, { key: 'plain', direction: 'asc' })).toBe(rows)
		expect(sortRows(rows, columns, { key: 'absent', direction: 'asc' })).toBe(rows)
	})

	it('sorts into a new array and leaves the input where it was', () => {
		const input = [{ name: 'b' }, { name: 'a' }]

		const sorted = sortRows(input, columns, { key: 'name', direction: 'asc' })

		expect(sorted).not.toBe(input)
		expect(input.map((row) => row.name)).toEqual(['b', 'a'])
	})
})

describe('orderByFor', () => {
	const columns: SortableColumn[] = [
		{ key: 'gateway', sortValue: () => '', sortKey: 'name' },
		{ key: 'amount', sortValue: () => 0 },
	]

	it('names the sortKey when the column declares one', () => {
		expect(orderByFor(columns, { key: 'gateway', direction: 'asc' }, '')).toBe(
			'name asc'
		)
	})

	it('falls back to the column key when there is no sortKey', () => {
		expect(
			orderByFor(columns, { key: 'amount', direction: 'desc' }, 'modified desc')
		).toBe('amount desc')
	})

	it('passes the fallback through when nothing is sorted', () => {
		expect(orderByFor(columns, null, 'modified desc')).toBe('modified desc')
	})

	it('passes the fallback through when the sorted column is unknown', () => {
		expect(
			orderByFor(columns, { key: 'absent', direction: 'asc' }, 'modified desc')
		).toBe('modified desc')
	})
})

/**
 * The list-column declarations behind the main list pages: a column names the
 * server field it orders by (its `orderKey`, else its key) and the direction
 * its first click opens with.
 */
describe('ListColumn sort declarations', () => {
	const columns: { key: string; sortable?: ListColumn['sortable'] }[] = [
		{ key: 'title' },
		{ key: 'title', sortable: true },
		{ key: 'title', sortable: false },
		{ key: 'full_name', sortable: { orderKey: 'member' } },
		{ key: 'modified', sortable: { defaultDirection: 'desc' } },
		{
			key: 'applied_on',
			sortable: { orderKey: 'creation', defaultDirection: 'desc' },
		},
	]
	const [plain, on, off, keyed, desc, both] = columns

	it('orderKeyOf names the declared field, else the column key', () => {
		expect(orderKeyOf(plain)).toBe('title')
		expect(orderKeyOf(on)).toBe('title')
		expect(orderKeyOf(keyed)).toBe('member')
		expect(orderKeyOf(both)).toBe('creation')
	})

	it('firstDirectionOf opens descending only where the column asks', () => {
		expect(firstDirectionOf(plain)).toBe('asc')
		expect(firstDirectionOf(on)).toBe('asc')
		expect(firstDirectionOf(desc)).toBe('desc')
		expect(firstDirectionOf(both)).toBe('desc')
	})

	it('isSortable reads either declaration shape, and never a false one', () => {
		expect(isSortable(plain)).toBe(false)
		expect(isSortable(off)).toBe(false)
		expect(isSortable(on)).toBe(true)
		expect(isSortable(keyed)).toBe(true)
	})
})
