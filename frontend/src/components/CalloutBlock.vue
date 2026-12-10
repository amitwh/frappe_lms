<template>
	<div
		v-if="text"
		class="callout-block not-prose my-5 flex w-full items-start gap-2 rounded-6 border p-3 text-p-base text-ink-gray-8"
		:class="styling.surface"
	>
		<!-- One component for both the instructor's live preview and the
		     learner's read-only render; the plugin mounts it either way
		     (utils/calloutBlock). -->
		<span
			:class="styling.icon"
			class="mt-0.5 size-4 shrink-0"
			aria-hidden="true"
		/>
		<!-- The same markdown-inline path lesson content renders its prose with
		     (LessonContent's MarkdownIt + v-safe-html:rich): inline markdown is
		     honored and pasted HTML arrives inert. -->
		<div class="min-w-0 flex-1" v-safe-html:rich="rendered" />
	</div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
// @ts-expect-error markdown-it ships no type declarations
import MarkdownIt from 'markdown-it'

const props = defineProps<{
	variant?: string
	text?: string
}>()

// One accent per variant, from the surface/ink/outline tokens the repo's
// banners already use (Assessment/FeedbackBanner.vue, LockedLessonNotice.vue):
// a tinted surface and outline carry the tone, the icon carries it further,
// and the body text stays on neutral ink so it reads as prose. The icons are
// the lucide classes frappe-ui's icon plugin generates for the whole set.
const VARIANTS = {
	info: {
		surface: 'border-outline-blue-3 bg-surface-blue-2',
		icon: 'lucide-info text-ink-blue-7',
	},
	tip: {
		surface: 'border-outline-green-3 bg-surface-green-2',
		icon: 'lucide-lightbulb text-ink-green-7',
	},
	warning: {
		surface: 'border-outline-amber-3 bg-surface-amber-2',
		icon: 'lucide-triangle-alert text-ink-amber-7',
	},
	danger: {
		surface: 'border-outline-red-3 bg-surface-red-2',
		icon: 'lucide-octagon-alert text-ink-red-7',
	},
} as const

// Anything unknown or missing renders as the plain info callout — the same
// coercion save() and sanitizeEditorJs apply, kept here too because block
// data is JSON that can arrive from anywhere.
const styling = computed(() => {
	const variant =
		props.variant && props.variant in VARIANTS
			? (props.variant as keyof typeof VARIANTS)
			: 'info'
	return VARIANTS[variant]
})

const markdown = new MarkdownIt({
	html: true,
	linkify: true,
})

// Inline content only: renderInline keeps the callout's single sentence
// inline (no <p> wrapper) while honoring the same inline markdown the lesson
// body does. The directive sanitizes at the rich level, which is where the
// anchor-target hook and the form-tag blocklist live.
const rendered = computed(() => markdown.renderInline(props.text ?? ''))
</script>
