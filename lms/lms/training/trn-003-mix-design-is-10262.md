programme: TRN-003
title: Mix Design (IS 10262 in Detail)
hours: 16
domain: Mix Design & Concrete Technology
tags: Mix Design, IS 10262, Trial Mixes, Durability
short_introduction: Step-by-step mix proportioning with lab + plant validation, on at least two design problems.
---

A concrete mix is not a recipe that is invented. It is the resolution of two competing
demands: enough cement to make the concrete strong enough to carry the loads, and
enough water to make it workable enough to place and compact. IS 10262:2019 gives the
sequence that resolves them, and this programme works through that sequence as the
calculation is actually performed — every step, every number, and the checks that decide
which number governs.

Two full design problems run end to end through the programme. The first is an ordinary
structural mix: M30, OPC, 20 mm aggregate, mild exposure, where strength governs every
decision. The second is M25 for severe exposure, where the durability limit on the
water-cement ratio is the number that decides the mix, and where the water the plant
adds by mistake would quietly destroy the design. Both problems are finished at the
trial mix and carried into the plant, because a mix design that stops at the spreadsheet
has not been done.

The programme is written for mix designers and for the engineers who check their work.
Every technical statement carries the standard and, where the clause is certain, the
clause number, so a participant can go back to the source rather than take the trainer's
word for it.

# Chapter: The basis of proportioning

## Lesson: Strength, water-cement ratio and the two limits that govern

Concrete gets its strength from the hydration of cement, and the hydration is governed
by how much water the cement is given. That is the whole of the strength story: for a
given cement, aggregate and curing regime, the compressive strength at 28 days is a
function of the free water-cement ratio. IS 10262:2019 Cl. 5.1 puts it plainly — the
relationship between strength and free water-cement ratio should preferably be
established for the materials actually to be used, and where that data does not exist,
the preliminary free w/c is read from Fig. 1 of the code for the expected 28-day
strength of the cement.

There are therefore **two limits** on the water-cement ratio of any mix, and they
pull in opposite directions.

The first is the **strength limit**. Below a certain w/c the concrete will not reach
the grade; above it, it will. Fig. 1 of IS 10262:2019 turns that into a number.

The second is the **durability limit**. IS 456:2000 Table 5 fixes the maximum free
water-cement ratio and the minimum cement content for each exposure condition, and
those limits exist because the same pore structure that governs strength also governs
how fast water, chloride and carbon dioxide enter the concrete.

IS 10262:2019 Cl. 5.1.1 closes the argument in one sentence: the w/c selected for
strength shall be checked against the limiting water-cement ratio for durability and
**the lower of the two values adopted**. A mix designer who applies the strength number
and forgets the durability check has produced a mix that is fine in the lab and fails in
service.

For 20 mm nominal maximum size aggregate, IS 456 Table 5 gives the reinforced-concrete
values that matter most:

| Exposure condition | Maximum free w/c (reinforced) | Minimum cement content, kg/m³ (reinforced) |
|---|---|---|
| Mild | 0.55 | 300 |
| Moderate | 0.50 | 300 |
| Severe | 0.45 | 320 |
| Very severe | 0.40 | 340 |
| Extreme | 0.35 | 360 |

The minimum cement contents in Table 5 are for 20 mm nominal maximum size aggregate.
IS 456 Table 6 adjusts them for other sizes: add 40 kg/m³ for 10 mm aggregate and deduct
30 kg/m³ for 40 mm aggregate. The maximum water-cement ratios in Table 5 are not
adjusted with size.

Two words in that table carry most of the difficulty. **Free** water-cement ratio is
not the same as total w/c: it is the ratio of the mass of free water — the water that
is available to react and to leave the mix, excluding water held inside the aggregate
pores — to the mass of cement. And **cement content** is a floor, not a target: it
exists because a very lean mix, however low its w/c, may not have enough paste to
surround the aggregate, to protect the reinforcement, or to bind the two together.

Note also IS 456 Cl. 8.2.4.2: cement content not including fly ash and GGBS in excess
of 450 kg/m³ should not be used unless special consideration has been given in design
to the increased risk of cracking due to drying shrinkage in thin sections, to early
thermal cracking, and to the risk of damage due to alkali-silica reactions. This is the
ceiling that a plain-OPC design runs into, and it is why an admixture appears in most
economical mixes.

The practical consequence of the whole table is this: **at the plant, the water is the
danger, not the cement.** A design at w/c 0.45 for severe exposure sits exactly on the
durability limit. On the mix designed in Problem B below — 345 kg/m³ of cement and
154 kg/m³ of water — ten litres of unplanned water in a 1 m³ batch moves the effective
w/c to 0.475, and thirty litres moves it to 0.533. Both are out of compliance with
IS 456 Table 5, and neither is visible in the concrete. It is detected by controlling
the batch weights — and that is the subject of the last chapter.

## Lesson: Target mean strength and the standard deviation behind it

The mix is proportioned for a **target mean strength** f'ck that is higher than the
specified characteristic strength fck, because not every batch will reach fck — only
95 % of them are expected to. IS 10262:2019 Cl. 4.2 gives the relationship:

```
f'ck = fck + 1.65 S      or      f'ck = fck + X      — whichever is higher

f'ck  target mean compressive strength at 28 days, N/mm²
fck  specified characteristic compressive strength at 28 days, N/mm²
S    standard deviation of the results for that grade, N/mm²
X    factor based on the grade of concrete, IS 10262:2019 Table 1
```

The 1.65 is the normal deviate for the 5 % fractile: it is the multiplier that makes
the target mean sit far enough above fck that only one batch in twenty is likely to
fall short. The X factor is a floor on the margin, so that a very well-controlled site
cannot design a mix with a target mean barely above the characteristic strength.

Table 1 of IS 10262:2019 gives X by grade: 5.0 for M10 and M15, 5.5 for M20 and M25,
6.5 for M30 to M60, and 8.0 for M65 and above.

Table 2 gives the assumed standard deviation S: 3.5 N/mm² for M10 and M15, 4.0 N/mm²
for M20 and M25, 5.0 N/mm² for M30 to M60, and 6.0 N/mm² for M65 to M80.

Which of the two criteria governs is arithmetic, and it changes with the grade:

| Grade | fck | S (Table 2) | fck + 1.65 S | X (Table 1) | fck + X | Target f'ck adopted |
|---|---|---|---|---|---|---|
| M25 | 25 | 4.0 | 31.60 | 5.5 | 30.50 | **31.60** (statistical) |
| M30 | 30 | 5.0 | 38.25 | 6.5 | 36.50 | **38.25** (statistical) |
| M40 | 40 | 5.0 | 48.25 | 6.5 | 46.50 | **48.25** (statistical) |

From M25 upwards on the assumed standard deviations, the statistical criterion always
governs, because 1.65 × 4.0 = 6.60 already exceeds the largest X of 6.5 for the ordinary
grades. The X criterion exists for the low grades and for sites with an unusually small
measured standard deviation, where the code still insists on a minimum margin.

Now the part that matters more than the arithmetic. **Note 1 to Table 2 of
IS 10262:2019** says the tabulated values of S correspond to a *good* degree of site
control — proper storage of cement, weigh batching of all materials, controlled
addition of water, regular checking of all materials, aggregate grading and moisture
content, and regular checking of workability and strength. Where there are deviations
from the above, the site control shall be designated as **fair** and the values in
Table 2 shall be increased by **1 N/mm²**. That single sentence links the standard
deviation to the quality system: a plant that cannot control its moisture is designing
for a target mean strength 1.65 N/mm² below the one a controlled plant assumes.

The assumed S is only a starting point. IS 10262:2019 Cl. 4.2.1 requires the standard
deviation to be calculated for each grade separately once results exist, and Cl.
4.2.1.1(a) sets the minimum record: the total number of test strength results required
to constitute an acceptable record for the calculation of standard deviation shall be
**not less than 30**. Cl. 4.2.1.2.2 permits two groups of consecutive results to be
combined only where neither group has fewer than 10 results and the total is not fewer
than 30. Cl. 4.2.1.1(c) is the review rule that is most often ignored: the standard
deviation shall be brought up to date periodically and after every change of mix
proportioning, and shall be **checked every month, subject to a minimum of 30 test
results**, to ensure that it is not greater than the value considered in the mix design.
If it is greater, a necessary modification shall be done in the mix.

The consequence for a designer: the standard deviation in your design is a statement
about your own plant, and it expires. When the plant's measured S rises above the
assumed value, the target mean strength has to rise with it, the cement content has to
rise with that, and the mix has to be re-trialled. A mix design that is still running
the Table 2 value three years after the plant was commissioned is a design that is
being propped up by the 0.85 fck floor of IS 456 Cl. 16.1 rather than by the process.

# Chapter: The IS 10262 design procedure

## Lesson: The step sequence, from target strength to water content

IS 10262:2019 Cl. 4.1 lists the initial data required for proportioning a particular
grade of concrete. Before any arithmetic, these must be assembled and agreed: the
grade designation; the type and grade of cement; the nominal maximum size of
aggregate; the exposure condition per Table 3 and Table 5 of IS 456 (or, in the
alternative, the minimum cementitious content and maximum w/c to be adopted); the
workability required at the time of placement; the transportation time; the method of
placing; the degree of site control (good or fair) or the value of an established
standard deviation; the types of coarse and fine aggregate; the
maximum cement content; whether a chemical admixture is to be used and its type and
extent; whether a mineral admixture is to be used and its type and extent; and any
other specific requirement, such as early age strength.

Two of these carry more weight than their position in the list suggests. **Workability
required at the time of placement** is not the same as the slump at the truck mixer
discharge; IS 10262 notes in several places that concrete is generally designed for a
higher initial slump than the slump required at the time of placing, because of the
distance of transport and the loss of slump with time. And **transportation time** is
not decoration: it sets the retention period that the mix has to survive.

With the data assembled, the sequence of IS 10262 Section 2 is:

1. **Target strength** (Cl. 4.2) — as calculated in the previous lesson.
2. **Standard deviation** (Cl. 4.2.1) — calculated from 30 results if they exist,
   assumed from Table 2 otherwise.
3. **Select the water-cement ratio** (Cl. 5.1) from Fig. 1 for the expected 28-day
   strength of the cement, then check it against durability (Cl. 5.1.1) and adopt the
   lower of the two.
4. **Estimate the entrapped air** (Cl. 5.2) from Table 3.
5. **Estimate the water content** (Cl. 5.3) from Table 4, adjust for slump and for
   admixture.
6. **Calculate the cement or cementitious content** (Cl. 5.4) and check it against the
   durability minimum.
7. **Estimate the coarse aggregate proportion** (Cl. 5.5) from Table 5.
8. **Estimate the fine and coarse aggregate contents** by absolute volume (Cl. 5.7).
9. **Trial mixes** (Cl. 5.8) and **reporting** (Cl. 5.8.1).

Steps 4 and 5 deserve a note each, because they are the two tables that most often get
misread.

**Entrapped air (Table 3).** For normal, non-air-entrained concrete, the approximate
entrapped air is 1.5 % of the volume of concrete for 10 mm nominal maximum size
aggregate, **1.0 % for 20 mm**, and 0.8 % for 40 mm. This is not a strength allowance.
It is a volume of concrete that has been displaced by the air bubbles inevitably
entrained during mixing, and it therefore displaces aggregate. Cl. 5.2.1 permits the
actual value to be adopted instead, where site data for at least 5 results on a similar
mix is available.

**Water content (Table 4).** The table gives water content per cubic metre of concrete
for a 50 mm slump: **208 kg for 10 mm, 186 kg for 20 mm, and 165 kg for 40 mm**
nominal maximum size aggregate. These are for crushed angular aggregate; IS 10262
Cl. 5.3 notes that roughly 10 kg may be added for sub-angular aggregates, 15 kg for
gravel with some crushed particles and 20 kg for rounded gravel, to produce the same
workability. For a slump other than 50 mm, the required water content may be increased
or decreased by about **3 % for each 25 mm** of increase or decrease in slump, or may
be established by trial.

Two notes to Table 4 complete the picture. First, the water contents are for aggregates
in saturated surface dry condition, which is the reference state for the whole
calculation. Second, the water content may be reduced by the use of a chemical
admixture conforming to IS 9103: water-reducing or plasticizing admixtures typically
decrease water content by **5 to 10 %**, and superplasticizing admixtures by **20 to
30 % and above**, at appropriate dosages.

That last sentence is the hinge of the whole method. The water content table assumes
you achieve the workability with water. An admixture lets you achieve the workability
with less water — which lets you cut the cement content at the same w/c, which is
usually cheaper than adding cement, and which is the difference between an
uneconomical mix and a good one.

## Lesson: Cement content, coarse aggregate volume and the absolute-volume step

Once the water content is fixed, Cl. 5.4.1 gives the cement content directly:

```
cementitious content = water content ÷ (free w/c  or  free w/cm)
```

For an OPC mix the free water-cement ratio is used. Where supplementary cementitious
materials are used, Cl. 5.1.2 requires the **water-cementitious materials ratio
(w/cm)** to be calculated in accordance with Table 5 of IS 456, and Cl. 5.4.1 permits
the cementitious materials content to be increased by **10 % for a preliminary trial**
where part replacement of cement by fly ash, GGBS or silica fume is used — with the
w/cm recalculated on the increased content.

The cement content so calculated is then checked against durability. Cl. 5.4.1: the
cementitious materials content shall be checked against the minimum content for the
requirements of durability as per IS 456 or as specified, and **the greater of the two
values adopted**. Note 1 to IS 456 Table 5 is important here — additions such as fly
ash or GGBS may be taken into account in the concrete composition with respect to the
cement content and the water-cement ratio if the suitability is established and the
maximum amounts taken into account do not exceed the limits specified in IS 1489
(Part 1) and IS 455 respectively. And the maximum cement content shall be in
accordance with IS 456 or as specified — that is, the 450 kg/m³ ceiling of Cl. 8.2.4.2.

**Coarse aggregate proportion (Cl. 5.5, Table 5).** Table 5 gives the volume of coarse
aggregate per unit volume of total aggregate, for a w/c of 0.50, by nominal maximum
size and by the grading zone of the fine aggregate:

| Nominal max. size | Zone IV | Zone III | Zone II | Zone I |
|---|---|---|---|---|
| 10 mm | 0.54 | 0.52 | 0.50 | 0.48 |
| 20 mm | 0.66 | 0.64 | 0.62 | 0.60 |
| 40 mm | 0.73 | 0.72 | 0.71 | 0.69 |

Cl. 5.5.1 gives the adjustment rule: the proportion of volume of coarse aggregate to
total aggregate is **increased at the rate of 0.01 for every decrease in the
water-cement ratio by 0.05, and decreased at the rate of 0.01 for every increase by
0.05**. A leaner mix (lower w/c) needs less mortar to hold the aggregate and therefore
carries more coarse aggregate. Note 4 to Table 5 warns that fine aggregate conforming
to Grading Zone IV should not be used in reinforced concrete unless tests have been
made to ascertain the suitability of the proposed mix proportions.

Cl. 5.5.2 adds the pumping adjustment: for more workable mixes, required when placement
is by pump or where the concrete must be worked around congested reinforcement, it may
be desirable to reduce the estimated coarse aggregate content determined using
Table 5 **by up to 10 %**. The clause then attaches a warning — caution shall be
exercised to assure that the resulting slump, w/c and strength properties remain
consistent with IS 456 and the project specification. A 10 % reduction is not a licence;
it is the outer limit of a decision that has to be confirmed in the trial.

**The absolute-volume step (Cl. 5.7).** With all the other ingredients known, the
aggregate volumes are found by taking what is left of the unit volume after the
entrapped air and the absolute volumes of water, cement, admixture and any mineral
admixture have been removed:

```
remaining volume for aggregate = 1 − entrapped air
                                  − (water ÷ 1000)
                                  − (cement ÷ (SG_cement × 1000))
                                  − (mineral admixture ÷ (SG × 1000))
                                  − (chemical admixture ÷ (SG × 1000))

volume of coarse aggregate = remaining volume × Table 5 proportion (adjusted)
volume of fine aggregate   = remaining volume − volume of coarse aggregate

mass of each aggregate = volume × SG (SSD) × 1000
```

The specific gravities used must be the **saturated surface dry** values of the actual
aggregates. Three mistakes recur here:

- Using the **dry** specific gravity of the aggregate instead of SSD. It inflates the
  computed volume and therefore the aggregate mass, and it silently changes the w/c.
- Forgetting that **GGBS has a specific gravity of about 3.0 against OPC's 3.15** and
  silica fume about 2.1 to 2.2. A 30 % GGBS substitution changes the cementitious
  volume by roughly 4 %, and the fine aggregate by a similar order.
- Treating the **entrapped air as a mass** rather than as a volume of concrete that
  has been displaced. It is a volume term and belongs in the subtraction.

The result of the step is a set of masses per cubic metre of concrete. It is a design,
not a product, and it is only a candidate until Cl. 5.8 has been satisfied.

## Lesson: Admixtures, mineral admixtures and the corrections that follow

Two families of supplementary material change the arithmetic, and both of them change
it in ways that must be followed through to the end.

**Chemical admixtures.** IS 10262:2019 works with admixtures conforming to IS 9103.
Water-reducing and plasticizing admixtures typically reduce water content by 5 to
10 %; superplasticizing admixtures by 20 to 30 % and above. The correction chain is
always the same and always the same length:

1. Reduce the water content by the measured or assumed water-reduction percentage.
2. Recalculate the cement content at the **same** w/c. The w/c is the constant; the
   water and the cement move together.
3. Recalculate the entrapped air and the aggregate volumes, because the paste volume
   has changed and the Table 5 coarse aggregate proportion is anchored to the w/c.
4. **Add the admixture to the batch** as its own line, and add its volume to the
   absolute-volume sum.

Step 4 is where the trap is. The note under IS 10262 Cl. 5.1.1 says that in case of
water-cement ratios on the upper limits of the durability clause, the water content
contributed by the admixtures shall also be considered in the calculations, and the
final water-cement ratio shall be fixed accordingly. A PCE supplied as a 40 % solution
carries 60 % of its mass as water; at a dose of 3.4 kg/m³ that is 2.0 kg of water
per cubic metre of concrete that has not appeared anywhere in the water content
calculation. On a mix sitting on the durability limit, 2 kg/m³ is 0.6 % of the total
water — enough to move the mix out of compliance with IS 456 Table 5.

There is a second, larger consequence that is easy to miss. **Reducing the water
reduces the paste volume**, and the paste is what holds the mixture together and what
gives the mix its cohesion. A mix that has been over-water-reduced is not simply a
stiffer version of the same mix; it is a different mix, with different bleeding
behaviour and different cohesion, and it must be re-trialled rather than assumed.

**Mineral admixtures.** Where supplementary cementitious materials are used, IS 10262
Cl. 5.1.2 requires the w/cm to be calculated in accordance with Table 5 of IS 456 and
in accordance with Table 3 and Table 5 of IS 456 or as specified. Cl. 5.4.1 allows the
cementitious content to be increased — by 10 % for a preliminary trial — and requires
the w/cm to be recalculated on the increased content. The materials themselves are
governed by their own standards: fly ash to IS 6926 and IS 3812 (Part 1), GGBS to
IS 10265, silica fume to IS 12894.

Fly ash and GGBS slow strength development. That is a benefit in a mass concrete pour
and a liability in a post-tensioned member or a cold-weather pour, and it is the reason
that a fly ash mix is judged on 7-day, 28-day and 56-day results rather than on 28 days
alone. It also means the strength-versus-w/c relationship is different: the curve of
Fig. 1 does not apply directly to a blended mix, and the relationship has to be
established by trial, which is what Cl. 5.8 exists for.

Silica fume is the opposite case. It is a very fine pozzolan with a specific gravity
of roughly 2.1 to 2.2 against OPC's 3.15, so it adds substantially more volume per
kilogram than it replaces, and it raises the water demand of the mix. Adding silica
fume therefore changes the paste volume in both directions at once — more volume, more
water demand — and the mix must be re-balanced with a high-range water-reducing
admixture to bring the w/cm back to where it was.

A summary of what changes and what does not:

| Change | Water | Cement / cementitious | w/c or w/cm | Aggregate volumes | Trial required |
|---|---|---|---|---|---|
| PCE superplasticiser, 20 % water reduction | Reduced | Falls at constant w/c | Unchanged | Recalculated | Yes |
| Liquid admixture water content | Included in total water | Unchanged | Fixed by re-setting the ratio | Recalculated | Yes |
| Fly ash or GGBS replacement | Unchanged | Total may rise by 10 % for trial | Recalculated as w/cm | Recalculated | Yes, at 7, 28 and 56 days |
| Silica fume | Demand rises | Fixed | Fixed by re-setting the ratio | Recalculated | Yes |

The rule that governs all of this is at the top of IS 10262 Section 2 and is worth
stating plainly: the calculated mix proportions shall be checked by means of trial
batches. Every number in the design is a hypothesis about materials, and the trial is
the test of the hypothesis.

# Chapter: Two worked designs

## Lesson: Worked Problem A — M30 for mild exposure

**Design data.** Grade M30; OPC 43 Grade to IS 269, specific gravity 3.15; 20 mm
nominal maximum size crushed angular coarse aggregate, SSD specific gravity 2.74,
absorption 0.5 %; natural sand conforming to Grading Zone II, SSD specific gravity
2.65, absorption 1.0 %; **mild exposure, reinforced concrete**; workability 50 mm
slump at placing; site control **good**; no chemical or mineral admixture.

**Step 1 — target mean strength (Cl. 4.2).**

```
f'ck = max( fck + 1.65 S ,  fck + X )
     = max( 30 + 1.65 × 5.0 ,  30 + 6.5 )
     = max( 38.25 , 36.50 )
f'ck = 38.25 N/mm²          (the statistical criterion governs)
```

**Step 2 — water-cement ratio for strength (Cl. 5.1, Fig. 1).** Reading the OPC 43
curve of Fig. 1 at a target of 38.25 N/mm² gives a free w/c of approximately 0.43. The
figure is a chart, and the honest statement is that it is read rather than computed;
the trial mix fixes the final value.

**Step 3 — durability check (Cl. 5.1.1, IS 456 Table 5, mild, reinforced).**
Maximum w/c 0.55, minimum cement 300 kg/m³.

```
0.43  <  0.55            →  the strength criterion governs
                            w/c adopted = 0.43
```

**Step 4 — entrapped air (Cl. 5.2, Table 3, 20 mm).** 1.0 % of the volume of
concrete = 0.010 m³.

**Step 5 — water content (Cl. 5.3, Table 4, 20 mm, 50 mm slump, crushed angular).**
186 kg/m³. No slump adjustment; no admixture reduction.

**Step 6 — cement content (Cl. 5.4.1).**

```
cement = 186 ÷ 0.43 = 432.6  →  430 kg/m³

checks:  430 > 300 kg/m³ (IS 456 Table 5, mild, reinforced)        OK
         430 < 450 kg/m³ (IS 456 Cl. 8.2.4.2)                     OK
```

**Step 7 — coarse aggregate proportion (Cl. 5.5, Table 5).** 20 mm, Zone II, at
w/c 0.50: 0.62. The adopted w/c of 0.43 is 0.07 below 0.50, so the proportion is
increased by 0.01 for every 0.05 of decrease: 0.70 ÷ 0.05 = 1.4 increments of 0.01,
giving 0.62 + 0.014 = 0.634, adopted as **0.63**. Not pumped, so the Cl. 5.5.2
reduction is not applied.

**Step 8 — absolute volumes and aggregate masses (Cl. 5.7).**

```
  component                    mass, kg/m³   SG      volume, m³
  ------------------------------------------------------------
  water                          186.0      1.00      0.18600
  cement (OPC)                   430.0      3.15      0.13651
  entrapped air                     —         —       0.01000
  ------------------------------------------------------------
  volume used by the above                           0.33251
  volume available for aggregate
                   1.00000 − 0.33251 =              0.66749

  coarse aggregate   0.63 × 0.66749 = 0.42052 m³
                     0.42052 × 2.74 × 1000 = 1152 kg/m³
  fine aggregate     0.66749 − 0.42052 = 0.24697 m³
                     0.24697 × 2.65 × 1000 =  654 kg/m³
```

**Final mix, per cubic metre, aggregates in SSD condition:**

```
  Cement (OPC 43)                    430 kg
  Water (net mixing)                 186 kg
  Fine aggregate, Zone II (SSD)      654 kg
  Coarse aggregate, 20 mm (SSD)     1152 kg
  -------------------------------------------------
  Total mass                       2422 kg/m³

  free w/c = 186 / 430 = 0.433      strength governs, within the 0.55 durability limit
```

Two things in this result deserve comment. The cement content of 430 kg/m³ sits only
20 kg/m³ below the IS 456 Cl. 8.2.4.2 ceiling of 450 kg/m³, and that is the signal
that this plain-OPC solution is near the end of what the arithmetic allows — the next
design shows what an admixture does about it. And the mix has no tolerance built in at
all: the design w/c of 0.433 is 0.017 below the durability limit, so the plant has room
for error, but only because mild exposure is a forgiving condition. The next problem is
not.

## Lesson: Worked Problem B — M25 for severe exposure, where durability governs

**Design data.** Grade M25; OPC 43 Grade to IS 269, specific gravity 3.15; 20 mm
nominal maximum size crushed angular coarse aggregate, SSD specific gravity 2.74,
absorption 0.5 %; natural sand conforming to Grading Zone II, SSD specific gravity
2.65, absorption 1.0 %; **severe exposure, reinforced concrete**; workability 75 mm
slump at placing (pumped); site control good; PCE superplasticiser conforming to
IS 9103 dosed at 1.0 % of cement mass, specific gravity 1.08, supplied as a 40 %
w/w solution.

**Step 1 — target mean strength (Cl. 4.2).**

```
f'ck = max( 25 + 1.65 × 4.0 ,  25 + 5.5 )
     = max( 31.60 , 30.50 )
f'ck = 31.60 N/mm²
```

**Step 2 — water-cement ratio for strength (Cl. 5.1, Fig. 1).** The OPC 43 curve at a
target of 31.60 N/mm² gives a free w/c of approximately **0.48**.

**Step 3 — the durability check, and where it takes over (Cl. 5.1.1, IS 456 Table 5,
severe, reinforced).** Maximum w/c **0.45**, minimum cement content **320 kg/m³**.

```
  strength says   w/c ≤ 0.48
  durability says w/c ≤ 0.45        ← the lower of the two is adopted
  w/c adopted = 0.45
```

**This is the point at which the durability criterion overrides the strength
criterion.** The strength-derived ratio of 0.48 would have produced concrete that
does not satisfy IS 456 Table 5 for severe exposure — concrete that is strong enough
and not durable enough, which is exactly the failure mode Table 5 exists to prevent.
Adopting 0.45 rather than 0.48 also buys margin against the w/c that the plant will
actually achieve.

**Step 4 — water content (Cl. 5.3, Table 4, 20 mm, 50 mm slump).** 186 kg/m³. Slump
of 75 mm is 25 mm above the table value, so add 3 %: 186 × 1.03 = 191.6, adopted as
**192 kg/m³**. The superplasticiser reduces this by 20 %: 192 × 0.80 = 153.6,
adopted as **154 kg/m³** of effective water.

Because the adopted w/c sits exactly on the durability limit, the note to Cl. 5.1.1
applies and the water carried by the admixture must be counted. At a dose of 1.0 % of
cement mass the product mass is 3.45 kg/m³; at 40 % w/w it carries 60 % water, that is
2.07 kg/m³.

```
  water to be metered at the batcher = 154 − 2.07 = 151.9  →  152 kg/m³
  effective water in the concrete    = 152 + 2.07      =  154 kg/m³
```

**Step 5 — cement content (Cl. 5.4.1).**

```
cement = 154 ÷ 0.45 = 342.2  →  345 kg/m³

checks:  345 > 320 kg/m³ (IS 456 Table 5, severe, reinforced)     OK
         345 < 450 kg/m³ (IS 456 Cl. 8.2.4.2)                     OK
```

Note what the admixture has done. Without it, the same design would have needed
192 ÷ 0.45 = 427 kg/m³ of cement — 82 kg/m³ more, almost 20 % more, and within 23 kg
of the IS 456 ceiling. The PCE is what makes the mix economical while still meeting
both criteria.

**Step 6 — entrapped air (Cl. 5.2, Table 3, 20 mm).** 1.0 % = 0.010 m³.

**Step 7 — coarse aggregate proportion (Cl. 5.5, Table 5).** 20 mm, Zone II at w/c 0.50:
0.62. The adopted w/c of 0.45 is 0.05 below 0.50, so add one increment of 0.01:
0.63. The mix is pumped and has a higher slump, so apply the Cl. 5.5.2 reduction of 5 %
— well inside the 10 % limit, and to be confirmed in the trial: 0.63 × 0.95 = 0.5985,
adopted as **0.60**.

**Step 8 — absolute volumes and aggregate masses (Cl. 5.7).**

```
  component                       mass, kg/m³   SG      volume, m³
  ------------------------------------------------------------------
  water (effective)                   154.0     1.00      0.15400
  cement (OPC)                        345.0     3.15      0.10952
  superplasticiser (1 % of cement)      3.45    1.08      0.00319
  entrapped air                           —        —      0.01000
  ------------------------------------------------------------------
  volume used by the above                            0.27671
  volume available for aggregate
                   1.00000 − 0.27671 =               0.72329

  coarse aggregate   0.60 × 0.72329 = 0.43397 m³
                     0.43397 × 2.74 × 1000 = 1189 kg/m³
  fine aggregate     0.72329 − 0.43397 = 0.28932 m³
                     0.28932 × 2.65 × 1000 =  767 kg/m³
```

**Final mix, per cubic metre, aggregates in SSD condition:**

```
  Cement (OPC 43)                    345 kg
  Water metered at the batcher       152 kg
  Fine aggregate, Zone II (SSD)      767 kg
  Coarse aggregate, 20 mm (SSD)     1189 kg
  PCE superplasticiser                 3.45 kg  (1.0 % of cement)
  ------------------------------------------------------------------
  Total mass                       2458 kg/m³

  effective free w/c = 154 / 345 = 0.446      ≤ 0.45, IS 456 Table 5, severe, reinforced
```

**What the two problems together show.** In Problem A the strength criterion set the
w/c and durability merely approved it; the design was comfortable. In Problem B the
durability criterion set the w/c, and the strength criterion was satisfied with room
to spare. The order of the checks is not administrative — running the durability
check after the mix has been specified is how a non-compliant mix reaches a site. And
the margin between the design w/c and the IS 456 limit is the plant's working
tolerance: 0.433 against 0.55 in the first case, 0.446 against 0.45 in the second.
The second design has almost none, which is why the last chapter is about batch
weights rather than about arithmetic.

# Chapter: The trial mix and the plant

## Lesson: The trial mix — what to vary, what to measure, and how many

IS 10262:2019 Cl. 5.8 sets out the trial mix procedure, and it is more specific than
most designers expect.

**Trial Mix No. 1** is made to the calculated proportions. Its workability is
measured. The mix is carefully observed for **freedom from segregation and bleeding**
and for its **finishing properties**. If the measured workability differs from the
stipulated value, the water and/or admixture content is adjusted suitably, the mix
proportion is recalculated **keeping the free w/c at the pre-selected value**, and the
result is Trial Mix No. 2.

**Trial Mixes No. 3 and No. 4** are then made with the water content the same as
Trial Mix No. 2 and with the free w/c varied by about **± 10 %** of the pre-selected
value, while satisfying the workability requirements as well.

The three mixes from No. 2 to No. 4 give the strength-versus-w/c relationship for the
materials actually in use, and the mix proportions are then finalised from that
relationship so that both the strength and the durability requirements are satisfied.
Additional **field trials are recommended particularly for workability requirements**,
and the concrete for field trials shall be produced by methods of actual concrete
production.

So the minimum number of batches is **four** — one, the adjusted second, and the two
w/c variations — and the minimum number of distinct w/c values is two. That is the
code's floor, and it is a floor rather than a target.

What to measure at each trial, and why:

| Measurement | Method | Why it is taken |
|---|---|---|
| Slump | IS 1199 (Part 2), apparatus to IS 7320 | Confirms the workability the design assumed |
| Unit weight / density | IS 1199 (Part 3) | Detects a change in air content or a wrong aggregate proportion |
| Yield of the batch | Weigh the batch, place it, measure the compacted volume | Proves the weights produce a cubic metre of compacted concrete |
| Visual: segregation, bleeding, finishing | Cl. 5.8 | A mix that looks right only when it is fresh may not be right when it is placed |
| Compressive strength at 7 and 28 days | IS 516 (Part 1) | The 7-day result shows whether early strength development is on the intended curve |
| Compressive strength at 56 days | IS 516 (Part 1) | Required where SCMs are used, or where the 28-day result is marginal |
| Temperature | IS 1199 (Part 1) | Relevant to the retention period and to hot-weather concreting |

Three disciplines make the trials worth doing.

**Change one variable at a time.** In Mixes No. 3 and No. 4 the water content is held
the same as Mix No. 2 and only the w/c is varied. If the cement content and the water
content are both moved, the three results no longer describe a w/c relationship and
the graph cannot be drawn.

**Use the production materials.** The trial must be made with the cement brand, the
quarry, the sand source and the admixture that will be used in production, because
Fig. 1 and Table 4 are averages of other people's materials. The whole purpose of the
trial is to replace the code's averages with this plant's numbers.

**Trial the mix robustly, not just at the mean.** A mix that passes every test on a
dry afternoon and fails on a wet morning is not a validated mix. IS 10262 repeatedly
warns that aggregate source and moisture change the water demand, and IS 4926:2003
Cl. 10.2.2.2 requires that any change in water content due to a change in aggregate
grading be taken care of by forward control through suitable modifications to the mix
design. Trialling the mix at the wet edge of the aggregate moisture range — where the
sand is at its wettest — is what proves the mix has margin.

## Lesson: From the lab mix to the plant batch

The design is expressed in kilograms per cubic metre of concrete with the aggregates
in saturated surface dry condition. The plant has wet aggregates and a fixed set of
weigh hoppers. The translation between the two is the single largest source of error
in ready-mixed concrete, and it is entirely mechanical.

**The moisture correction.** Take Problem A: water 186 kg/m³, fine aggregate 654 kg/m³
SSD, coarse aggregate 1152 kg/m³ SSD; absorption 1.0 % and 0.5 % respectively. Suppose
the sand arrives with 6.0 % free moisture and the coarse aggregate with 4.0 % free
moisture.

```
  fine aggregate      oven-dry mass = 654 ÷ 1.01            = 647.5 kg
                      free moisture  = 647.5 × 0.06          =  38.9 kg
                      wet batch mass = 647.5 × 1.07          = 692.8 kg

  coarse aggregate    oven-dry mass = 1152 ÷ 1.005           = 1146.3 kg
                      free moisture  = 1146.3 × 0.04         =  45.9 kg
                      wet batch mass = 1146.3 × 1.045         = 1197.9 kg

  free moisture carried in by the aggregates                    =  84.8 kg/m³

  water to be metered at the batcher = 186 − 84.8             = 101.2 kg/m³
```

The batch weights for a 2 m³ batch are therefore:

```
  Cement (OPC 43)                  430 × 2  =   860 kg
  Fine aggregate, wet              693 × 2  =  1386 kg
  Coarse aggregate, wet           1198 × 2  =  2396 kg
  Water metered                    101 × 2  =   202 kg
  -----------------------------------------------------------------
  total batch mass                         =  4844 kg   (= 2 × 2422 kg SSD)
```

The total batch mass is unchanged by the correction, which is the check that the
arithmetic is right. What has changed is the split: the water that was going to be
metered as water is now arriving inside the aggregate.

Now the consequence of getting it wrong, which is worth stating because it is the
mechanism behind most low 28-day results that nobody can explain. If the plant meters
186 kg of water and batches the wet aggregate, the effective water is 186 + 84.8 =
270.8 kg/m³, and the free w/c becomes 270.8 ÷ 430 = **0.63** instead of 0.433. The
concrete is still "M30" on the delivery ticket, because the ticket reports the design
and not the batch. It is simply a much weaker and much less durable concrete than
anyone intended, and nothing about it looks wrong.

**What else changes between the lab and the plant.**

| Item | Lab / design | Plant | Requirement |
|---|---|---|---|
| Cement and mineral admixture weight | ± 2 % | Weigh hopper | IS 4926:2003 Annex E |
| Aggregate, chemical admixture and water weight | ± 3 % | Weigh hopper | IS 4926:2003 Annex E |
| Slump at discharge | as specified | + 25 mm or + 1/3 of the specified value, whichever is less | IS 4926:2003 Cl. 6.2 |
| Time in transport | designed for | Discharge within 2 h of loading | IS 4926:2003 Cl. 5.2.2.1 |
| Water added at the truck | none | None, unless specifically requested and signed for by the purchaser | IS 4926:2003 Cl. 10.2.1.6 |
| Moisture correction | computed once | Every batch, as the aggregate condition changes | IS 4926:2003 Cl. 10.2.2.2 |
| Yield | 1 m³ per design batch | Must match the design | Plant check |

On the time limit, IS 4926 Cl. 5.2.2.2 is explicit that the time of loading starts
from the addition of the mixing water to the dry mix of cement and aggregate, or from
the addition of the cement to the wet aggregate, whichever applies. The clock starts
at the plant, not at the gate.

On the aggregate grading, IS 4926 Cl. 10.2.2.2 requires that the water-cement ratio
be maintained at its correct value by adjusting the added water to compensate for
observed variations in the moisture contents of the aggregates, that suitable
adjustments be made in the masses of the aggregates due to that variation, and that any
change in water content due to a change in aggregate grading be taken care of by
forward control through suitable modifications to the mix design.

**Yield.** After the batch is placed, the compacted volume must be checked against the
designed volume. A yield materially below 1.00 m³ per batch means the batch was short
of material, and the concrete that has been placed has a different w/c from the design.
The plant acceptance limit used in practice is a yield of not less than 0.98 m³ per
batch; this is plant practice rather than a clause of IS 10262, and the trial batch is
where the reference value is established.

## Lesson: The mix design report and the records that close it

IS 10262:2019 Cl. 5.8.1 lists what the mix design report shall contain. Seven items,
and every one of them answers a question a reviewer will ask:

- **Period of testing**, with the starting and ending dates.
- **Details of the work or type of structure**, if provided.
- **All the data provided for the mix design as per Cl. 4.1**, and deviations from
  IS 456, if any.
- **Relevant test data of different materials** for the purpose of mix proportioning.
- **Details of materials**, such as the brand of cement, the manufacturing date
  (week and year), the percentage of pozzolana or slag as per the manufacturer's
  certificate, and the source of the coarse and fine aggregates.
- **Details of the trials conducted.**
- **Recommended mix proportions.**

Two additions from practice belong in the same document. The first is the
**admixture record** — the product, the supplier, the dosage, the batch density of the
product and its water content, because the water carried by the admixture is part of
the w/c and is invisible in the batch sheet. The second is the **plant
identification**: the mixing time, the number of revolutions, and any change to the
plant configuration, because a change of mixing time changes the air content and
therefore the yield.

The mix design report is not the end of the process; it is the beginning of the
records that keep the design alive. The plant-side documents that close the loop are:

| Record | What it carries | Why it is needed |
|---|---|---|
| Moisture correction log | Free moisture of each aggregate, time of measurement, corrected batch weights | The proof that the w/c was held |
| Batching sheet / delivery ticket | Actual batched masses, batch time, admixture dose, slump at discharge | The record of what was actually delivered |
| Cube register | Sample identity, pour reference, age at test, result | The acceptance decision under IS 456 Cl. 16 |
| Strength trend | 28-day results against the target mean strength | The early warning that the standard deviation is drifting |
| Mix revision record | What changed, why, when it was re-trialled | The audit trail for the design |

**When the design must be revised.** Four triggers, and each of them is a clause
rather than a judgement:

- The calculated standard deviation rises above the value assumed in the design —
  IS 10262 Cl. 4.2.1.1(c) requires the mix to be modified.
- Any change of mix proportioning — Cl. 4.2.1.1(c) requires the standard deviation to
  be brought up to date after every change of mix proportioning.
- A change in the source of materials, the mix proportioning, the equipment or the
  technical control — IS 10262 Cl. 4.2.1.1(b) requires the standard deviation to be
  calculated separately for such batches.
- A change in the exposure classification of the structure, which changes the IS 456
  Table 5 limits and therefore the w/c.

The last one is the one that is missed most often. An element that was designed as
"mild exposure" because it was sheltered has been sitting next to the sea wall for two
years, and the structure has been reassessed with a more severe exposure class. The
mix that was comfortable at w/c 0.43 with a 0.55 limit is now required to meet 0.45.
Nothing about the concrete has changed, and everything about the design has.

A mix design is a live document that expires. The discipline that keeps it alive is
simple to state and hard to enforce: the standard deviation is recalculated from the
plant's own results every month once 30 results exist, the design is re-trialled when
it moves, and the trigger list above is checked before every fresh order is accepted.
