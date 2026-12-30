<template>
	<!-- A corner pill, so it never sits on top of a page's title. -->
	<div
		v-if="!online"
		class="pointer-events-none fixed end-2 top-2 z-50 rounded-full bg-surface-amber-2 px-2.5 py-1 text-p-xs font-medium text-ink-gray-8 shadow"
		role="status"
		:title="__('You are offline. Showing what is saved on this device.')"
	>
		<span aria-hidden="true">{{ __('Offline') }}</span>
		<span class="sr-only">
			{{ __('You are offline. Showing what is saved on this device.') }}
		</span>
	</div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { toast } from 'frappe-ui'
import { sessionStore } from '@/stores/session'
import { registerOffline } from '@/offline/worker'
import { flushCompletions } from '@/offline/progressQueue'

const session = sessionStore() as { user: string | null }
const online = ref(navigator.onLine !== false)

const sync = async () => {
	if (!session.user) return
	const sent = await flushCompletions(session.user)
	if (sent)
		toast.success(
			__('Lessons finished offline are now recorded: {0}').format(sent)
		)
}

const reconnected = () => {
	online.value = true
	void sync()
}
const lost = () => (online.value = false)

onMounted(() => {
	window.addEventListener('online', reconnected)
	window.addEventListener('offline', lost)
	// A worker that fails to register leaves the app as it was, online only.
	registerOffline(session.user).catch((error) => console.error(error))
	void sync()
})

onBeforeUnmount(() => {
	window.removeEventListener('online', reconnected)
	window.removeEventListener('offline', lost)
})
</script>
