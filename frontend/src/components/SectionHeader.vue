<template>
	<div class="flex items-center justify-between gap-3 mb-3">
		<h2 class="text-lg-semibold text-ink-gray-9">{{ title }}</h2>
		<router-link
			v-if="to"
			:to="to"
			class="inline-flex shrink-0 items-center gap-1 rounded-4 px-1 py-0.5 -me-1 text-p-sm-medium text-ink-gray-7 transition-colors hover:text-ink-gray-9 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-5"
		>
			<span>{{ linkLabel ? __(linkLabel) : __('See all') }}</span>
			<span
				class="lucide-move-right size-3.5 rtl:rotate-180"
				aria-hidden="true"
			/>
		</router-link>
	</div>
</template>
<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router'

defineProps<{
	title: string
	to?: RouteLocationRaw
	linkLabel?: string
}>()
</script>
