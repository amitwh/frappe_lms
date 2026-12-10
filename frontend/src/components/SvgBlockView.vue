<template>
	<figure v-if="showAnything" class="svg-block not-prose my-5 w-full">
		<!-- Diagram and full-size view render the same sanitized markup; the
		     click target is the stage, the Dialog carries the larger copy. -->
		<div
			v-if="hasDiagram"
			role="button"
			tabindex="0"
			:aria-label="__('Open the diagram larger')"
			class="svg-block-stage w-full cursor-zoom-in [&>svg]:h-auto [&>svg]:w-full"
			@click="dialogOpen = true"
			@keydown.enter.prevent="dialogOpen = true"
		>
			<div v-safe-svg="diagram" />
		</div>
		<p v-else-if="attempted" class="text-p-sm text-ink-gray-6">
			{{ __('This diagram could not be displayed.') }}
		</p>
		<figcaption
			v-if="caption"
			class="mt-2 text-p-sm text-ink-gray-6"
			v-safe-html:basic="caption"
		/>
		<Dialog v-model:open="dialogOpen" size="5xl" :title="__('Diagram')">
			<template #default>
				<div
					class="svg-block-full w-full [&>svg]:h-auto [&>svg]:w-full"
					v-safe-svg="diagram"
				/>
			</template>
		</Dialog>
	</figure>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Dialog } from 'frappe-ui'
import { safeSvgSanitize } from '@/directives/safeSvg'

const props = defineProps<{
	markup?: string
	fileUrl?: string
	caption?: string
}>()

// The text fetched for a fileUrl, and whether the fetch went wrong enough
// that the fallback line is what the learner should see.
const fetched = ref('')
const failed = ref(false)

onMounted(async () => {
	if (props.markup || !props.fileUrl) return
	try {
		const response = await fetch(props.fileUrl)
		fetched.value = response.ok ? await response.text() : ''
	} catch {
		failed.value = true
	}
})

const diagram = computed(() => {
	if (props.markup) return safeSvgSanitize(props.markup).trim()
	if (failed.value) return ''
	return safeSvgSanitize(fetched.value).trim()
})

const hasDiagram = computed(() => diagram.value.includes('<svg'))
const attempted = computed(() => !!props.markup || !!props.fileUrl)
const showAnything = computed(
	() => hasDiagram.value || !!props.caption || attempted.value
)

const dialogOpen = ref(false)
</script>
