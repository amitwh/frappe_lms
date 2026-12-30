<template>
	<div
		data-testid="nudge-card"
		class="mt-8 rounded-4 border border-outline-gray-1 p-5"
	>
		<h3 class="text-lg-semibold text-ink-gray-8">
			{{ __('Automated nudges') }}
		</h3>
		<p class="mt-1 text-p-sm text-ink-gray-6">
			{{ __('Nothing is mailed until a switch is on.') }}
		</p>
		<div class="mt-4 flex flex-col gap-4">
			<div class="flex flex-wrap items-end justify-between gap-4">
				<Switch
					v-model="never"
					data-testid="nudge-never"
					:label="__('Nudge members who never sign in')"
				/>
				<FormControl
					v-model="afterDays"
					type="number"
					:min="0"
					:max="30"
					:label="__('First nudge after (days)')"
					data-testid="nudge-after-days"
					class="w-32"
				/>
			</div>
			<Switch
				v-model="stalled"
				data-testid="nudge-stalled"
				:label="__('Nudge learners who stop progressing')"
			/>
			<Switch
				v-model="expiring"
				data-testid="nudge-expiring"
				:label="__('Remind learners before a certificate expires')"
			/>
			<Switch
				v-model="weekly"
				data-testid="nudge-weekly"
				:label="__('Weekly summary to the Admins')"
			/>
			<FormControl
				v-model="intervalDays"
				type="number"
				:min="1"
				:max="90"
				:label="__('Days between nudges')"
				data-testid="nudge-interval"
				class="w-32"
			/>
		</div>
		<div class="mt-5">
			<Button
				variant="solid"
				data-testid="nudge-save"
				:label="__('Save')"
				:loading="saving"
				@click="saveNudges"
			/>
		</div>
	</div>
</template>

<script setup lang="ts">
import { Button, FormControl, Switch, toast } from 'frappe-ui'
import type { FrappeResourceError } from 'frappe-ui'
import { ref, watch } from 'vue'
import { setNudges } from '@/components/Settings/Organisation/progress'
import type { OrganisationNudges } from '@/components/Settings/Organisation/progress'
import { orgMemberError } from '@/components/Settings/Organisation/organisation'

// The organisation's own nudge switches, below the grid: nothing is mailed
// until one is on, and saving posts all five values at once. The switches
// start from the dashboard's nudges and re-start whenever the organisation
// (and so the dashboard) changes under them.

const props = defineProps<{
	organisation: string
	/** The dashboard's `nudges`; undefined until it has loaded. */
	nudges?: OrganisationNudges
}>()

const never = ref(false)
const afterDays = ref(2)
const stalled = ref(false)
const intervalDays = ref(7)
const weekly = ref(false)
const expiring = ref(false)
const saving = ref(false)

// The fallbacks are the document's own defaults (after 2 days, every 7).
watch(
	() => props.nudges,
	(nudges) => {
		never.value = Boolean(nudges?.never_signed_in)
		afterDays.value = nudges?.after_days ?? 2
		stalled.value = Boolean(nudges?.stalled)
		intervalDays.value = nudges?.interval_days ?? 7
		weekly.value = Boolean(nudges?.weekly_digest)
		expiring.value = Boolean(nudges?.expiring_certificates)
	},
	{ immediate: true }
)

const clamp = (value: number, min: number, max: number): number =>
	Math.min(max, Math.max(min, Math.round(value || 0)))

const saveNudges = async (): Promise<void> => {
	if (saving.value) return
	saving.value = true
	try {
		const saved = await setNudges(props.organisation, {
			never_signed_in: never.value ? 1 : 0,
			after_days: clamp(Number(afterDays.value), 0, 30),
			stalled: stalled.value ? 1 : 0,
			interval_days: clamp(Number(intervalDays.value), 1, 90),
			weekly_digest: weekly.value ? 1 : 0,
			expiring_certificates: expiring.value ? 1 : 0,
		})
		// The server's rounding is the truth of the two day counts.
		afterDays.value = saved.after_days
		intervalDays.value = saved.interval_days
		toast.success(__('Saved'))
	} catch (error) {
		toast.error(
			orgMemberError(
				error as FrappeResourceError,
				__('Could not save the nudges')
			)
		)
		console.error(error)
	} finally {
		saving.value = false
	}
}
</script>
