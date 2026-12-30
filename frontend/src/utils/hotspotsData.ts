export interface Hotspot {
	/** Position on the image, in percent from its left and top edges. */
	x: number
	y: number
	label: string
	text?: string
}

export const clampPercent = (value: unknown): number => {
	const number = Number(value)
	if (!Number.isFinite(number)) return 50
	return Math.round(Math.min(100, Math.max(0, number)) * 10) / 10
}

/** Stored spots are lesson JSON and can hold anything; keep the shape above. */
export const normalizeSpots = (spots: unknown): Hotspot[] =>
	(Array.isArray(spots) ? spots : [])
		.filter((spot) => spot && typeof spot === 'object')
		.map((spot) => ({
			x: clampPercent(spot.x),
			y: clampPercent(spot.y),
			label: typeof spot.label === 'string' ? spot.label : '',
			...(typeof spot.text === 'string' && spot.text
				? { text: spot.text }
				: {}),
		}))
