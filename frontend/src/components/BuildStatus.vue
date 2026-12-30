<template>
	<div
		v-if="stale"
		class="fixed bottom-20 end-3 z-50 flex items-center gap-3 rounded-6 border border-outline-gray-2 bg-surface-base px-3 py-2 shadow-xl sm:bottom-4"
		role="status"
	>
		<span class="text-p-sm text-ink-gray-8">
			{{ __('A new version is available.') }}
		</span>
		<Button variant="solid" @click="reload">{{ __('Reload') }}</Button>
	</div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { Button, call } from 'frappe-ui'
import { sessionStore } from '@/stores/session'
import { isStale, running } from '@/utils/buildInfo'

const EVERY_MS = 30 * 60 * 1000

const session = sessionStore() as { user: string | null }
const stale = ref(false)
let timer: ReturnType<typeof setInterval> | undefined

const check = async () => {
	if (!session.user || stale.value || document.visibilityState === 'hidden')
		return
	// No connection, or an older server: nothing to say.
	const served = await call('lms.lms.build_info.get_build_info').catch(
		() => null
	)
	stale.value = isStale(running, served)
}

const reload = () => window.location.reload()

onMounted(() => {
	void check()
	timer = setInterval(check, EVERY_MS)
	document.addEventListener('visibilitychange', check)
})

onBeforeUnmount(() => {
	clearInterval(timer)
	document.removeEventListener('visibilitychange', check)
})
</script>
