<template>
	<template v-if="isMobile">
		<Button
			variant="subtle"
			class="!size-9"
			:label="__('Session report')"
			:tooltip="__('Session report')"
			data-testid="course-session-report"
			@click="sessionReportOpen = true"
		>
			<template #icon>
				<span class="lucide-clipboard-list size-4" />
			</template>
		</Button>
		<Button
			variant="subtle"
			class="!size-9"
			:label="__('Message participants')"
			:tooltip="__('Message participants')"
			data-testid="course-message-participants"
			@click="noticeOpen = true"
		>
			<template #icon>
				<span class="lucide-message-circle size-4" />
			</template>
		</Button>
	</template>
	<template v-else>
		<Button
			variant="subtle"
			data-testid="course-session-report"
			@click="sessionReportOpen = true"
		>
			<template #prefix>
				<span class="lucide-clipboard-list size-4" />
			</template>
			{{ __('Session report') }}
		</Button>
		<Button
			variant="subtle"
			data-testid="course-message-participants"
			@click="noticeOpen = true"
		>
			<template #prefix>
				<span class="lucide-message-circle size-4" />
			</template>
			{{ __('Message participants') }}
		</Button>
	</template>
	<!-- Every person against every session of this course, with what they did in each. -->
	<SessionReportDialog
		v-if="sessionReportOpen"
		open
		training-type="course"
		:training="course"
		@close="sessionReportOpen = false"
	/>
	<MessageParticipantsDialog v-model:open="noticeOpen" :course="course" />
</template>
<script setup lang="ts">
import { ref } from 'vue'
import { Button } from 'frappe-ui'
import SessionReportDialog from '@/components/Settings/Organisation/SessionReportDialog.vue'
import MessageParticipantsDialog from '@/components/Courses/MessageParticipantsDialog.vue'

defineProps<{ course: string; isMobile: boolean }>()

const sessionReportOpen = ref(false)
const noticeOpen = ref(false)
</script>
