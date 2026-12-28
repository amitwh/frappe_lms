<template>
	<details
		v-if="summary"
		class="lms-toggle not-prose my-5 rounded-6 border border-outline-gray-2 bg-surface-base"
	>
		<summary
			class="flex cursor-pointer items-center gap-2 px-3 py-2.5 text-p-base font-medium text-ink-gray-8"
		>
			<span
				class="lucide-chevron-down lms-toggle-chevron size-4 shrink-0 motion-safe:transition-transform"
				aria-hidden="true"
			/>
			<span class="min-w-0 flex-1" v-safe-html:rich="renderedSummary" />
		</summary>
		<div
			v-if="content"
			class="lms-toggle-body prose prose-base max-w-none border-t border-outline-gray-2 px-3 py-3 text-p-base text-ink-gray-8"
			v-safe-html:rich="renderedContent"
		/>
	</details>
</template>

<script setup lang="ts">
import { computed } from 'vue'
// @ts-expect-error markdown-it ships no type declarations
import MarkdownIt from 'markdown-it'

const props = defineProps<{
	summary?: string
	content?: string
}>()

const markdown = new MarkdownIt({
	html: true,
	linkify: true,
})

const renderedSummary = computed(() =>
	markdown.renderInline(props.summary ?? '')
)

const renderedContent = computed(() => markdown.render(props.content ?? ''))
</script>
