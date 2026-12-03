<template>
	<div>
		<PageHeader :breadcrumbs="breadcrumbs">
			<template v-if="isAdmin" #actions>
				<TabButtons v-model="view" :options="views" class="!w-fit shrink-0" />
			</template>
		</PageHeader>

		<div class="p-5">
			<AdminAnalytics
				v-if="isAdmin && view === 'overview'"
				:is-moderator="isModerator"
			/>
			<InstructorAnalytics v-else />
		</div>
	</div>
</template>
<script setup lang="ts">
import { TabButtons, usePageMeta } from 'frappe-ui'
import { computed, ref } from 'vue'
import AdminAnalytics from '@/components/Analytics/AdminAnalytics.vue'
import InstructorAnalytics from '@/components/Analytics/InstructorAnalytics.vue'
import PageHeader from '@/components/Layouts/PageHeader.vue'
import { sessionStore } from '@/stores/session'
import { usersStore } from '@/stores/user'

const { brand } = sessionStore()
const { userResource } = usersStore()

const breadcrumbs = computed(() => [
	{ label: __('Analytics'), route: { name: 'Analytics' } },
])

// Which view to draw only. The API refuses whoever may not read the numbers.
const isModerator = computed(() => Boolean(userResource.data?.is_moderator))
const isAdmin = computed(
	() => isModerator.value || Boolean(userResource.data?.is_system_manager)
)

const view = ref('overview')
const views = computed(() => [
	{ label: __('Overview'), value: 'overview' },
	{ label: __('My courses'), value: 'courses' },
])

usePageMeta(() => {
	return {
		title: __('Analytics'),
		icon: brand.favicon,
	}
})
</script>
