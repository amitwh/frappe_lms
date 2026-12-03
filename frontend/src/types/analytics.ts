// The shapes lms.lms.api_analytics answers with.

export interface CourseMetrics {
	course: string
	title: string
	enrollments: number
	completions: number
	completion_rate: number | null
	average_progress: number | null
}

export interface CurrencyAmount {
	currency: string
	amount: number
}

export interface AtRiskLearner {
	enrollment: string
	member: string
	member_name: string
	course: string
	course_title: string
	enrolled_on: string
	days_enrolled: number
	completion_percent: number
}

export interface AdminOverview {
	totals: {
		courses: number
		published_courses: number
		enrollments: number
		completions: number
		certificates: number
		revenue: CurrencyAmount[]
	}
	monthly_enrollments: { month: string; enrollments: number }[]
	monthly_revenue: {
		currency: string
		months: { month: string; amount: number }[]
	}[]
	top_courses: CourseMetrics[]
	at_risk: {
		after_days: number
		below_percent: number
		total: number
		learners: AtRiskLearner[]
	}
}

export interface InstructorOverview {
	courses: CourseMetrics[]
}
