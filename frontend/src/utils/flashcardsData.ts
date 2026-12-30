export interface Flashcard {
	front: string
	back: string
}

/** The cards a learner can be shown: both faces written. */
export const usableCards = (cards: unknown): Flashcard[] =>
	(Array.isArray(cards) ? cards : [])
		.filter(
			(card): card is Flashcard =>
				typeof card?.front === 'string' &&
				typeof card?.back === 'string' &&
				Boolean(card.front.trim()) &&
				Boolean(card.back.trim()),
		)
		.map(({ front, back }) => ({ front, back }))
