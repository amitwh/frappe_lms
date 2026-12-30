import type { App } from 'vue'
import type { BlockAPI } from '@editorjs/editorjs'
import { Layers } from 'lucide-vue-next'
import FlashcardsBlock from '@/components/FlashcardsBlock.vue'
import { mountBlock } from '@/utils/blockMount'
import { formBox, formButton, toolboxIcon } from '@/utils/blockForm'
import { makeRichField } from '@/utils/richField'
import { usableCards, type Flashcard } from '@/utils/flashcardsData'

type FlashcardsData = { cards?: Flashcard[] }

/** A deck of question and answer cards the learner flips through. */
export class Flashcards {
	private cards: Flashcard[]
	private readonly readOnly: boolean
	private readonly block?: BlockAPI
	private app: App | null = null

	constructor({
		data,
		readOnly,
		block,
	}: {
		data?: FlashcardsData
		readOnly: boolean
		block?: BlockAPI
	}) {
		this.cards = (Array.isArray(data?.cards) ? data.cards : []).map((card) => ({
			front: String(card?.front ?? ''),
			back: String(card?.back ?? ''),
		}))
		this.readOnly = readOnly
		this.block = block
	}

	static get toolbox() {
		return { title: __('Flashcards'), icon: toolboxIcon(Layers) }
	}

	static get isReadOnlySupported() {
		return true
	}

	render(): HTMLDivElement {
		const wrapper = document.createElement('div')
		if (this.readOnly) {
			this.app = mountBlock(wrapper, FlashcardsBlock, { cards: this.cards })
			return wrapper
		}

		if (!this.cards.length) this.cards.push({ front: '', back: '' })
		const box = formBox()
		const list = document.createElement('div')
		list.className = 'flex flex-col gap-3'
		for (const card of this.cards) list.append(this.makeCard(card))
		box.append(
			list,
			formButton(__('Add card'), () => {
				const card = { front: '', back: '' }
				this.cards.push(card)
				list.append(this.makeCard(card))
				this.block?.dispatchChange()
			}),
		)
		wrapper.append(box)
		return wrapper
	}

	private makeCard(card: Flashcard): HTMLElement {
		const row = document.createElement('div')
		row.className = 'rounded-6 border border-outline-gray-2 p-2'
		row.dataset.testid = 'flashcard-form'
		const face = (key: keyof Flashcard, label: string) =>
			makeRichField({
				label,
				value: card[key],
				onInput: (value) => {
					card[key] = value
					this.block?.dispatchChange()
				},
			})
		row.append(
			face('front', __('Question')),
			face('back', __('Answer')),
			formButton(__('Remove card'), () => {
				this.cards.splice(this.cards.indexOf(card), 1)
				row.remove()
				this.block?.dispatchChange()
			}),
		)
		return row
	}

	destroy(): void {
		this.app?.unmount()
		this.app = null
	}

	validate(saved: FlashcardsData): boolean {
		return usableCards(saved?.cards).length > 0
	}

	// Half-written cards are kept so an autosave never discards typing; the
	// learner's view shows only cards with both faces.
	save(): FlashcardsData {
		return {
			cards: this.cards
				.filter((card) => card.front.trim() || card.back.trim())
				.map((card) => ({ ...card })),
		}
	}
}
