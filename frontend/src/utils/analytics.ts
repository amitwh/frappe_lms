// Formatting shared by the analytics views. Numbers use Indian digit grouping
// and dates read DD/MM/YYYY, per house convention.

export const formatCount = (value: unknown): string =>
	Number(value || 0).toLocaleString('en-IN')

export const formatMoney =
	(currency: string) =>
	(value: unknown): string =>
		currency
			? Number(value || 0).toLocaleString('en-IN', {
					style: 'currency',
					currency,
			  })
			: formatCount(value)

// The server sends null when there is nobody to measure.
export const formatPercent = (value: number | null): string =>
	value === null ? '—' : `${value.toLocaleString('en-IN')}%`

// Server datetimes are already in the site's time zone, so the date part is
// reordered as text: parsing it would shift it by the browser's offset.
export const formatDay = (value: string): string =>
	value.slice(0, 10).split('-').reverse().join('/')

// "2026-01" as "Jan 26".
export const formatMonth = (key: string): string => {
	const [year, month] = key.split('-').map(Number)
	return new Date(year, month - 1, 1).toLocaleDateString('en-IN', {
		month: 'short',
		year: '2-digit',
	})
}
