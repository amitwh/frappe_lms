<template>
	<figure v-if="fileUrl" class="hotspots-block not-prose my-5">
		<div class="relative inline-block max-w-full">
			<img
				:src="safeUrl(fileUrl)"
				:alt="alt || __('Diagram with points to explore')"
				class="block max-w-full rounded-6"
			/>
			<button
				v-for="(spot, index) in markers"
				:key="index"
				type="button"
				class="absolute grid size-8 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full border-2 border-outline-gray-1 text-p-sm font-semibold text-ink-base shadow-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-4"
				:class="
					open === index
						? 'bg-surface-gray-9'
						: seen.has(index)
						? 'bg-surface-green-7'
						: 'bg-surface-blue-7'
				"
				:style="{ left: `${spot.x}%`, top: `${spot.y}%` }"
				:aria-label="__('Point {0}: {1}').format(index + 1, spot.label)"
				:aria-expanded="open === index"
				@click="show(index)"
			>
				{{ index + 1 }}
			</button>
		</div>
		<div
			v-if="markers.length"
			class="mt-2 rounded-6 bg-surface-gray-2 px-3 py-2.5"
			aria-live="polite"
		>
			<template v-if="current">
				<p class="text-p-base font-semibold text-ink-gray-9">
					{{ (open ?? 0) + 1 }}. {{ current.label }}
				</p>
				<div
					v-if="current.text"
					class="mt-1 text-p-base text-ink-gray-8"
					v-safe-html:rich="markdown.renderInline(current.text)"
				/>
			</template>
			<p v-else class="text-p-sm text-ink-gray-7">
				{{ __('Select a numbered point to explore it.') }}
			</p>
			<p class="mt-1 text-p-xs tabular-nums text-ink-gray-6">
				{{ __('{0} of {1} explored').format(seen.size, markers.length) }}
			</p>
		</div>
	</figure>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
// @ts-expect-error markdown-it ships no type declarations
import MarkdownIt from 'markdown-it'
import { normalizeSpots, type Hotspot } from '@/utils/hotspotsData'
import { safeUrl } from '@/utils/safeUrl'

const props = defineProps<{
	fileUrl?: string
	alt?: string
	spots?: Hotspot[]
}>()

const markdown = new MarkdownIt({ html: true, linkify: true })

const markers = computed(() => normalizeSpots(props.spots))
const open = ref<number | null>(null)
const seen = ref(new Set<number>())

const current = computed(() =>
	open.value === null ? null : markers.value[open.value] ?? null
)

const show = (index: number) => {
	open.value = index
	seen.value = new Set(seen.value).add(index)
}
</script>
