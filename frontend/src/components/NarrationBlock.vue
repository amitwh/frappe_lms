<template>
	<section
		v-if="fileUrl"
		class="narration-block not-prose my-5 flex flex-col gap-2"
		:aria-label="title || __('Narration')"
	>
		<p v-if="title" class="text-p-base font-medium text-ink-gray-9">
			{{ title }}
		</p>
		<AudioBlock :key="fileUrl" :file="fileUrl" />
		<details
			v-if="transcript"
			class="rounded-6 border border-outline-gray-2 px-3 py-2"
		>
			<summary class="cursor-pointer text-p-sm font-medium text-ink-gray-7">
				{{ __('Transcript') }}
			</summary>
			<p class="mt-2 whitespace-pre-line text-p-base text-ink-gray-8">
				{{ transcript }}
			</p>
		</details>
	</section>
</template>

<script setup lang="ts">
import AudioBlock from '@/components/AudioBlock.vue'

defineProps<{
	fileUrl?: string
	title?: string
	transcript?: string
}>()
</script>
