<template>
	<hr
		class="divider-block not-prose my-5 w-full border-t-2 border-outline-gray-2"
		:class="{
			'border-dashed': normalizedStyle === 'dashed',
			'border-dotted': normalizedStyle === 'dotted',
		}"
	/>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
	style?: string
}>()

const STYLES = ['solid', 'dashed', 'dotted'] as const

const normalizedStyle = computed(() =>
	STYLES.includes(props.style as typeof STYLES[number]) ? props.style : 'solid'
)
</script>
