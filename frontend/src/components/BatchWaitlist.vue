<template>
	<div v-if="status?.full" class="flex flex-col gap-1">
		<Button
			v-if="status.position === null"
			variant="solid"
			size="md"
			class="w-full"
			:loading="busy"
			@click="change('lms.lms.waitlist.join_waitlist')"
		>
			{{ __('Join the waitlist') }}
		</Button>
		<template v-else>
			<p class="text-p-sm text-ink-gray-7" role="status">
				{{
					__(
						'You are number {0} in the queue. We will email you when a seat is free.'
					).format(status.position)
				}}
			</p>
			<Button
				variant="subtle"
				class="w-full"
				:loading="busy"
				@click="change('lms.lms.waitlist.leave_waitlist')"
			>
				{{ __('Leave the waitlist') }}
			</Button>
		</template>
	</div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Button, call, toast } from 'frappe-ui'
import { resourceErrorMessage } from '@/utils/resource'

const props = defineProps<{ batch: string }>()

const status = ref<{ full: boolean; position: number | null } | null>(null)
const busy = ref(false)

onMounted(async () => {
	status.value = await call('lms.lms.waitlist.get_waitlist_status', {
		batch: props.batch,
	}).catch(() => null)
})

const change = async (method: string) => {
	busy.value = true
	try {
		status.value = await call(method, { batch: props.batch })
	} catch (error) {
		toast.error(resourceErrorMessage(error))
	} finally {
		busy.value = false
	}
}
</script>
