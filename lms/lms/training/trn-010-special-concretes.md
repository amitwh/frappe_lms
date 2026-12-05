programme: TRN-010
title: Special Concretes (SCC, HPC, UHPC)
hours: 10
domain: Mix Design & Concrete Technology
tags: SCC, HPC, UHPC, Mix Design, Testing
short_introduction: Formulation principles, admixture selection and lab verification of high-performance mixes.
---

Three concretes are usually grouped together as "special", and they are grouped
together for a bad reason: because they are all difficult. Self-compacting concrete,
high-performance concrete and ultra-high-performance concrete are difficult in three
different ways, and confusing them produces a mix that satisfies one of them and fails
the other two. SCC fails because there is too little paste. HPC fails because there is
not enough water to place it. UHPC fails because the fibre reinforcement and the
admixture regime have to be designed together or neither works.

This programme separates the three, and for each one answers the same four questions:
what property is actually being bought, what does the test for it measure, what does
the formulation have to achieve to pass that test, and what has to be demonstrated in
the laboratory before the mix is released for production.

The governing documents are Indian where they exist and are named: IS 10262:2019 for
the mix proportioning of ordinary, standard and high-strength concrete and for the
self-compacting concrete worked example; IS 456:2000 for the durability limits and
the curing requirements; IS 1199 for the sampling and the fresh-concrete tests; IS
516 (Part 1) for the hardened-concrete tests; IS 9103 for the admixtures; IS 383 for
the aggregates; and EFNARC's 2005 guidelines for self-compacting concrete, which
IS 10262:2019 and IS 1199 (Part 6) both lean on. Where no Indian Standard exists —
and for ultra-high-performance concrete there is none — that is said plainly, and
the mix is specified by performance.

The programme is written for mix designers and for the QC engineers who are handed a
special mix to verify. Ten hours, three chapters, seven lessons.

# Chapter: Self-compacting concrete

## Lesson: Why the slump test fails, and the four tests that replace it

The slump test measures one thing: how much a cone of concrete sags under its own
weight when the cone is lifted. That is a workable measure for a concrete that is
placed and compacted in the conventional way. For self-compacting concrete it is worse
than useless, because it penalises the very property the mix is designed to have. An
SCC mix that spreads to 800 mm in a slump cone has "failed" the slump test while
having done exactly what it was designed to do.

IS 10262:2019 Cl. 7.2 makes the point structurally. A mix can only be classified as
self-compacting concrete if the requirements for **all** of four characteristics are
fulfilled: filling ability (flowability), passing ability, segregation resistance and
viscosity. The tests are to be carried out as per **IS 1199 (Part 6)**. There is no
single test and there is no single number; a mix is judged on four.

What each test actually proves, and what it does not:

| Test | What it measures | What it proves | What it does not prove |
|---|---|---|---|
| Slump-flow and T500 | Total spread, and the time to reach 500 mm spread | Filling ability unconfined; T500 also measures the rate of flow and hence the viscosity | Passing through congested reinforcement |
| V-funnel | Efflux time of 12 litres of concrete | Viscosity; a cohesive mix flows at a predictable rate | Whether the mix fills a corner |
| L-box | Ratio h2/h1 of the concrete height after it has flowed past rebars | Passing ability through a narrow, obstructed gap | Segregation resistance; it can pass and still bleed |
| J-ring | Step height and total flow around a ring of rebars | Passing ability, and the tendency to segregate around reinforcement | It has no specification classes: EFNARC records that further development was needed before classes could be assigned |
| Sieve segregation | Percentage of laitance passing a sieve after the mix has stood | Segregation resistance in a static column | Passing ability; it says nothing about flow through gaps |

The slump-flow test itself is worth describing, because the numbers only mean
something if the geometry is understood. The apparatus is a cone as used for the
EN 12350-2 slump test on a baseplate at least 900 mm by 900 mm, with circles of
200 mm and 500 mm diameter scribed on it. The cone is lifted and the time until the
concrete has flowed to a diameter of 500 mm is measured — that is **T500**. The largest
diameter of the spread and the diameter at right angles to it are then measured, and
the **mean of the two is the slump-flow**. The test is not suitable where the
maximum size of the aggregate exceeds 40 mm.

EFNARC expresses the result as classes. Slump-flow classes (Table A.1) are SF1 at
550 to 650 mm, SF2 at 660 to 750 mm and SF3 at 760 to 850 mm. Viscosity classes
(Table A.2) are VS1/VF1 with a T500 of 2 s or less and a V-funnel time of 8 s or
less, and VS2/VF2 with a T500 above 2 s and a V-funnel time of 9 to 25 s. Passing
ability classes (Table A.3) are PA1 at a passing ratio of 0.80 or more with two
rebars and PA2 at 0.80 or more with three rebars; the L-box uses 12 mm smooth bars
with a 59 mm gap for the two-bar test and a 41 mm gap for the three-bar test.
Segregation resistance classes (Table A.4) are SR1 at 20 % or less and SR2 at 15 % or
less of laitance through the sieve.

The class values are design targets. The **conformity criteria** for production are
wider, and they are what the plant is judged against: SF1 not less than 520 mm and
not more than 700 mm, SF2 not less than 640 mm and not more than 800 mm, SF3 not less
than 740 mm and not more than 900 mm; a slump-flow specified as a target value within
± 80 mm of it. V-funnel class VF1 at 10 s or less and VF2 between 7 s and 27 s, and
a target value within ± 3 s. L-box class PA1 and PA2 both at 0.75 or more. Sieve
segregation SR1 at 23 % or less and SR2 at 18 % or less. The gap between the design
class and the conformity band is not slack — it is the acknowledged scatter of the
test itself, and it is why a mix designed to SF2 must be aimed at the middle of SF2,
not at its lower edge.

Which class fits which job is settled in IS 10262:2019 Cl. 7.2.1. **SF1** is for
unreinforced or lightly reinforced structures cast from the top with free displacement
from the delivery point, for casting by pump injection such as tunnel linings, and for
sections small enough to prevent long horizontal flow such as piles. **SF2** is
suitable for normal applications, walls and columns. **SF3** is for vertical
applications in heavily reinforced structures and complex shapes; it often gives a
better surface finish than SF2, but segregation resistance is more difficult to
control, and SF3 is typically produced with a nominal maximum aggregate size below
16 mm. The choice is therefore not a preference: SF3 in a congested column is what
makes the mix pass the reinforcement, and SF3 in a lift where the mix has to travel
three metres horizontally is a segregation problem waiting to happen.

## Lesson: Formulating an SCC mix — paste, powder and the water/powder ratio

SCC is not concrete with more admixture in it. It is concrete with a **continuous
paste phase** that is just fluid enough to lubricate the aggregate particles and
just viscous enough not to let them separate. The formulation is a balance between
three quantities: the volume of paste, the volume of powder (the particles fine
enough to behave as part of the paste), and the amount of water in that paste.

**Powder content and the water/powder ratio.** The powder is the cement, the mineral
admixture, and the fraction of the fine aggregate passing the 0.125 mm sieve. The
ratio that governs the flow is the ratio of the **volume** of water to the **volume**
of powder, not the mass ratio, because it is the volume of paste that fills the voids
between the aggregate.

IS 10262:2019 Annex E, in its worked self-compacting concrete example, computes it
this way:

```
  volume of powder = OPC volume + fly ash volume + fine aggregate < 0.125 mm volume
                    = 287/3150 + 155/2200 + 78/2650
                    = 0.0911 + 0.0705 + 0.0294
                    = 0.191 m³

  water/powder by volume = 0.190 / 0.191 = 0.99
```

The code states the rule directly under that calculation: the water-to-powder ratio is
expected to be between **0.85 and 1.10**. If the ratio is found to be less than 0.85,
the fine aggregate content shall be reduced to increase the ratio; if it is more than
1.1, the fine aggregate content shall be increased to decrease the ratio. In either
case all the values shall be recalculated. This is the adjustment that is done first
and most often, because it is the one that moves the paste volume without moving
anything else.

**The trial mix from IS 10262:2019 Annex E.** The code's own worked SCC design is
worth studying, because it shows a real mix rather than a recipe. The stipulations:
grade M30; OPC 43 Grade to IS 269; 20 mm nominal maximum size; **severe exposure for
reinforced concrete** per Table 3 and Table 5 of IS 456; slump-flow class SF3; L-box
passing ratio h2/h1 = 0.9; V-funnel class V1 (flow time 8 s); sieve segregation SR1
(15 %); degree of site control good; crushed angular aggregate; maximum OPC content
450 kg/m³; a normal PCE-type superplasticiser and a viscosity-modifying agent; and
fly ash conforming to IS 3812 (Part 1). The materials: cement specific gravity 3.15,
coarse aggregate SSD 2.74 with 0.5 % absorption, fine aggregate SSD 2.65 with 1.0 %
absorption, admixture specific gravity 1.08.

The resulting trial mix is:

```
  Cement (OPC 43)                       287 kg/m³
  Fly ash                               155 kg/m³
  Water (net mixing)                    190 kg/m³
  Fine aggregate (SSD)                  975 kg/m³
  Coarse aggregate (SSD)                737 kg/m³
  Chemical admixture                  2.65 kg/m³
  ---------------------------------------------------
  free w/cm                            0.43
  powder content                       520 kg/m³
  water/powder ratio by volume         0.99
```

Two checks on that mix are worth making explicitly. The durability check: for severe
exposure in reinforced concrete, IS 456 Table 5 allows a maximum w/c of 0.45 and a
minimum cement content of 320 kg/m³; the mix has a w/cm of 0.43 and a cementitious
content of 442 kg/m³, so it complies on both counts. And the coarse aggregate volume
is computed from what is left, not chosen: with the entrapped air, water, cement,
fly ash, admixture and fine aggregate all subtracted from the unit volume, the coarse
aggregate occupies 0.269 m³ and weighs 737 kg/m³.

Note what the mix does **not** contain: no excess cement. The strength comes from the
OPC plus the fly ash at a controlled water-cementitious ratio, and the flow comes from
the paste and the superplasticiser, not from the cement content.

**The fine aggregate ratio.** The proportion of fine aggregate in the total aggregate
is the second lever, and it is the one that is easiest to get wrong. Too little fine
aggregate and the paste has to coat more coarse aggregate surface, so the mix runs
short of paste and blocks at the reinforcement. Too much and the mix becomes sticky,
the water demand rises, and the paste becomes the thing that segregates. The
IS 10262:2019 Annex E mix uses 975 kg/m³ of fine aggregate against 737 kg/m³ of
coarse aggregate — a fine-to-coarse ratio above 1.3, far above the 0.4 to 0.5 of a
conventional structural mix, and the reason is that roughly a third of the fine
aggregate is powder and is counted twice.

EFNARC makes the same point from the other end. It records that there is **no standard
method for SCC mix design**, and that many academic institutions, admixture, ready-mixed,
precast and contracting companies have developed their own methods. The common
approaches are to use volume as the key parameter, because of the need to overfill the
voids between the aggregate particles; to fit the available constituents to an
optimised grading envelope; or to evaluate and optimise the flow and stability of the
paste first, then the mortar fraction, and only then add the coarse aggregate and test
the whole mix. The last of those is the soundest discipline for anyone learning this:
a paste that does not flow will not be rescued by mortar, and mortar that does not flow
will not be rescued by aggregate.

## Lesson: SCC trials, and why over-dosing the superplasticiser stops helping

IS 10262:2019 Annex E, at the end of the worked SCC example, sets out what to do when
the first trial does not perform. The initial mix is redesigned, and depending on the
apparent problem:

- Adjust the cement/powder ratio and the water/powder ratio, and test the flow and
  other properties of the paste.
- Try higher doses of fly ash and/or different types of admixtures, if available.
- Adjust the proportions of the fine aggregate and the dosage of superplasticiser.
- Consider using a viscosity-modifying agent to reduce the sensitivity of the mix.
- Adjust the proportion or the grading of the coarse aggregate.

Then: two more trials having a variation of ± 10 % of the water-cement ratio shall be
carried out, and a graph between the three water-cement ratios and their corresponding
strengths shall be plotted to work out the mix proportions for the given target
strength for field trials — **however, the durability requirement shall be met**.

In the worked example the trials showed the mix needed a small dose of a
viscosity-modifying agent, 0.2 % by weight of the cementitious materials, to improve
the sensitivity of the mix, that is, the cohesiveness of the mix.

**The saturation point.** The trap in SCC is the superplasticiser dose. Superplasticisers
are PCE-type polymers that disperse cement grains electrostatically and sterically, and
they do so by adsorbing on the grain surfaces. Beyond a certain dose the surfaces of
the cement particles are already saturated with polymer, and further polymer in the
water does not disperse more cement — it stays in solution. The mix gets more fluid
for a while and then stops responding.

The consequences of dosing past that point are specific and all of them are bad:

- **Segregation.** The extra admixture stays in the water phase, and the water phase
  becomes less viscous, so the coarse aggregate settles.
- **Bleeding.** A more fluid continuous phase releases water more readily.
- **Set retardation.** Excess polymer in solution delays hydration.
- **Cost, for no gain.** The most expensive part of the mix is dosed by mass and
  delivers nothing.

The practical rule is that the superplasticiser dose must be **established by trial
for the specific cement and the specific powder combination**, not carried over from a
previous mix. Cement brands differ in their sulphate and C3A content, and the same
dose that saturates one cement will not saturate another. The dose is found by making
a ladder — for example the same mix at 0.5 %, 0.75 %, 1.0 %, 1.5 % and 2.0 % — and
plotting the slump-flow and the T500 against the dose. The dose selected is the one at
which the response begins to flatten. Adding more beyond that point is money spent to
make the mix worse.

**Robustness.** The second rule is that an SCC mix must be validated at the edges,
not at the mean. EFNARC is direct about this: the robustness of the mix matters more
than the mean values, and trial batches are made at plus and minus the moisture
variation. A mix that passes every test at the mean moisture and fails at the wet
edge has not been designed; it has been lucky. For a concrete that must be
self-compacting, the wet edge is the dangerous one — more free moisture in the sand
means more water in the paste, a higher water/powder ratio, and segregation.

**What the trial must record.** For each trial: the slump-flow and the T500; the
V-funnel time; the L-box passing ratio; the sieve segregation percentage; the
compressive strength at 7 and 28 days; and the free water-cementitious ratio actually
achieved, so that the strength-versus-w/cm relationship can be plotted. And the
observation, which is not a test but is not optional: the mix must be watched for
segregation, bleeding, and the surface finish. A mix that segregates will look
perfect in the slump-flow test.

Finally, the acceptance discipline that keeps SCC out of trouble: the mix is specified
by **class**, not by a single number, and the conformity criteria of EFNARC Table A.6
are wider than the class values. Specify SF2 and the plant must produce between 640 mm
and 800 mm. Design to the middle of the class, because the class is what the concrete
is bought against.

# Chapter: High-performance concrete

## Lesson: What HPC is — the strength and durability targets

High-performance concrete is not defined by a single number, and a designer who
treats it as "very strong concrete" will get a mix that is strong, brittle and prone
to cracking. The useful definition is that HPC achieves **durability and performance
characteristics beyond those of conventional concrete, by a combination of
well-graded aggregates, a low water-cementitious materials ratio, and the use of
supplementary cementitious materials and superplasticisers**.

Three things distinguish it from ordinary structural concrete.

**The water-cementitious ratio is the whole story.** IS 10262:2019 Section 3 covers
high-strength concrete of grade M65 and above, and it says so in terms: high strength
concrete mixes usually have a low water-cementitious materials ratio, and these low
w/cm ratios are generally only attainable with high-range water-reducing admixtures.
It goes further: **PCE-type (polycarboxylate ether based) superplasticisers which
reduce water content by 30 per cent or above at appropriate dosages may be used.**

**The aggregates are chosen for the microstructure, not the price.** IS 10262:2019
Cl. 6.1.4 notes that for high-strength concrete a fine aggregate of coarser size is
preferred, Zone I or Zone II, because of the availability of high fines content from
the cementitious materials.

**The target strength drives a separate w/cm table.** For grades above M60, the
w/cm is taken from Table 8 of the code rather than from Fig. 1:

| Target strength at 28 days, N/mm² | w/cm at 10 mm NMSA | 12.5 mm | 20 mm |
|---|---|---|---|
| 70 | 0.36 | 0.35 | 0.33 |
| 75 | 0.34 | 0.33 | 0.31 |
| 80 | 0.32 | 0.31 | 0.29 |
| 85 | 0.30 | 0.29 | 0.27 |
| 90 | 0.28 | 0.27 | 0.26 |
| 100 | 0.26 | 0.25 | 0.24 |

The note to that table is important: the recommended w/cm are for 28-day cement
strength of 53 MPa and above; for cement of other strength values, suitable
adjustments may be made by reducing the w/cm.

The water content for high-strength concrete is separately capped. Table 7 of
IS 10262:2019 gives the maximum water content per cubic metre for nominal maximum
sizes of 10.0 mm, 12.5 mm and 20.0 mm as **200 kg, 195 kg and 186 kg** respectively.

And the coarse aggregate proportion for high-strength concrete is anchored at a
different ratio. Table 10 of the code gives the volume of coarse aggregate per unit
volume of total aggregate for a w/cm of **0.30**, which is why the high-strength
figures are larger than the ordinary ones — for 20 mm aggregate, 0.68 for Zone III
sand, 0.66 for Zone II and 0.64 for Zone I, against 0.64, 0.62 and 0.60 at w/c 0.50 in
Table 5.

**The durability constraint does not relax.** This is the mistake that high-strength
design invites. A 90 MPa mix designed to w/cm 0.28 sounds over-engineered for
durability, and it is — until the structure is in a chloride-laden marine
environment, where the IS 456 Table 5 limit for very severe exposure in reinforced
concrete (0.40) and for extreme exposure (0.35) becomes the constraint, and where the
cement content floor of 340 or 360 kg/m³ has to be checked against the reduced
cement that a low w/cm implies. Note the interaction: as the w/cm falls, the cement
content falls with it for a given water content, and the IS 456 Table 5 minimum
cement content then has to be met by adding cementitious material or by accepting a
lower w/cm than the table requires. Both routes have consequences, and the design has
to be explicit about which one it takes.

## Lesson: Low w/cm without collapse — fines, silica fume and the shrinkage that follows

A low w/cm concrete has almost no free water in it. That is what gives it strength
and impermeability, and it is also what makes it impossible to place without help.
The formulation problem of HPC is to get the water down and the workability back.

**The superplasticiser is not optional.** IS 10262:2019 Cl. 6.1.4 is explicit that
these low w/cm ratios are generally only attainable with high-range water-reducing
admixtures, and the ordinary water-reducing admixtures of the IS 9103 range — the ones
that give 5 to 10 % water reduction — cannot get there. PCE-type superplasticisers
reducing water by 30 per cent or above are the tool.

**The mineral admixture does two jobs.** IS 10262:2019 Table 9 gives the recommended
dosages for high-strength mixes, as a percentage by mass of the total cementitious
materials: fly ash 15 to 30 %, GGBS 25 to 50 %, metakaoline 5 to 15 %, and silica
fume 5 to 10 %.

Silica fume is the one that gets specified by name in most HPC mixes, and it is
governed by IS 12894:2009. It is a very fine pozzolan with a specific gravity of
roughly 2.1 to 2.2, against 3.15 for OPC. That difference has three consequences
that must be carried through the calculation:

- **Volume.** A kilogram of silica fume occupies about a third more volume than a
  kilogram of OPC. Substituting silica fume changes the paste volume materially, so
  the aggregate volumes must be recalculated — this is not a rounding effect.
- **Water demand.** The enormous surface area of the particles raises the water
  demand of the mix, and the demand rises faster than the volume saving. The
  admixture has to be re-dosed and the w/cm re-established.
- **Pozzolanic reaction.** The silica fume reacts with calcium hydroxide, which
  refines the pore structure and is the reason it is used. It also consumes
  alkalies, which is why the alkali-silica-reaction risk of IS 456 Cl. 8.2.4.2 has
  to be considered against the same mix.

The sequence for adding silica fume to an HPC mix is therefore: substitute it in the
cementitious content, recalculate the absolute volumes with the correct specific
gravity, re-establish the w/cm, re-dose the superplasticiser against the new paste,
and re-trial. Every one of those steps is in the code; none of them can be skipped
because the numbers look small.

**The shrinkage that follows.** This is the consequence that is designed around
rather than discovered afterwards, and IS 456 gives the reasoning. Cl. 13.5 states
that the prevention of moisture loss from the concrete is particularly important if
the water-cement ratio is low, if the cement has a high rate of strength development,
if the cement contains granulated blast furnace slag or pulverised fuel fly ash. A
low-w/cm HPC mix satisfies all three conditions at once.

The shrinkage risk is acknowledged in IS 456 Cl. 8.2.4.2, which permits a cement
content above 450 kg/m³ only where special consideration has been given in design to
the increased risk of cracking due to drying shrinkage in thin sections and to early
thermal cracking. A high-strength mix is close to that ceiling by construction, so
the consideration is not optional.

**The curing requirement.** IS 456 Cl. 13.5.1 requires exposed surfaces of concrete to
be kept continuously in a damp or wet condition, by ponding or by covering with
sacking, canvas, hessian or similar materials kept constantly wet, for at least seven
days from the date of placing in the case of ordinary Portland cement, and at least
**10 days** where mineral admixtures or blended cements are used. The period of curing
shall not be less than **10 days** for concrete exposed to dry and hot weather
conditions. Where mineral admixtures or blended cements are used, it is recommended
that the above minimum periods may be extended to 14 days.

For an HPC mix — low w/cm, high cementitious content, a binder that usually contains
a mineral admixture — the practical reading is 14 days of moist curing, with the
protection installed the moment the surface will take it. The clause is written for
ordinary concrete; a mix at w/cm 0.30 does not have the reserve of internal water
that an ordinary mix has.

The other half of the answer is joint design, not mix design. A high-strength,
low-shrinkage-risk concrete in a long continuous pour has nowhere to go as it
contracts, and the restraint it meets is the reinforcement. A designer who specifies
HPC without an early-age crack-control strategy has moved the problem from the mix to
the structure.

# Chapter: UHPC and laboratory verification

## Lesson: UHPC — strength, fibre reinforcement and the curing regime

**Be clear about the regulatory position first.** There is no Indian Standard for
ultra-high-performance concrete. IS 10262:2019 covers ordinary and standard grades
in Section 2, high-strength grades of M65 and above in Section 3, self-compacting
concrete in Section 4 and mass concrete in Section 5 — and UHPC is not among them.
Any Indian project that requires UHPC must therefore specify it **by performance**,
and the supplier must demonstrate that performance in an accredited laboratory before
the mix is accepted. The engineer who writes "supply UHPC" into a specification has
written an unenforceable requirement.

**The performance envelope.** UHPC is characterised by three things together, and
the specification must state all three:

- **Compressive strength.** Characteristic values in the region of 120 to 150 MPa for
  the cube, developed with a matrix of considerably higher strength than the values
  usually quoted for ordinary high-strength concrete.
- **Direct tensile strength.** In the region of 5 to 8 MPa. This is the property that
  makes UHPC structurally different from high-strength concrete, and it is a property
  of the matrix plus the fibres; the matrix alone delivers a tensile strength of a
  few MPa.
- **Fibre reinforcement.** Steel fibres are the norm, at dosages commonly between
  1.0 and 2.0 per cent by volume of the concrete, with lengths and diameters chosen
  so that the fibres bridge the cracks that form. Polypropylene micro-fibres are
  sometimes used in addition, for the control of plastic shrinkage cracking rather
  than for strength.

**The admixture regime.** A UHPC mix is a superplasticiser mix, and the PCE dose is
higher than for ordinary HPC: typically 1.5 to 3 per cent by mass of cement, with
silica fume at 10 to 15 per cent of the cementitious content against the 5 to 10 per
cent of the IS 10262:2019 Table 9 range for high-strength mixes. The reason is
friction: the steel fibres and the very fine powder both increase the shear stress
in the mix, and the water must be reduced far below what an ordinary mix would use.
IS 10262:2019 Cl. 6.1.4 remains the governing statement of principle — these low
w/cm ratios are only attainable with high-range water-reducing admixtures.

**The curing regime.** UHPC is, in practice, a heat-cured material, and the curing is
part of the specification rather than a site instruction. The standard route is
ambient curing for the initial period to develop sufficient strength to move the
specimens, followed by heat curing at elevated temperature — commonly in the range of
80 to 90 °C for a period of 36 to 48 hours. Heat curing accelerates the pozzolanic
reaction of the silica fume and reduces the autogenous shrinkage that a mix with so
little free water would otherwise suffer. Ambient-cured UHPC is possible with
appropriate admixtures and shrinkage-compensating measures, but it must be
demonstrated in the trial, not assumed.

Two honest statements that belong in any UHPC specification. First, **there is no
Indian Standard test method for the direct tensile strength of UHPC**; the test
method must be named in the specification, and the results are only comparable if the
same method was used. Second, the compressive strength test is IS 516 (Part 1), and
the specimen geometry and conditioning must be stated because the cube result of a
heat-cured UHPC mix is not the same quantity as the cube result of an ambient-cured
one.

The practical failure mode in UHPC is not that the mix is weak. It is that the mix
works in the laboratory and not in the structure — because the structure was poured
with a different aggregate moisture, a different fibre batching rate, a different
admixture temperature, or a curing regime that was shortened on site. UHPC has almost
no tolerance for that, which is why the discipline in the next lesson is not
negotiable.

## Lesson: The verification matrix — specimens, ages, acceptance values and the trial-batch discipline

Before a special mix is released for production, it must be verified in the
laboratory against a matrix that is agreed in advance. The matrix has four parts: the
tests, the specimens, the ages, and the acceptance values. Every one of them must be
settled before the first trial batch is cast, because a test matrix written after the
results are in is a description, not a verification.

**Fresh-property tests.** For SCC, the four tests of IS 10262:2019 Cl. 7.2, carried
out as per IS 1199 (Part 6): slump-flow and T500, V-funnel, L-box, and sieve
segregation. For HPC and UHPC, the fresh properties are the slump, the density, the
temperature and the air content, all under IS 1199, because there is no reason to
suppose that the conventional tests are not applicable to a mix that behaves
conventionally in the fresh state.

**The testing matrix.** A workable version, and the sort of thing that should be
attached to a mix approval request:

| Mix type | Fresh tests | Hardened tests | Ages | Acceptance values |
|---|---|---|---|---|
| SCC | Slump-flow and T500; V-funnel; L-box; sieve segregation | Compressive strength (IS 516 Part 1) | 7 and 28 days; 56 days where SCMs are used | EFNARC class values for design; EFNARC Table A.6 conformity bands for acceptance; IS 456 Cl. 16.1 for strength |
| HPC | Slump, density, temperature, air content | Compressive strength (IS 516 Part 1) | 7, 28 and 56 days | Specified characteristic strength and the IS 456 Cl. 16.1 criteria; w/cm from the design, verified by calculation from the batch record |
| UHPC | Slump or flow, density, temperature | Compressive strength (IS 516 Part 1); direct tensile strength by a named method; flexural strength | Specified by the specification; usually 28 days, plus the age corresponding to the heat-curing cycle | Specified performance values; the w/cm and fibre dosage verified against the design |

**The specimens.** IS 1199 governs the sampling and the preparation of specimens, and
IS 516 (Part 1) the testing of the hardened concrete. For a special mix the
specification should state the specimen size as well as the test, because for UHPC the
specimen size and the conditioning regime change the reported strength.

**The acceptance values are not the design values.** This is the point that most often
goes wrong. The design value is the target; the acceptance value is the conformity
band, and for EFNARC the conformity band is deliberately wider — SF2 between 640 mm
and 800 mm against a class of 660 to 750 mm. A mix that is designed at the edge of a
class and then judged against the conformity band will fail for reasons that have
nothing to do with the quality of the concrete.

**The trial-batch discipline.** Four rules, and they are the difference between a
verified special mix and a hopeful one.

1. **The trial batch is made with the production materials and the production
   equipment.** The cement brand, the aggregate source, the admixture product, the
   fibre batch and the mixing plant are the ones that will be used. IS 10262:2019
   Cl. 5.8 makes the same point for ordinary concrete: the concrete for field trials
   shall be produced by methods of actual concrete production.
2. **The trial batch is a full-scale batch.** A pan mixer in the laboratory does not
   reproduce the shear of a plant mixer, the fibre dispersion of a production batch, or
   the temperature of a delivered load.
3. **The trial batch is placed, cured and tested as the structure will be.** A UHPC
   trial that is not heat-cured proves nothing about a UHPC element that will be.
4. **The trial is repeated at the edge of the material condition.** For SCC this means
   the wet edge of the aggregate moisture; for all three mixes it means the batch that
   is made with the least favourable combination of material condition and plant
   setting that the production environment allows.

**The release.** A special mix is released for production when the trial results
satisfy the matrix, the mix design report of IS 10262 Cl. 5.8.1 has been completed
with the trial details in it, the admixture and fibre records are attached, and the
acceptance values have been written into the purchase specification so that the plant
and the site are both judged against the same numbers. Without that last step the
laboratory has verified something that nobody on site is measuring.

Two closing rules for anyone who receives a special mix. **Never accept water at the
truck** to bring an SCC or UHPC mix back to workability — for SCC it destroys the
viscosity balance the mix depends on, and for UHPC it destroys the w/cm that is the
entire specification; the IS 4926 Cl. 10.2.1.6 prohibition applies with more force to
these mixes, not less. And **never substitute a material**. A different sand, a
different admixture batch or a different fibre reel changes the mix, and the
verification that was done applies to the mix that was verified and to nothing else.
