export type SurveyKind = 'Rating' | 'Yes or No' | 'Text'

export interface SurveyQuestion {
	name?: string
	question: string
	kind: SurveyKind
}

export interface Survey {
	questions: (SurveyQuestion & { name: string })[]
	can_answer: boolean
	answered: boolean
	is_staff: boolean
}

export interface SurveyResult {
	question: string
	kind: SurveyKind
	answers: number
	average?: number | null
	yes?: number
	comments?: string[]
}

/** One line saying how a question was answered. */
export function resultSummary(row: SurveyResult): string {
	if (!row.answers) return __('No answers yet')
	if (row.kind === 'Rating')
		return __('{0} out of 5, from {1}').format(row.average, row.answers)
	if (row.kind === 'Yes or No')
		return __('{0} of {1} said yes').format(row.yes, row.answers)
	return __('{0} comments').format(row.answers)
}
