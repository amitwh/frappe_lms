<template>
	<ul
		v-if="visibleItems.length"
		class="checklist-block not-prose my-5 flex list-none flex-col gap-1.5 p-0"
	>
		<li
			v-for="(item, index) in visibleItems"
			:key="index"
			class="flex items-start gap-2 text-p-base"
		>
			<Checkbox
				:model-value="item.checked"
				disabled
				size="md"
				class="mt-0.5 shrink-0"
				:aria-label="item.checked ? __('Completed') : __('Not completed')"
			/>
			<span
				class="min-w-0 flex-1"
				:class="
					item.checked ? 'text-ink-gray-6 line-through' : 'text-ink-gray-8'
				"
				v-safe-html:rich="renderItem(item.text)"
			/>
		</li>
	</ul>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Checkbox } from 'frappe-ui'
// @ts-expect-error markdown-it ships no type declarations
import MarkdownIt from 'markdown-it'

type ChecklistItemProp = {
	text?: string
	checked?: boolean
}

const props = defineProps<{
	items?: ChecklistItemProp[]
}>()

const markdown = new MarkdownIt({
	html: true,
	linkify: true,
})

const visibleItems = computed(() =>
	(Array.isArray(props.items) ? props.items : [])
		.filter(
			(item): item is ChecklistItemProp =>
				Boolean(item) &&
				typeof item === 'object' &&
				typeof item.text === 'string' &&
				item.text.trim().length > 0
		)
		.map((item) => ({
			text: item.text ?? '',
			checked: Boolean(item.checked),
		}))
)

const renderItem = (text: string): string => markdown.renderInline(text)
</script>
