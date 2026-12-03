<template>
	<div class="flex min-h-full flex-col bg-surface-base text-ink-gray-9">
		<!-- The landing page is the one screen that does not sit inside the app's
		     sidebar layout, so it carries its own header: the wordmark, the two
		     sections a visitor is most likely to want, and the way in. -->
		<header
			class="sticky top-0 z-20 border-b border-outline-gray-2 bg-surface-base"
		>
			<div
				class="mx-auto flex w-full max-w-5xl items-center justify-between gap-4 px-5 py-3"
			>
				<router-link
					:to="{ name: 'Landing' }"
					class="flex items-center gap-2 rounded-4 focus:outline-none focus:focus-ring"
				>
					<LMSLogo class="size-8 shrink-0" />
					<span class="text-base-semibold">{{ productName }}</span>
				</router-link>

				<nav class="flex items-center gap-1 sm:gap-3">
					<router-link
						:to="{ name: 'Courses' }"
						class="rounded-4 px-3 py-2 text-sm-medium text-ink-gray-7 hover:text-ink-gray-9 focus:outline-none focus:focus-ring"
					>
						{{ __('Courses') }}
					</router-link>
					<router-link
						:to="{ name: 'Batches' }"
						class="hidden rounded-4 px-3 py-2 text-sm-medium text-ink-gray-7 hover:text-ink-gray-9 focus:outline-none focus:focus-ring sm:inline-flex"
					>
						{{ __('Batches') }}
					</router-link>
					<router-link
						v-if="session.isLoggedIn"
						:to="{ name: 'Home' }"
						data-testid="landing-header-dashboard"
						class="rounded-5 bg-surface-gray-10 px-3 py-2 text-sm-semibold text-ink-base hover:opacity-90 focus:outline-none focus:focus-ring"
					>
						{{ __('My dashboard') }}
					</router-link>
					<a
						v-else
						:href="safeUrl(loginHref)"
						data-testid="landing-header-signin"
						class="rounded-5 bg-surface-gray-10 px-3 py-2 text-sm-semibold text-ink-base hover:opacity-90 focus:outline-none focus:focus-ring"
					>
						{{ __('Sign in') }}
					</a>
				</nav>
			</div>
		</header>

		<!-- Hero -->
		<section class="mx-auto w-full max-w-5xl px-5 py-12 sm:py-20">
			<div class="max-w-3xl">
				<p
					class="mb-4 inline-flex items-center gap-2 rounded-5 border border-outline-amber-1 bg-surface-amber-1 px-3 py-1 text-xs-medium text-ink-amber-5"
				>
					<span
						class="size-1.5 rounded-full bg-surface-orange-6"
						aria-hidden="true"
					/>
					{{ __('Learning for the construction industry') }}
				</p>

				<h1 class="text-3xl-semibold sm:text-4xl-semibold">
					{{ productName }}
				</h1>

				<p class="mt-4 text-p-lg leading-7 text-ink-gray-7">
					{{
						__(
							'Courses, quizzes and live batches for concrete engineers, site teams and RMC professionals — learn at your own pace, on any device, and finish with a certificate.'
						)
					}}
				</p>

				<div class="mt-8 flex flex-col gap-3 sm:flex-row sm:items-center">
					<router-link
						:to="{ name: 'Courses' }"
						data-testid="landing-cta-courses"
						class="inline-flex items-center justify-center gap-2 rounded-5 bg-surface-gray-10 px-5 py-3 text-base-semibold text-ink-base hover:opacity-90 focus:outline-none focus:focus-ring"
					>
						{{ __('Browse courses') }}
					</router-link>
					<a
						v-if="!session.isLoggedIn"
						:href="safeUrl(loginHref)"
						data-testid="landing-cta-signin"
						class="inline-flex items-center justify-center gap-2 rounded-5 border border-outline-gray-3 bg-surface-base px-5 py-3 text-base-semibold text-ink-gray-9 hover:bg-surface-gray-2 focus:outline-none focus:focus-ring"
					>
						{{ __('Sign in to start learning') }}
					</a>
					<router-link
						v-else
						:to="{ name: 'Home' }"
						data-testid="landing-cta-dashboard"
						class="inline-flex items-center justify-center gap-2 rounded-5 border border-outline-gray-3 bg-surface-base px-5 py-3 text-base-semibold text-ink-gray-9 hover:bg-surface-gray-2 focus:outline-none focus:focus-ring"
					>
						{{ __('Go to your dashboard') }}
					</router-link>
				</div>

				<p class="mt-4 text-p-sm text-ink-gray-6">
					{{
						__(
							'No account needed to browse the catalogue. Sign in only when you enrol.'
						)
					}}
				</p>
			</div>
		</section>

		<!-- What the site holds, counted by the same endpoints the catalogue uses.
		     A stat whose request failed is left out rather than shown as a zero. -->
		<section
			v-if="stats.length"
			data-testid="landing-stats"
			class="border-y border-outline-gray-2 bg-surface-gray-1"
		>
			<div
				class="mx-auto grid w-full max-w-5xl grid-cols-1 gap-6 px-5 py-8 sm:grid-cols-3"
			>
				<div
					v-for="stat in stats"
					:key="stat.label"
					data-testid="landing-stat"
					class="flex flex-col gap-1"
				>
					<span class="text-3xl-semibold text-ink-gray-9">
						{{ stat.value }}
					</span>
					<span class="text-p-sm text-ink-gray-7">
						{{ stat.label }}
					</span>
				</div>
			</div>
		</section>

		<!-- Featured courses -->
		<section class="mx-auto w-full max-w-5xl px-5 py-12 sm:py-16">
			<div
				class="mb-6 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between"
			>
				<div>
					<h2 class="text-2xl-semibold">
						{{ __('Featured courses') }}
					</h2>
					<p class="mt-1 text-p-base text-ink-gray-7">
						{{ __('Published and open to enrol') }}
					</p>
				</div>
				<router-link
					:to="{ name: 'Courses' }"
					class="text-sm-medium text-ink-gray-7 underline hover:text-ink-gray-9 focus:outline-none focus:focus-ring"
				>
					{{ __('See all courses') }}
				</router-link>
			</div>

			<div
				v-if="featuredCourses.length"
				class="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3"
			>
				<div
					v-for="course in featuredCourses"
					:key="course.name"
					data-testid="landing-course"
				>
					<CourseCard
						:course="course"
						:to="{
							name: 'CourseDetail',
							params: { courseName: course.name },
						}"
					/>
				</div>
			</div>

			<div
				v-else
				data-testid="landing-courses-empty"
				class="rounded-6 border border-dashed border-outline-gray-3 bg-surface-gray-1 px-5 py-10 text-center"
			>
				<p class="text-base-semibold text-ink-gray-9">
					{{ __('No published courses yet') }}
				</p>
				<p class="mt-1 text-p-sm text-ink-gray-7">
					{{
						__(
							'Published courses will show up here as soon as an instructor releases them.'
						)
					}}
				</p>
			</div>
		</section>

		<!-- What the platform does -->
		<section class="border-t border-outline-gray-2 bg-surface-gray-1">
			<div class="mx-auto w-full max-w-5xl px-5 py-12 sm:py-16">
				<h2 class="text-2xl-semibold">{{ __('What you can do here') }}</h2>
				<p class="mt-1 max-w-3xl text-p-base text-ink-gray-7">
					{{
						__(
							'Everything a course needs, in one place — from the first video to the certificate.'
						)
					}}
				</p>

				<div class="mt-8 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
					<div
						v-for="highlight in highlights"
						:key="highlight.title"
						data-testid="landing-highlight"
						class="rounded-6 border border-outline-gray-2 bg-surface-base p-5 shadow-sm"
					>
						<div
							class="mb-3 grid size-9 place-items-center rounded-5 bg-surface-amber-2 text-ink-amber-5"
						>
							<component
								:is="highlight.icon"
								class="size-5"
								aria-hidden="true"
							/>
						</div>
						<h3 class="text-base-semibold">{{ highlight.title }}</h3>
						<p class="mt-1 text-p-sm text-ink-gray-7">
							{{ highlight.description }}
						</p>
					</div>
				</div>
			</div>
		</section>

		<!-- Footer -->
		<footer class="mt-auto border-t border-outline-gray-2 bg-surface-base">
			<div
				class="mx-auto flex w-full max-w-5xl flex-col gap-6 px-5 py-10 sm:flex-row sm:items-start sm:justify-between"
			>
				<div class="flex max-w-sm flex-col gap-2">
					<div class="flex items-center gap-2">
						<LMSLogo class="size-7 shrink-0" />
						<span class="text-base-semibold">{{ productName }}</span>
					</div>
					<p class="text-p-sm text-ink-gray-7">
						{{
							__(
								'Learning, assessment and certification for the people who build with concrete.'
							)
						}}
					</p>
				</div>

				<nav class="flex flex-wrap items-center gap-x-6 gap-y-2">
					<router-link
						:to="{ name: 'Courses' }"
						class="text-sm-medium text-ink-gray-7 hover:text-ink-gray-9 focus:outline-none focus:focus-ring"
					>
						{{ __('Courses') }}
					</router-link>
					<router-link
						:to="{ name: 'Batches' }"
						class="text-sm-medium text-ink-gray-7 hover:text-ink-gray-9 focus:outline-none focus:focus-ring"
					>
						{{ __('Batches') }}
					</router-link>
					<router-link
						:to="{ name: 'Programs' }"
						class="text-sm-medium text-ink-gray-7 hover:text-ink-gray-9 focus:outline-none focus:focus-ring"
					>
						{{ __('Programs') }}
					</router-link>
					<router-link
						:to="{ name: 'Jobs' }"
						class="text-sm-medium text-ink-gray-7 hover:text-ink-gray-9 focus:outline-none focus:focus-ring"
					>
						{{ __('Jobs') }}
					</router-link>
				</nav>
			</div>

			<div class="border-t border-outline-gray-1">
				<div
					class="mx-auto flex w-full max-w-5xl flex-col gap-1 px-5 py-4 text-p-sm text-ink-gray-6 sm:flex-row sm:items-center sm:justify-between"
				>
					<span>{{ __('© {0} ConcreteInfo LMS').format(year) }}</span>
					<span>{{ __('Built on Frappe Learning') }}</span>
				</div>
			</div>
		</footer>
	</div>
</template>

<script setup>
import { computed } from 'vue'
import { createListResource, createResource, usePageMeta } from 'frappe-ui'
import {
	BookOpen,
	CircleCheck,
	ClipboardCheck,
	Code,
	GraduationCap,
	Users,
} from 'lucide-vue-next'
import { sessionStore } from '@/stores/session'
import { loginUrl } from '@/utils/login'
import { safeUrl } from '@/utils/safeUrl'
import CourseCard from '@/components/CourseCard.vue'
import LMSLogo from '@/components/Icons/LMSLogo.vue'

const session = sessionStore()

const productName = __('ConcreteInfo LMS')
const loginHref = loginUrl()
const year = new Date().getFullYear()

// The same endpoint the catalogue list uses. It is whitelisted for guests and
// pinned to published rows for anyone not entitled to drafts, and `live` puts
// the courses an instructor marked as featured at the head of the list.
const courses = createListResource({
	doctype: 'LMS Course',
	url: 'lms.lms.utils.get_courses',
	filters: { published: 1, upcoming: 0, live: 1 },
	pageLength: 6,
	auto: true,
})

const featuredCourses = computed(() => courses.data || [])

// Counts for the strip. Every one of these endpoints is open to guests and
// answers with a COUNT, so the strip costs the same whatever the site holds.
const publishedCourses = createResource({
	url: 'lms.lms.utils.get_course_count',
	makeParams: () => ({ filters: { published: 1, upcoming: 0, live: 1 } }),
	auto: true,
})

const liveBatches = createResource({
	url: 'lms.lms.utils.get_batch_count',
	makeParams: () => ({ filters: { published: 1 } }),
	auto: true,
})

const categories = createResource({
	url: 'lms.lms.utils.get_course_categories',
	auto: true,
})

// A stat whose request failed or has not landed is left out; a count of zero
// is a real answer and is shown.
const stats = computed(() => {
	const rows = []
	if (typeof publishedCourses.data === 'number') {
		rows.push({
			value: publishedCourses.data,
			label: __('Published courses'),
		})
	}
	if (typeof liveBatches.data === 'number') {
		rows.push({ value: liveBatches.data, label: __('Live batches') })
	}
	// The category list opens with an empty option, so the count is one less.
	const areas = Array.isArray(categories.data) ? categories.data.length - 1 : 0
	if (areas > 0) {
		rows.push({ value: areas, label: __('Subject areas') })
	}
	return rows
})

const highlights = computed(() => [
	{
		icon: BookOpen,
		title: __('Rich lessons'),
		description: __(
			'Video, text, code and downloads in one lesson, so the same material reads the same way on a phone and on a desk.'
		),
	},
	{
		icon: CircleCheck,
		title: __('Quizzes that grade themselves'),
		description: __(
			'Multiple choice, written answers and timed papers, marked as soon as the learner submits.'
		),
	},
	{
		icon: ClipboardCheck,
		title: __('Assignments and submissions'),
		description: __(
			'Set work with a due date, take submissions in one place and keep the evaluation with the batch.'
		),
	},
	{
		icon: Code,
		title: __('Programming exercises'),
		description: __(
			'Run code against test cases in the browser and keep every attempt against the exercise.'
		),
	},
	{
		icon: Users,
		title: __('Live batches'),
		description: __(
			'Live classes, announcements and a cohort of learners working through the same material.'
		),
	},
	{
		icon: GraduationCap,
		title: __('Certificates'),
		description: __(
			'A certificate on completion, with the evaluations and assessments that back it up.'
		),
	},
])

usePageMeta(() => {
	return {
		title: productName,
		icon: session.brand.favicon,
	}
})
</script>
