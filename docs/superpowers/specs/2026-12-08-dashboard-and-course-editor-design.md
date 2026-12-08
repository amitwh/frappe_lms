# Sorting, filters and export on the dashboards; options in the course editor

*08-12-2026. Amit: "add filters and sort to dashboard also" and "add more options to dashboards and course designer too".*

## Intent

An instructor with a long students list must find the people they want without paging, and open the list in Excel as they see it. A designer on a long course must find a lesson without scrolling the outline.

## Course and batch dashboards

- **Sort on every column** of the students list: Name, Progress, Last active, Enrolled. The sort is made in the database before paging, with the member as the tie-break, so a row never repeats across a page. A key that is not on the allow-list is refused, as the session report does it. With no key the list keeps today's order.
- **Filters.** A Stage menu lists every stage the list can filter on, not only the group of a filter that is already applied. A paid course also gets a Payment menu (Paid, Pending, Free). A filter picked from a card still shows as the removable label it always was.
- **Export** downloads the list as it stands, with its search, filters and sort, as xlsx or csv, capped at 10,000 rows. The export answers the same access check as the list and is in the read-only endpoint list and in the learner test.
- A click on a header cycles three ways: the usual direction for that column, the other direction, then back to the course's own order.

Decisions made while building:

- Progress in the batch list sorts by the summed course progress the list shows, and in the course list by lessons completed.
- Times in the export are `dd/MM/yyyy HH:mm` in the site's clock. The framework's `formatdate` stops at the date and its datetime tokens differ from its date tokens, so the format is written out once.
- The batch export adds the two attendance columns only where the list's rows carry them.

## Course editor

A toolbar above the outline, in edit mode only:

- **Search** lessons by title; a chapter with no match hides.
- **Filter** by lesson kind (read off the icon the app stamps on a lesson), by scheduled and by locked. Only entries this course can match are offered.
- **Sort** lessons within each chapter by title.
- **Expand all** and **Collapse all**.
- A count line: "12 lessons in 4 chapters", or "3 of 12 lessons" while something is hidden.

Decisions made while building:

- While the outline is searched, filtered or sorted, drag-and-drop is off for chapters and lessons, and the page says so with a button that restores the course order. The rows on screen are then a copy; dragging would write a view onto the course order. With nothing active the outline hands its own array to the drag list, exactly as before.
- Expand all stays in force until the next Expand or Collapse, so a chapter that returns after a search arrives as the designer last asked. A test pins this: the first review tried to drop the state after one remount and a chapter that came back was closed.
- The count line is four sentences, not one with numbers dropped in, so "1 lesson in 1 chapter" never reads "1 lessons in 1 chapters".
- Nothing to search, filter or sort is shown while the course has no chapters.
- Not built: bulk publish or unpublish, duplicating a lesson or chapter. Both need server work and a decision on what a copy carries.

## Verification

- Server: `test_course_dashboard_api` 12, `test_batch_dashboard_api` 8, `test_mutating_endpoints_post_only` 10, `test_learner_has_no_staff_reach` 6.
- Frontend: `dashboardStudentList` 8 new tests, `courseOutlineOptions` 12 new tests; the whole suite 2,647 on the deployed revision and 2,658 with the upstream merge.
- A real browser on the rehearsal stack: the dashboard headers cycle through their three states and the order changes (oldest enrolment first on the second click); the course editor's search narrows to one lesson and says "1 of 2 lessons", its sort orders by title and shows the hint, expand and collapse work, and the reset restores the course order.
