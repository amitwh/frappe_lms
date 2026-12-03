<template>
	<SkeletonLoader
		v-if="overview.loading && !overview.data"
		variant="list"
		:count="6"
	/>

	<LoadError
		v-else-if="loadError"
		:error="loadError"
		@retry="overview.reload()"
	/>

	<div v-else-if="data" class="flex flex-col gap-6">
		<div class="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
			<div v-for="card in cards" :key="card.title" data-testid="stat-card">
				<NumberCard
					:title="card.title"
					:value="card.value"
					:format="card.format"
				/>
			</div>
		</div>

		<div class="grid grid-cols-1 gap-4 lg:grid-cols-2">
			<ChartCard class="h-72">
				<BarChart
					:data="enrollmentRows"
					x="month"
					:y="['enrollments']"
					:title="__('Enrollments')"
					:subtitle="__('Last 12 months')"
					:series-config="{ enrollments: { label: __('Enrollments') } }"
				/>
			</ChartCard>
			<ChartCard
				v-for="series in revenueSeries"
				:key="series.currency"
				class="h-72"
			>
				<BarChart
					:data="series.rows"
					x="month"
					:y="['amount']"
					:title="series.title"
					:subtitle="__('Last 12 months')"
					:series-config="{ amount: { label: __('Revenue') } }"
				/>
			</ChartCard>
		</div>

		<section aria-labelledby="analytics-top-courses">
			<h2
				id="analytics-top-courses"
				class="mb-3 text-lg-medium text-ink-gray-9"
			>
				{{ __('Top courses by enrollment') }}
			</h2>
			<CourseMetricsTable
				v-if="data.top_courses.length"
				:courses="data.top_courses"
				:exportable="isModerator"
			/>
			<p v-else class="text-p-base text-ink-gray-6">
				{{ __('No enrollments yet.') }}
			</p>
		</section>

		<section aria-labelledby="analytics-at-risk">
			<h2 id="analytics-at-risk" class="text-lg-medium text-ink-gray-9">
				{{ __('At-risk learners') }}
			</h2>
			<p class="mb-3 mt-1 text-p-sm text-ink-gray-6">
				{{ atRiskRule }}
			</p>
			<div
				v-if="data.at_risk.learners.length"
				class="overflow-x-auto rounded-5 border"
			>
				<table class="w-full text-p-base">
					<thead>
						<tr class="border-b border-outline-gray-1 text-ink-gray-6">
							<th scope="col" class="px-4 py-2.5 text-start">
								{{ __('Learner') }}
							</th>
							<th scope="col" class="px-4 py-2.5 text-start">
								{{ __('Course') }}
							</th>
							<th scope="col" class="px-4 py-2.5 text-end">
								{{ __('Enrolled on') }}
							</th>
							<th scope="col" class="px-4 py-2.5 text-end">
								{{ __('Days enrolled') }}
							</th>
							<th scope="col" class="px-4 py-2.5 text-end">
								{{ __('Lessons completed') }}
							</th>
						</tr>
					</thead>
					<tbody class="text-ink-gray-9 tabular-nums">
						<tr
							v-for="row in data.at_risk.learners"
							:key="row.enrollment"
							data-testid="at-risk-row"
							class="border-b border-outline-gray-1 last:border-b-0"
						>
							<td class="px-4 py-2.5">
								{{ row.member_name }}
								<span class="block text-p-sm text-ink-gray-6">
									{{ row.member }}
								</span>
							</td>
							<td class="px-4 py-2.5">{{ row.course_title }}</td>
							<td class="px-4 py-2.5 text-end">
								{{ formatDay(row.enrolled_on) }}
							</td>
							<td class="px-4 py-2.5 text-end">
								{{ formatCount(row.days_enrolled) }}
							</td>
							<td class="px-4 py-2.5 text-end">
								{{ formatPercent(row.completion_percent) }}
							</td>
						</tr>
					</tbody>
				</table>
			</div>
			<p v-else class="text-p-base text-ink-gray-6">
				{{ __('Nobody is at risk right now.') }}
			</p>
			<p
				v-if="data.at_risk.total > data.at_risk.learners.length"
				class="mt-2 text-p-sm text-ink-gray-6"
			>
				{{ atRiskCap }}
			</p>
		</section>
	</div>
</template>
<script setup lang="ts">
import { createResource } from 'frappe-ui'
import { BarChart, ChartCard, NumberCard } from 'frappe-ui/charts'
import { computed } from 'vue'
import CourseMetricsTable from '@/components/Analytics/CourseMetricsTable.vue'
import LoadError from '@/components/LoadError.vue'
import SkeletonLoader from '@/components/SkeletonLoader.vue'
import {
	formatCount,
	formatDay,
	formatMoney,
	formatMonth,
	formatPercent,
} from '@/utils/analytics'
import { firstLoadError } from '@/utils/loadError'
import type { AdminOverview } from '@/types/analytics'

defineProps<{ isModerator: boolean }>()

const overview = createResource({
	url: 'lms.lms.api_analytics.get_admin_overview',
	auto: true,
})

const data = computed<AdminOverview | null>(() => overview.data || null)

const loadError = computed(() => firstLoadError(overview))

// Money is never added across currencies, so each gets its own card and chart.
const titleFor = (currency: string, count: number): string =>
	count > 1 ? `${__('Revenue')} (${currency})` : __('Revenue')

const cards = computed(() => {
	const totals = data.value?.totals
	if (!totals) return []
	const count = (title: string, value: number) => ({
		title,
		value,
		format: formatCount,
	})
	const revenue = totals.revenue.length
		? totals.revenue
		: [{ currency: 'INR', amount: 0 }]
	return [
		count(__('Courses'), totals.courses),
		count(__('Published'), totals.published_courses),
		count(__('Enrollments'), totals.enrollments),
		count(__('Completions'), totals.completions),
		count(__('Certificates issued'), totals.certificates),
		...revenue.map((row) => ({
			title: titleFor(row.currency, revenue.length),
			value: row.amount,
			format: formatMoney(row.currency),
		})),
	]
})

const enrollmentRows = computed(() =>
	(data.value?.monthly_enrollments ?? []).map((row) => ({
		month: formatMonth(row.month),
		enrollments: row.enrollments,
	}))
)

const revenueSeries = computed(() => {
	const all = data.value?.monthly_revenue ?? []
	return all.map((series) => ({
		currency: series.currency,
		title: titleFor(series.currency, all.length),
		rows: series.months.map((row) => ({
			month: formatMonth(row.month),
			amount: row.amount,
		})),
	}))
})

const atRiskRule = computed(() => {
	const rule = data.value?.at_risk
	if (!rule) return ''
	return __(
		'Enrolled more than {0} days ago with less than {1}% of lessons completed.'
	).format(String(rule.after_days), String(rule.below_percent))
})

const atRiskCap = computed(() => {
	const risk = data.value?.at_risk
	if (!risk) return ''
	return __('Showing the {0} longest enrolled of {1}.').format(
		formatCount(risk.learners.length),
		formatCount(risk.total)
	)
})
</script>
