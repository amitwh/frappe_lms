import type { ListColumn } from '@/types'

export type SortDirection = 'asc' | 'desc'

export interface SortState {
	key: string
	direction: SortDirection
}

/** What a column can order its rows by; null sorts after everything. */
export type SortValue = string | number | boolean | null | undefined

/**
 * The least a column must declare for the sort helpers to reason about it.
 * `SettingsListColumn` satisfies it structurally; declaring it apart keeps
 * these helpers usable by a table that draws other column shapes too.
 */
export interface SortableColumn {
	key: string
	sortValue?: (row: any) => SortValue
	/** The server field `orderByFor` names; defaults to `key`. */
	sortKey?: string
}

/**
 * Sorting is a cycle over one column, never a tri-state: after the first
 * click there is no "back to the server's order" to return to, so a click on
 * the sorted column flips it and a click on another one starts that column at
 * its own first direction.
 */
export const nextSort = (
	current: SortState | null,
	key: string,
	first: SortDirection = 'asc'
): SortState => {
	if (current?.key === key)
		return { key, direction: current.direction === 'asc' ? 'desc' : 'asc' }
	return { key, direction: first }
}

// numeric: true is what keeps "10" after "9" inside text, the way a user
// reading the column expects it; sensitivity: 'base' so case does not split
// equal rows apart. One shared instance, since constructing it is not cheap.
const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' })

/**
 * Ascending order over two values, nulls and undefined last. Booleans compare
 * as their words, everything else through the collator so numbers inside text
 * stay numeric.
 */
export const compareValues = (a: SortValue, b: SortValue): number => {
	if (a == null || b == null) {
		if (a == null && b == null) return 0
		return a == null ? 1 : -1
	}
	if (typeof a === 'number' && typeof b === 'number') return a - b
	return collator.compare(String(a), String(b))
}

/**
 * The rows ordered by the sorted column, or the input unchanged when nothing
 * is sorted or that column cannot order rows. A copy: the caller's array is
 * the resource's own, and rewriting it in place would fight the next reload.
 * Ties keep their input order — Array.prototype.sort is stable.
 */
export const sortRows = <T>(
	rows: T[],
	columns: readonly SortableColumn[],
	sort: SortState | null
): T[] => {
	if (!sort) return rows
	const column = columns.find((option) => option.key === sort.key)
	if (!column?.sortValue) return rows
	const { sortValue } = column
	const { direction } = sort

	// Nulls stay last in both directions: the flip reverses only the
	// in-data comparison, never the placement a null was given.
	return [...rows].sort((rowA, rowB) => {
		const valueA = sortValue(rowA)
		const valueB = sortValue(rowB)
		const byValue = compareValues(valueA, valueB)
		const isNullOrder = valueA == null || valueB == null
		if (isNullOrder || byValue === 0) return byValue
		return direction === 'desc' ? -byValue : byValue
	})
}

/**
 * The `orderBy` string naming the sorted column's server field, or the
 * caller's fallback when nothing is sorted (or the sorted column has no
 * known column at all). Server sorts a paged list, so there is no ordering
 * of rows to reuse — the fallback carries whatever the list last asked for.
 */
export const orderByFor = (
	columns: readonly SortableColumn[],
	sort: SortState | null,
	fallback: string
): string => {
	if (!sort) return fallback
	const column = columns.find((option) => option.key === sort.key)
	if (!column) return fallback
	return `${column.sortKey ?? column.key} ${sort.direction}`
}

/** The server field a list column orders by: its `orderKey`, else its key. */
export const orderKeyOf = (column: {
	key: string
	sortable?: ListColumn['sortable']
}): string =>
	typeof column.sortable === 'object' && column.sortable.orderKey
		? column.sortable.orderKey
		: column.key

/** The direction a column's first click opens with, 'asc' unless it asks otherwise. */
export const firstDirectionOf = (column: {
	sortable?: ListColumn['sortable']
}): SortDirection =>
	(typeof column.sortable === 'object' &&
		column.sortable.defaultDirection) ||
	'asc'

/** Whether the column declares itself orderable at all. */
export const isSortable = (column: {
	sortable?: ListColumn['sortable']
}): boolean => Boolean(column.sortable)
