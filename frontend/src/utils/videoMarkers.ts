export interface Chapter {
	/** Seconds from the start of the video. */
	time: number
	title: string
}

export interface TimedQuiz {
	time: number
	quiz: string
}

/** "90", "1:30" or "1:02:03" as seconds; null for anything else. */
export function parseTime(value: unknown): number | null {
	if (typeof value === 'number')
		return Number.isFinite(value) && value >= 0 ? value : null
	const text = String(value ?? '').trim()
	if (!/^\d+(:[0-5]?\d){0,2}$/.test(text)) return null
	return text.split(':').reduce((total, part) => total * 60 + Number(part), 0)
}

export function clock(seconds: number): string {
	const whole = Math.floor(seconds)
	const tail = String(whole % 60).padStart(2, '0')
	const minutes = Math.floor(whole / 60)
	if (minutes < 60) return `${minutes}:${tail}`
	const middle = String(minutes % 60).padStart(2, '0')
	return `${Math.floor(minutes / 60)}:${middle}:${tail}`
}

const timed = <T extends { time: number }>(
	rows: unknown,
	key: keyof T & string,
): T[] =>
	(Array.isArray(rows) ? rows : [])
		.map((row) => ({ ...row, time: parseTime(row?.time) }))
		.filter(
			(row) => row.time !== null && typeof row[key] === 'string' && row[key],
		)
		.sort((a, b) => a.time! - b.time!) as unknown as T[]

/** Rows complete enough to use, in playing order. */
export const usableChapters = (rows: unknown): Chapter[] =>
	timed<Chapter>(rows, 'title')

export const usableQuizzes = (rows: unknown): TimedQuiz[] =>
	timed<TimedQuiz>(rows, 'quiz')
