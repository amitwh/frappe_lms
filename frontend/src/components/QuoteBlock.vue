<template>
	<blockquote
		v-if="text"
		class="quote-block not-prose my-5 rounded-6 border-s-4 border-outline-gray-4 bg-surface-gray-2 px-4 py-3 text-p-base text-ink-gray-8"
	>
		<!-- Same inline markdown path lesson prose uses: renderInline keeps the
		     quote in one paragraph while the directive sanitizes at rich level. -->
		<div class="min-w-0" v-safe-html:rich="rendered" />
		<footer v-if="caption" class="mt-2 text-p-sm text-ink-gray-6">
			— {{ caption }}
		</footer>
	</blockquote>
</template>

<script setup lang="ts">
import { computed } from 'vue'
// @ts-expect-error markdown-it ships no type declarations
import MarkdownIt from 'markdown-it'

const props = defineProps<{
	text?: string
	caption?: string
}>()

const markdown = new MarkdownIt({
	html: true,
	linkify: true,
})

const rendered = computed(() => markdown.renderInline(props.text ?? ''))
</script>
