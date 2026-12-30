import frappe

from lms.lms.similarity import check_similarity
from lms.lms.test_helpers import BaseTestUtils

COPIED = (
	"Curing keeps the concrete moist and warm long enough for the cement to hydrate, "
	"which gives the strength and durability the mix was designed for in service."
)
OWN = (
	"On our site we wrap columns in wet hessian, check them twice a shift and keep a "
	"register, because the afternoon wind dries an exposed face within the hour."
)


class TestSimilarity(BaseTestUtils):
	def setUp(self):
		super().setUp()
		key = frappe.generate_hash(length=6).lower()
		self.users = [
			self._create_user(f"sim{i}-{key}@example.com", "Sim", str(i), ["LMS Student"]).name
			for i in range(3)
		]
		assignment = frappe.get_doc(
			{"doctype": "LMS Assignment", "title": f"Curing {key}", "type": "Text", "question": "Why cure?"}
		).insert(ignore_permissions=True)
		self.submissions = []
		for user, answer in zip(self.users, (COPIED, COPIED, OWN), strict=True):
			doc = frappe.get_doc(
				{
					"doctype": "LMS Assignment Submission",
					"assignment": assignment.name,
					"member": user,
					"type": "Text",
					"answer": f"<p>{answer}</p>",
				}
			).insert(ignore_permissions=True)
			self.submissions.append(doc.name)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def test_the_copy_is_found_and_the_original_work_is_not(self):
		report = check_similarity(self.submissions[0])
		self.assertEqual(report["compared"], 2)
		self.assertEqual(
			[(m["percent"], m["submission"]) for m in report["matches"]], [(100, self.submissions[1])]
		)
		self.assertEqual(check_similarity(self.submissions[2])["matches"], [])

	def test_a_learner_may_not_run_it_even_on_their_own_work(self):
		frappe.set_user(self.users[0])
		self.assertRaises(frappe.PermissionError, check_similarity, self.submissions[0])

	def test_a_few_words_are_too_few_to_compare(self):
		frappe.db.set_value("LMS Assignment Submission", self.submissions[0], "answer", "<p>Keep it wet.</p>")
		self.assertTrue(check_similarity(self.submissions[0])["too_short"])
