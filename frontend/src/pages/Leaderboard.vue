<template>
	<div>
		<PageHeader :breadcrumbs="breadcrumbs">
			<template #actions>
				<TabButtons
					v-model="period"
					:options="periodOptions"
					class="!w-fit shrink-0"
				/>
			</template>
		</PageHeader>

		<div class="p-5">
			<!-- The board is capped server-side; the label says so up front. -->
			<div class="mb-3 text-p-base-medium text-ink-gray-6">
				{{ __('Top 50') }}
			</div>

			<SkeletonLoader
				v-if="leaderboard.loading && !leaderboard.data"
				variant="list"
				:count="6"
			/>

			<LoadError
				v-else-if="loadError"
				:error="loadError"
				@retry="leaderboard.reload()"
			/>

			<div
				v-else-if="!rows.length"
				class="flex min-h-64 flex-col items-center justify-center gap-3 rounded-5 border px-6 py-10 text-center"
			>
				<span
					class="lucide-trophy size-7.5 text-ink-gray-6"
					aria-hidden="true"
				/>
				<span class="text-lg-medium text-ink-gray-8">
					{{ __('No points yet') }}
				</span>
				<span class="text-p-base text-ink-gray-6">
					{{ __('Learners will appear here as they earn points.') }}
				</span>
			</div>

			<ul v-else class="flex flex-col rounded-5 border">
				<!-- The API rows carry no member key (emails never leave the
					server), and each fetch replaces the whole server-sorted
					list, so the rank index is the key. -->
				<li
					v-for="(row, index) in rows"
					:key="index"
					data-testid="leaderboard-row"
					class="flex items-center gap-3 border-b border-outline-gray-1 px-4 py-2.5 last:border-b-0"
				>
					<span class="w-6 shrink-0 text-end text-p-sm text-ink-gray-6">
						{{ index + 1 }}
					</span>
					<UserAvatar :user="{ full_name: row.member_name }" size="md" />
					<span class="min-w-0 flex-1 truncate text-p-base text-ink-gray-9">
						{{ row.member_name }}
					</span>
					<span
						class="shrink-0 text-p-base-medium text-ink-gray-9 tabular-nums"
					>
						{{ formatPoints(row.points) }}
					</span>
				</li>
			</ul>
		</div>
	</div>
</template>
<script setup>
import { TabButtons, createResource, usePageMeta } from 'frappe-ui'
import { computed, ref, watch } from 'vue'
import PageHeader from '@/components/Layouts/PageHeader.vue'
import SkeletonLoader from '@/components/SkeletonLoader.vue'
import LoadError from '@/components/LoadError.vue'
import UserAvatar from '@/components/UserAvatar.vue'
import { firstLoadError } from '@/utils/loadError'
import { sessionStore } from '@/stores/session'

const { brand } = sessionStore()

const breadcrumbs = computed(() => [
	{ label: __('Leaderboard'), route: { name: 'Leaderboard' } },
])

// The API accepts "all" and "month"; the labels are what the toggle shows.
const period = ref('all')
const periodOptions = computed(() => [
	{ label: __('All time'), value: 'all' },
	{ label: __('This month'), value: 'month' },
])

const leaderboard = createResource({
	url: 'lms.lms.api_points.get_leaderboard',
	auto: true,
	makeParams: () => ({ period: period.value }),
})

// A period switch refetches; the rows stay on screen until the new ones land,
// so the focus never jumps out from under the reader.
watch(period, () => leaderboard.reload())

// Once a board has loaded, a later failure keeps it on screen.
const loadError = computed(() => firstLoadError(leaderboard))

const rows = computed(() => leaderboard.data || [])

// Indian digit grouping, per house convention: 1,25,000, not 125,000.
const formatPoints = (points) => Number(points || 0).toLocaleString('en-IN')

usePageMeta(() => {
	return {
		title: __('Leaderboard'),
		icon: brand.favicon,
	}
})
</script>
