<template>
	<div v-if="supported" class="border-t px-4 py-3">
		<Button variant="subtle" class="w-full" :loading="busy" @click="toggle">
			<template #prefix>
				<span
					:class="on ? 'lucide-bell-off' : 'lucide-bell-ring'"
					class="size-4"
				/>
			</template>
			{{
				on ? __('Stop notifying this device') : __('Notify me on this device')
			}}
		</Button>
	</div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Button, toast } from 'frappe-ui'
import {
	currentSubscription,
	disablePush,
	enablePush,
	pushSupported,
} from '@/offline/push'
import { resourceErrorMessage } from '@/utils/resource'

const supported = pushSupported()
const on = ref(false)
const busy = ref(false)

onMounted(async () => {
	if (supported) on.value = Boolean(await currentSubscription())
})

const toggle = async () => {
	busy.value = true
	try {
		await (on.value ? disablePush() : enablePush())
		on.value = !on.value
	} catch (error) {
		toast.error(resourceErrorMessage(error))
	} finally {
		busy.value = false
	}
}
</script>
