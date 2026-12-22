<template>
	<!-- max-sm only: on a phone these clear the 44px touch-target floor
	     (frappe-ui's default height is 32px); desktop keeps its current size. -->
	<Button
		v-if="hasPrev"
		class="max-sm:!h-11 max-sm:!px-3"
		@click="emit('switch', 'prev')"
	>
		<template #prefix>
			<span class="lucide-chevron-left size-4 rtl:rotate-180" />
		</template>
		<span>{{ __('Previous') }}</span>
	</Button>
	<Button
		v-if="hasNext"
		class="max-sm:!h-11 max-sm:!px-3"
		@click="emit('switch', 'next')"
	>
		<template #suffix>
			<span class="lucide-chevron-right size-4 rtl:rotate-180" />
		</template>
		<span>{{ __('Next') }}</span>
	</Button>
	<Button
		v-else
		:route="{ name: 'CourseDetail', params: { courseName } }"
		class="text-p-base-medium max-sm:!h-11 max-sm:!px-3"
	>
		{{ __('Back to Course') }}
	</Button>
</template>
<script setup lang="ts">
import { Button } from 'frappe-ui'

defineProps<{
	hasPrev: boolean
	hasNext: boolean
	courseName: string
}>()

const emit = defineEmits<{
	switch: [direction: 'prev' | 'next']
}>()
</script>
