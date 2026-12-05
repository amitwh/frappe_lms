programme: TRN-001
title: QA/QC for Construction Sites
hours: 8
domain: QA/QC for Construction Sites
tags: QA/QC, Site Practice, IS 456, IS 516
short_introduction: Site QA plans, checklists, ITPs, cube testing and NCR handling, for engineers and supervisors.
---

Quality on a construction site is not a matter of testing more. It is a matter of
deciding, before concrete is poured and before a reinforcement bar is covered,
what must be true, who checks it, what evidence is produced, and what happens
when the evidence says no.

This programme works through that system as it actually runs on site: the plan
that sits at the top of it, the inspection and test plan that turns it into
hold points, the cube testing that produces the acceptance decision, and the
non-conformance process that carries the awkward cases to a closure somebody
actually signed.

Every module is written against the Indian Standards that govern it — IS 456 for
structural concrete, IS 4926 for ready-mixed concrete, IS 516 for testing, IS
1199 for sampling and IS 10262 for mix design — so the participant can audit the
source rather than take the trainer's word for it.

The programme suits site engineers, quality engineers and supervisors who are
expected to run the QA/QC system rather than merely witness it.

# Chapter: The site QA/QC system

## Lesson: What a site QA plan is, and what it must contain

A quality plan is a list of decisions made before the work starts. It is not a
document for the auditor; it is the document that tells the site engineer what
to do on Tuesday morning when three trades are asking for the same pour to be
released.

A site QA plan normally answers seven questions, and a plan that answers fewer
than seven is not finished:

1. **What is being built, and to what standard.** The structure list, the mix
   design references, the grade of concrete in each element, and the codes the
   work is judged against (typically IS 456:2000, IS 4926, IS 383 and IS 1782).
2. **Who is responsible for what.** The QC manager, the site engineer, the
   laboratory, the third-party inspector and the client's engineer, each with the
   decisions they are allowed to make. An ITP that names a role without naming
   the acceptance authority behind it is not an ITP.
3. **What is inspected, when, and by whom.** The inspection and test plan, one
   row per activity, with the frequency and the acceptance criterion.
4. **What records are produced.** The format number for each record, so the
   file can be assembled without hunting.
5. **What the acceptance criteria are.** Numeric, and traceable to a clause.
   "Cube results are satisfactory" is not a criterion; "the mean of four
   consecutive results is not less than the specified characteristic strength
   plus 0.825 times the established standard deviation, or the specified
   characteristic strength plus 4 N/mm², whichever is greater, and no
   individual result below the specified characteristic strength minus
   4 N/mm² (IS 456 Cl. 16.1 and Table 11)" is.
6. **What happens when something fails.** The non-conformance route, the
   disposition options, and who signs each one.
7. **What is handed over.** The quality dossier: test certificates, cube
   registers, ITP sign-offs, calibration certificates, and the material
   receiving reports.

The order matters. Writing the plan in the order above — scope, people,
inspection, records, criteria, failure, handover — forces the failure route to
be designed while the work is still theoretical. A plan written the other way
round discovers, three months in, that nobody agreed who may accept a
non-conforming pour.

Two rules keep the plan alive rather than filed:

- **Every record named in the plan must have a format.** If the plan says
  "cube register", the register must exist as a numbered format with a version
  and an owner, or the file will be assembled by memory at handover.
- **Every criterion must carry its clause.** IS 456 Cl. 16.1, IS 4926 Cl. 9,
  IS 516 Part 1. A criterion without a clause cannot be defended when the
  client's engineer and the contractor's engineer read the same document
  differently.

## Lesson: The Inspection and Test Plan — hold points, witness points and records

The inspection and test plan (ITP) is the working document of the quality
system: one row per activity, from excavation to handover, each row naming what
is checked, the acceptance criterion, the record produced, the responsible
party, and — the part that makes it control the work rather than describe it —
the point type.

Three point types are used:

- **Hold point (H).** Work stops until the inspection is done and the release
  is signed. Nothing downstream may proceed. A hold point is the only point type
  with real teeth, and it is the one most often downgraded in practice.
- **Witness point (W).** The inspector is invited to witness. Work may proceed
  if the inspector does not attend, but the record must say so.
- **Surveillance / review (S).** The activity is checked by the QC team at a
  frequency the plan sets, without stopping the work.

The distinction between H and W is the single most consequential decision in an
ITP, because it determines whether the inspector's attendance is a precondition
of progress. Getting it wrong in the contractor's favour is the quiet way a
quality system stops working.

For a concrete structure the typical rows run like this:

| Activity | Type | Criterion | Record |
|---|---|---|---|
| Materials received against specification | W | Cement and aggregate as per IS 383 and IS 4926; batch certificates valid | Material Receiving Report |
| Aggregate moisture and grading | S | Zone-wise moisture correction applied before each mix | Moisture Correction Log |
| Trial mix and mix approval | H | Mix meets IS 10262 and the specified grade at the design w/c ratio | Mix Approval Record |
| Formwork and falsework | H | Dimensions, line, level, plumb and support as per the drawings | Pre-Pour Checklist |
| Reinforcement placement | H | Bar size, spacing, laps, cover, chairs and cleanliness per drawings and IS 456 Cl. 26.2 | Reinforcement Inspection Record |
| Concrete placement and compaction | S | No segregation, no bleeding, adequate vibration, placement within the approved rate | Pour Card |
| Cube casting and identification | S | Sampling per IS 1199 and IS 516 Part 1; cubes traceable to the pour | Cube Register |
| Cube test results | H | Acceptance per IS 456 Cl. 16 | Cube Test Report |
| Cover to reinforcement | S | Cover as per drawings, verified before pour | Cover Verification Record |
| Curing | W | Curing method and duration as per IS 456 Cl. 13.5 | Curing Log |
| Any non-conforming work | H | NCR raised, dispositioned and closed before the next step | Non-Conformance Report |

Three failure modes make an ITP decorative:

- **The hold point that is not held.** Reinforcement inspection is the classic.
  The bar-bender is on site, the pour is booked, the inspector is two hours
  away, and the release is signed "later" — sometimes never. A hold point needs
  a named release authority and a defined response time, and the crew needs to
  know that a pour booked without the release simply does not happen.
- **The record that is filled after the pour.** A pre-pour checklist completed
  retrospectively is a false record, and it is worse than no record, because it
  is relied upon.
- **The criterion with no number.** "Cover as per drawings" is fine only if the
  drawing states the cover. Where the drawing is silent, the ITP must state the
  nominal cover and the tolerance that apply to it: the nominal cover is the
  design depth of cover to all reinforcement, including links, and it is not
  less than the diameter of the bar (IS 456 Cl. 26.4.1); the minimum for the
  exposure condition comes from Table 16 — 20 mm for mild, 30 mm for moderate,
  45 mm for severe, 50 mm for very severe and 75 mm for extreme, and 50 mm for
  footings (Cl. 26.4.2); and the as-built cover is allowed to exceed the
  nominal by 10 mm but not to fall short of it (Cl. 12.3.2).

An ITP is a live document. Revise it when the design changes, when a
non-conformance recurs, and when a new party joins the site; record each
revision with its number and date, and reissue the superseded copies so that
only one version is on site at any time.

# Chapter: Testing and acceptance of concrete

## Lesson: Sampling, casting and curing cubes

A cube result is only as good as the sample behind it. The strength of a
structure is judged from 150 mm cubes, and the cubes must represent the concrete
in the structure — which is an instruction about *where* and *when* the sample
was taken, not only about how it was tested.

The sampling rules come from IS 1199 (Methods of sampling and analysis of
concrete) and the test procedure from IS 516 Part 1 (hardened concrete —
methods of test). The essentials:

- **Sample from the point of placing, not from the mixer or the truck.** A
  sample taken from the discharge of the mixer or from the tail of the truck
  does not represent the concrete that went into the structure, because
  segregation and moisture loss have already changed it. For ready-mixed
  concrete, IS 4926 requires the sample to be taken from the discharge of the
  mixer or from the point of placing, and the point chosen must be the one that
  represents the batch in the structure.
- **Composite samples from at least four increments.** A sample representing a
  batch is built from at least four increments taken at regular intervals,
  spread across the batch, and the increments are combined into a composite
  sample. A single scoop taken at the truck's tailgate is not a sample of the
  batch.
- **Sample size and the volume it represents.** For a 150 mm cube, IS 1199
  gives the sample quantity and the equivalent volume of concrete it
  represents, and the sample must be taken so that the strength result applies
  to that volume. The register records the volume represented by each sample.
- **Reduce the sample immediately after collection,** by removing the surplus
  with a scoop or trowel on a clean, non-absorbent surface, so the sample does
  not lose water before it is moulded.
- **Fill and compact the mould properly.** Place the concrete in the mould in
  layers, compact each layer with a tamping rod or a vibrator, and strike off
  level. Under-compacted cubes read low, which is a false failure that costs
  the site a great deal of argument.
- **Identify the cube so that it is traceable.** Mark the specimen with the
  date, the time, the pour reference, the element, the grade and the sample
  number, in a marking that survives wet curing. A cube that cannot be traced
  to a pour cannot support an acceptance decision.
- **Cure the specimen, not just the structure.** Standard curing is 27 ± 2 °C
  and 65 ± 5 % relative humidity for the curing period specified by IS 516.
  Specimens cured alongside the structure, under a tarpaulin in the sun, do not
  develop the same strength as the structure and the results are not
  comparable.

The frequency of sampling follows the volume of concrete placed, and the table
under Cl. 15.2.2 sets it: one sample for the first 5 m³, two for 6 to 15 m³,
three for 16 to 30 m³, four for 31 to 50 m³, and four plus one further sample
for every additional 50 m³ or part of it. Two things are commonly confused:
the *frequency of sampling* (how many samples per volume of concrete, Cl. 15.2.2)
and the *criteria of acceptance* (how the results are judged, Cl. 16.1 and
Table 11). Both must appear in the cube register.

What the register must carry, per sample:

| Field | Why it is needed |
|---|---|
| Sample number and cube number | Traceability to the test report |
| Date and time of casting | Fixes the age at test |
| Pour reference, element, location in the structure | The concrete the result speaks for |
| Grade of concrete | The specified characteristic strength the result is judged against |
| Mix identification, batch or truck number | The batch the sample came from |
| Volume of concrete represented | The consequence of accepting or rejecting the result |
| Date and age at test, and the result | The record itself |
| Reference to the test report | The document in the file |

The age at test is not a formality. Concrete gains strength with age, so a
28-day result and a 7-day result are different measurements; the specified
characteristic strength is a 28-day value, and a result tested at the wrong age
must not be compared against it.

## Lesson: Accepting the pour — the IS 456 criteria and what failure means

IS 456 Cl. 16 sets the criteria of acceptance for the compressive strength of
concrete. The concrete complies when both conditions of Cl. 16.1 are met — the
mean of the group and every individual result — and the numbers for both come
from Table 11:

1. **The mean of the group.** The mean of four non-overlapping consecutive
   test results is not less than the specified characteristic strength plus
   0.825 times the established standard deviation, rounded off to the nearest
   0.5 N/mm², or the specified characteristic strength plus 3 N/mm² for M15 and
   plus 4 N/mm² for M20 and above, whichever is greater. For M25, that is
   25 + 0.825σ or 29 N/mm², whichever governs.
2. **Every individual result.** No single test result below the specified
   characteristic strength minus 3 N/mm² for M15, or minus 4 N/mm² for M20 and
   above. For M25, no single result below 21 N/mm².

Where no standard deviation has been established, the values in IS 456 Table 8
may be assumed (Cl. 9.2.4.2), and the plant should be working towards the 30
test results that Cl. 9.2.4.1 asks for, to establish its own value. For a quantity of concrete up to 30 m³, where fewer than four
samples are taken, the mean of all the samples is not less than fck + 4 N/mm²,
and the requirement of the minimum individual test result is fck − 4 N/mm².

**The 1.65 belongs to the mix design, not to the acceptance test.** The number
that appears on every mix design sheet, fck + 1.65σ, is the *target mean
strength* the mix is proportioned to (IS 456 Cl. 9.2.2). It is
the design margin that keeps the acceptance criteria satisfied in ordinary
conditions. Anyone who finds 1.65σ written into a cube register has been handed
a mix design number where an acceptance number belonged.

**Earlier printings.** The acceptance criteria have been amended, and the
numbers that are still in circulation are the earlier ones: the original
IS 456:2000 gave a mean of fck + 1.65σ and an individual minimum of 0.85 fck,
and those figures persist in contracts, mix design templates and older
textbooks. The current Table 11 is the one above. A contract that names the
earlier criterion governs that contract, so read what the specification asks
for before applying either — and write on the register which form was applied.

Two consequences follow that every site engineer should be able to state without
hesitation:

- **A single low cube does not condemn the pour.** A result below the
  individual minimum is a fail for that sample and starts the enquiry, but the
  batch is judged as a group. Equally, a good mean does not rescue a sample
  that falls below the individual minimum — both conditions must hold.
- **The result is judged against the *grade*, not against the mix design.** A
  mix designed to M30 and delivered at M25 is a production failure, and the
  acceptance criteria for M25 apply. The mix design's target mean strength is
  not an acceptance criterion.

When the criteria are not met, IS 456 Cl. 16 does not end the argument; it
gives the direction: further testing, or an assessment of the structure, or
both. In practice the sequence is:

1. **Extend the testing.** Test the retained samples at 28 days and, if
   necessary, at 56 and 90 days. Concrete that is under-strength at 28 days
   because of early overloading or a curing lapse often reaches the specified
   strength later.
2. **Test the structure.** Non-destructive testing — rebound hammer, ultrasonic
   pulse velocity — calibrated against the cube results for the same concrete,
   to estimate the in-situ strength. NDT on its own decides nothing; it is read
   against the cubes.
3. **Engineer the assessment.** A structural engineer assesses the element in
   light of the actual strength achieved, considering the loads, the
   reinforcement, the span and the consequences. The assessment may conclude
   that the element is adequate, that it needs strengthening, or that it must
   be replaced.
4. **Record the decision and close the loop.** The NCR records the failure, the
   testing that followed, the engineer's assessment, the disposition and the
   evidence that the disposition was implemented.

The engineer's assessment is not a quality control decision — it is a
structural decision, and it belongs to a qualified engineer against the design
brief. The quality system's job is to make sure that assessment happens, is
recorded, and is not quietly skipped because the pour was busy.

## Chapter: When the work does not conform

# Chapter: When the work does not conform

## Lesson: Raising and closing a non-conformance report

A non-conformance report (NCR) is not a punishment and not a piece of
paperwork. It is the mechanism that lets a site deal with a problem that has
already happened, in a way that leaves an auditable trail and actually fixes
the cause.

The principle is simple: **the person who finds the non-conformance raises it,
and the person who can decide the disposition decides it.** Quality staff do not
decide whether a structure is acceptable; they make sure the decision is made,
by someone competent, and recorded.

The flow:

1. **Raise.** Whoever finds it — a QC technician, a site engineer, a
   third-party inspector, a formwork carpenter — raises the NCR immediately,
   with the location, the element, the date and time, and what was observed. A
   photograph is attached where it helps. An NCR raised late is an NCR that
   cannot be trusted.
2. **Contain.** The affected work is identified and, where the risk demands,
   stopped: the pour is held, the bay is barricaded, the material is quarantined.
   Containment is a decision, not a discussion.
3. **Assess.** The cause is determined — was it a material problem, a workmanship
   problem, a design ambiguity, a plant problem? This matters, because the
   corrective action must address the cause, not the symptom.
4. **Disposition.** A competent party decides: accept as-is (use as is),
   rework, repair, or reject. "Use as is" needs an engineer's or client's
   written justification; it is the disposition most often abused. Rework needs
   a method statement; repair needs a design; rejection means removal and
   replacement, with the cost recorded against the party at fault.
5. **Correct and prevent.** The corrective action repairs the specific instance.
   The preventive action addresses the cause so that it does not recur — a
   revised ITP row, a toolbox talk, a change to the pour sequence, a
   calibration or a supplier review. An NCR closed with only a repair, and no
   preventive action, is a closed loop that has learned nothing.
6. **Verify and close.** The corrective action is inspected and evidenced, the
   preventive action is implemented, and only then is the NCR closed with a
   date and a signature. Closure is a check, not a formality.
7. **Trend.** NCRs are counted by cause. A cause that keeps recurring is not a
   workmanship problem; it is a system problem, and the trend report is what
   makes that visible before the client finds it.

What makes an NCR report work in practice:

- **One NCR per cause per element**, not one NCR per element. Two defects with
  one cause are one NCR with two observations.
- **The disposition is written in the NCR**, in the words of the person who
  decided it, with the authority they held. "Approved by site engineer" is not
  enough; the name, the designation and the date are.
- **The closure note is evidence, not opinion.** "Chips repaired with polymer
  mortar on 12/06/2026, verified by cube test of the repair patch" is a closure;
  "repair completed" is not.
- **The preventive action is the part that gets skipped.** Insist on it. Every
  NCR reviewed for a cause is worth more than the NCR itself.

The status of an NCR should be visible on the site every day — open, in
progress, closed — because an NCR that sits open for months has already lost
its value.

## Lesson: The pre-pour checklist and the pour card

Two records do most of the work of preventing a non-conformance: the
**pre-pour checklist**, signed before the concrete arrives, and the **pour
card**, running for the duration of the pour. They bracket the pour, and
between them they capture the condition of the formwork, the reinforcement and
the concrete at the moment it matters.

**The pre-pour checklist** is a hold-point record. It is signed by the person
who releases the pour, and it covers the state of the work immediately before
concrete is placed:

- Formwork: erected to the drawings, dimensioned, aligned, adequately
  supported and braced, clean inside, free of debris, and with formwork oil
  applied.
- Reinforcement: bar sizes and spacing as drawn, laps and anchorage as drawn,
  cover spacers at the specified spacing, chairs not sitting on the formwork
  soffit, reinforcement clean of rust scale and laitance, and the starter bars
  in place.
- Embeds and openings: cast-in items and sleeves positioned, electrical
  conduits clear of the reinforcement, no conflicts with the reinforcement
  spacing.
- Access and safety: a safe route and working platform for the crew, lighting,
  vibrators and standby power, pumps and backup arranged.
- Weather: no rain expected during placement and the initial curing period, or
  the protection in place; ambient temperature within the range the mix design
  assumes.

**The pour card** records what actually happened, from the first truck to the
finish:

- Pour start and finish times, the element and the volume placed, and the
  number of batches or trucks.
- Delivery tickets, with their slump at the point of discharge and the batch
  times, checked against the permissible time limit for the mix.
- Concrete temperature, and any addition of water on site — with the name of
  the person who authorised it. Unauthorised water on site is the single most
  common cause of a low 28-day result that no one can explain afterwards.
- The rate of placement and the height of the lift, and the arrangement of the
  vibrator.
- Cube identification numbers drawn from the batch at the time of sampling.
- Curing arrangements confirmed and the time curing started.

Together with the reinforcement inspection record, these three documents answer
every question that is asked at handover, and answer it with a date and a
signature rather than with recollection.

Two habits make the difference. First, the checklist is filled in **at the
formwork**, with the formwork and reinforcement visible, not at the site
office from memory. Second, the release is signed **before** the first truck
arrives, not while the pump is waiting — because a checklist signed under
pressure is a checklist signed wrong.

The pour card is closed at the end of the pour, not at the end of the day, and
it is countersigned by the person who took the samples. A record closed while
the events are still fresh is a record; a record reconstructed a week later is a
guess.

