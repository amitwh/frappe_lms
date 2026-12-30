<template>
	<div class="mx-auto max-w-3xl p-5">
		<h1 class="text-2xl-semibold text-ink-gray-9">{{ __('My team') }}</h1>
		<p v-if="team.error" class="mt-6 text-p-base text-ink-red-7" role="alert">
			{{ __('Your team could not be loaded.') }}
		</p>
		<LoadingIndicator v-else-if="!team.data" class="mx-auto mt-10 size-5" />
		<p v-else-if="!team.data.length" class="mt-6 text-p-base text-ink-gray-7">
			{{ __('Nobody reports to you here.') }}
		</p>
		<ul v-else class="mt-4 divide-y rounded-6 border border-outline-gray-2">
			<li
				v-for="person in team.data"
				:key="person.member"
				class="flex flex-wrap items-center justify-between gap-2 p-3"
				data-testid="team-member"
			>
				<div class="min-w-0">
					<p class="truncate text-p-base font-medium text-ink-gray-9">
						{{ person.full_name }}
					</p>
					<p class="text-p-sm text-ink-gray-6">
						{{
							__('{0} of {1} courses completed').format(
								person.completed,
								person.courses
							)
						}}
					</p>
				</div>
				<div class="flex flex-wrap items-center gap-2">
					<Badge v-if="person.expired" theme="red">
						{{ __('{0} expired').format(person.expired) }}
					</Badge>
					<Badge v-if="person.expiring" theme="amber">
						{{ __('{0} expiring').format(person.expiring) }}
					</Badge>
					<Button
						variant="subtle"
						:route="{
							name: 'TrainingRecord',
							params: { member: person.member },
						}"
					>
						{{ __('Training record') }}
					</Button>
				</div>
			</li>
		</ul>
	</div>
</template>

<script setup lang="ts">
import {
	Badge,
	Button,
	createResource,
	LoadingIndicator,
	usePageMeta,
} from 'frappe-ui'

const team = createResource({ url: 'lms.lms.team.get_my_team', auto: true })

usePageMeta(() => ({ title: __('My team') }))
</script>
