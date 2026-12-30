<template>
	<section
		v-if="deck.length"
		class="flashcards-block not-prose my-5 rounded-6 border border-outline-gray-2 bg-surface-base p-3"
		:aria-label="__('Flashcards')"
	>
		<div
			class="flex min-h-40 flex-col items-center justify-center gap-3 rounded-6 px-4 py-6 text-center"
			:class="flipped ? 'bg-surface-green-2' : 'bg-surface-gray-2'"
		>
			<span class="text-p-xs font-medium uppercase text-ink-gray-6">
				{{ flipped ? __('Answer') : __('Question') }}
			</span>
			<div
				class="text-lg text-ink-gray-9"
				aria-live="polite"
				data-testid="flashcard-face"
				v-safe-html:rich="face"
			/>
		</div>
		<div class="mt-3 flex flex-wrap items-center justify-between gap-2">
			<Button variant="solid" class="!h-11 sm:!h-8" @click="flipped = !flipped">
				{{ flipped ? __('Show question') : __('Show answer') }}
			</Button>
			<div class="flex items-center gap-2">
				<Button
					v-if="deck.length > 1"
					variant="ghost"
					class="!h-11 sm:!h-8"
					@click="shuffle"
				>
					{{ __('Shuffle') }}
				</Button>
				<Button
					variant="subtle"
					class="!size-11 sm:!size-8"
					:label="__('Previous card')"
					:disabled="index === 0"
					@click="go(-1)"
				>
					<template #icon>
						<span class="lucide-chevron-left size-4 rtl:rotate-180" />
					</template>
				</Button>
				<span class="text-p-sm tabular-nums text-ink-gray-6">
					{{ index + 1 }} / {{ deck.length }}
				</span>
				<Button
					variant="subtle"
					class="!size-11 sm:!size-8"
					:label="__('Next card')"
					:disabled="index === deck.length - 1"
					@click="go(1)"
				>
					<template #icon>
						<span class="lucide-chevron-right size-4 rtl:rotate-180" />
					</template>
				</Button>
			</div>
		</div>
	</section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Button } from 'frappe-ui'
// @ts-expect-error markdown-it ships no type declarations
import MarkdownIt from 'markdown-it'
import { usableCards, type Flashcard } from '@/utils/flashcardsData'

const props = defineProps<{ cards?: Flashcard[] }>()

const markdown = new MarkdownIt({ html: true, linkify: true })

const deck = ref<Flashcard[]>([])
const index = ref(0)
const flipped = ref(false)

watch(
	() => props.cards,
	(cards) => {
		deck.value = usableCards(cards)
		index.value = 0
		flipped.value = false
	},
	{ immediate: true }
)

const face = computed(() => {
	const card = deck.value[index.value]
	return card
		? markdown.renderInline(flipped.value ? card.back : card.front)
		: ''
})

const go = (step: number) => {
	index.value += step
	flipped.value = false
}

const shuffle = () => {
	const cards = [...deck.value]
	for (let i = cards.length - 1; i > 0; i--) {
		const j = Math.floor(Math.random() * (i + 1))
		;[cards[i], cards[j]] = [cards[j], cards[i]]
	}
	deck.value = cards
	index.value = 0
	flipped.value = false
}
</script>
