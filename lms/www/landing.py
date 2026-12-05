no_cache = 1


def get_context(context):
	"""The marketing page at the site root.

	The page itself is static and built by the ci-app-homepage skill: the HTML
	in lms/www/landing.html, the stylesheet, fonts and the brochure PDF in
	lms/public/homepage, which Frappe serves under /assets/lms.

	This controller exists for one thing, and it is the module-level no_cache
	above. A page Frappe can cache is cached for half an hour in redis, and a
	deploy that changes the page would not be visible until the copy expired.
	The page is cheap to render and has to be current, so it is not cached.

	Website Settings.home_page points the site root at this page, and the
	website_user_home_page hook in lms/hooks.py sends a signed-in user to their
	dashboard instead.
	"""
	context.title = "ConcreteInfo LMS"
	return context
