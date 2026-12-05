programme: TRN-006
title: Non-Destructive Testing
hours: 12
domain: Concrete & Raw Materials
tags: NDT, Rebound Hammer, UPV, Cover, Half-Cell Potential
short_introduction: Rebound hammer, UPV, cover, half-cell potentiometer — practical interpretation of NDT field data.
---

Nondestructive testing is commissioned to answer a question, and the question is almost never "how strong is the concrete". It is "is this element the same as the rest of the structure", "is there a crack and where does it run", "is the reinforcement where the drawing says it is", and "is the steel corroding". Each of those questions has a method attached to it, and each method has a calibration it depends on and a condition under which its answer stops being true.

This programme is about interpretation rather than instrument handling. By the end of it the participant should be able to look at a rebound hammer print sheet, a velocity grid, a cover reading and a potential map, and say what each one supports, what it cannot support, and what has to happen before the data enters a decision. The weight falls on the limitations, because that is where NDT data gets misused: an uncalibrated rebound number quoted as a strength, a cover reading compared against the wrong tolerance, a potential map presented as a corrosion assessment.

Every technical statement is written against the standard that governs it. The methods themselves sit in IS 13311 (Parts 1 and 2):1992, and the 2018 to 2021 revision of the series has moved them into IS 516 (Part 5) — ultrasonic pulse velocity in Section 1, half-cell potential in Section 2, carbonation depth in Section 3 and the rebound hammer in Section 4. Where a figure comes from a source other than a BIS standard, it is attributed as such.

# Chapter: What NDT can and cannot tell you

## Lesson: The four questions, and the method that answers each

A site engineer does not usually ask an NDT contractor "how strong is the concrete". The questions that generate an NDT programme are narrower, and each has a method attached to it:

| The question | The method | What the instrument actually measures | What the answer depends on |
|---|---|---|---|
| Is this element as good as the rest of the structure? | Rebound hammer | The rebound of a spring-driven mass striking the surface | Surface hardness, which is only a proxy for strength |
| Is there a crack or a flaw, and where is it? | Ultrasonic pulse velocity | The transit time of an ultrasonic pulse across a known path | The elasticity and continuity of the concrete along that path |
| Is the reinforcement where the drawing says it is? | Cover meter | The distance from the surface to the nearest steel | Calibration against bars of known diameter |
| Is the reinforcement corroding? | Half-cell potential | The potential difference between the steel and a reference electrode | Electrical continuity of the steel and the moisture state of the concrete |

Two facts in the last two columns decide everything that follows.

First, none of these instruments measures compressive strength. The rebound hammer measures the hardness of the outer few millimetres of the surface, and strength is inferred from hardness through a correlation that has to be built for the concrete actually in the structure. The ultrasonic pulse velocity measures how fast a stress wave crosses concrete, which is governed by the modulus of elasticity and by continuity of the material; strength is inferred from that. The cover meter measures a distance. The half-cell measures a voltage.

Second, each method speaks about a different part of the element. The rebound hammer speaks for the surface zone only. The pulse velocity, where direct transmission is possible, speaks for the whole path between the transducers, which may cross the entire section. The cover meter speaks for the first layer of reinforcement it finds. The half-cell speaks for the condition of the steel it can reach electrically. Reading the four as though they all describe the same thing is the most common error in NDT reporting.

There are four things NDT cannot do, and each has a clause behind it. It cannot give the strength of a specific pour without a correlation built for that concrete: IS 516 (Part 5/Sec 4) Cl. 8.1 states that the probable accuracy of a prediction of strength can be up to plus or minus 25 percent, depending on the correlation curve and the method used to establish it. It cannot find reinforcement that is not electrically continuous, which is why a half-cell survey on a badly tied cage returns nothing useful. It cannot confirm corrosion from half-cell data alone: IS 516 (Part 5/Sec 2) is explicit in its Scope clause that the test indicates the level of possibility of corrosion, and that even combined with resistivity measurements in zones at risk, the combination cannot positively confirm that corrosion has occurred or is occurring, or assess its extent. And it cannot replace a core where the strength of an element is what drives a structural decision. IS 456 Cl. 16, when the acceptance criteria are not met, directs further testing or an assessment of the structure or both, and the NDT route is the one where NDT is calibrated against the cube results for the same concrete.

The rule that follows is simple, and it is the thread running through this programme: an NDT result enters a decision with three things attached to it, the calibration it depends on, the condition it was obtained under, and the population it was taken from. A number without those three is not a result, however many decimal places it carries.

## Lesson: Calibration, correlation, and the difference between a measurement and an estimate

The word "calibrate" is used loosely in NDT reports, and the looseness causes most of the disputes. There are two distinct activities and they are worth separating.

The first is instrument verification: proving the instrument still reads what it read when it was new. For the rebound hammer this is the check against a testing anvil, carried out before the test starts and again when it finishes (IS 516 (Part 5/Sec 4) Cl. 5.1). For the ultrasonic pulse velocity it is the check against two reference specimens, normally steel bars with transit times of about 25 and 100 microseconds, with the shorter used to set the zero of the apparatus (IS 13311 Part 1, Cl. 4.2). Verification tells you the instrument is working. It tells you nothing about the concrete.

The second is correlation: establishing the relationship between the instrument reading and the property the engineer actually wants. IS 516 (Part 5/Sec 4) Cl. 5.2 draws the line plainly. Relationships between rebound number and concrete strength provided by the instrument manufacturer are to be used only to give indications of the relative strength of concrete at different locations in a structure. To use the rebound hammer to estimate strength, a correlation must be established between the rebound number and the strength of the particular concrete and the particular apparatus, by one of two routes: cubes or cores.

The difference between a measurement and an estimate follows directly. The rebound number is a measurement. The compressive strength derived from it is an estimate, with a stated accuracy of up to plus or minus 25 percent, valid only over the range of strengths used to build the curve and only for the concrete that was tested. IS 13311 Part 1 makes the same point about the pulse velocity method: the estimated strength may vary from the actual strength by plus or minus 20 percent, the correlation obtained may not be applicable to concrete of another grade or made with different types of materials, and any extrapolation beyond the range of values employed in the trials is open to question.

What this means in practice is worth stating bluntly. A manufacturer curve allows you to say that the beam on the third floor reads lower than the beam on the fifth floor, and to rank elements against each other. It does not allow you to say that the third floor beam has 28 N/mm². If the report needs to defend a number in N/mm², that number must come from a project correlation, and the report must carry the correlation, the range over which it holds, and the core or cube results it was built from.

Three rules for reading any NDT report, all of which come straight from the standards:

1. **Check the correlation before the number.** If the report states a strength from a rebound hammer and carries no correlation, no core results and no cubes, then the strength is the manufacturer's curve applied to this structure and must be treated as a ranking only. The same applies to a UPV-derived strength.
2. **Check the range.** A correlation built on cubes of one grade and applied to a different grade is an extrapolation, and IS 13311 Part 1 states that the correlation is valid only within the range of values of pulse velocity, rebound number and compressive strength employed in the trials.
3. **Check the instrument.** IS 516 (Part 5/Sec 4) notes that different instruments of the same type may give rebound numbers differing from 1 to 3 units, so readings compared against each other must come from the same instrument, and where more than one is used, comparative tests on a range of typical concrete surfaces must establish the magnitude of the difference. The same note applies to the direction of impact: readings are only comparable when the direction of impact is the same, or when established correction factors have been applied.

The practical consequence of getting this wrong is not abstract. A structure that fails the IS 456 Cl. 16 criteria triggers a route that ends in a structural assessment, and an assessment based on a strength figure that was never correlated is an assessment that will be challenged by the party paying for the strengthening. The cost of building a correlation on six cores and three cube sets is a fraction of that.

# Chapter: The rebound hammer

## Lesson: The instrument, the surface and the procedure

The rebound hammer is a spring-loaded steel mass that strikes a metal plunger in contact with the concrete surface when released. The extent of the rebound depends on the surface hardness of the concrete, and the rebound distance of the mass after impact relative to its speed before impact is read off a graduated scale as the rebound number or rebound index (IS 516 (Part 5/Sec 4) Cl. 4.1). The instrument is chosen by the impact energy it delivers, and IS 516 (Part 5/Sec 4) Table 1 sets three applications:

| Application | Approximate impact energy |
|---|---|
| Normal weight concrete | 2.25 Nm |
| Lightweight concrete, or small and impact-sensitive parts of concrete | 0.75 Nm |
| Mass concrete, for example roads, air-field pavements and hydraulic structures | 30 Nm |

Using the wrong impact energy is the first way to get bad data. A 30 Nm hammer driven into a 300 mm beam will damage the surface; a 0.75 Nm hammer on a normal weight slab simply will not produce a usable rebound.

Surface condition decides the second. IS 516 (Part 5/Sec 4) Cl. 6.1 requires a smooth, clean and dry surface for testing; loosely adhering scale must be rubbed off with a grinding wheel or stone. It then rules out a set of surfaces outright, because they do not give reliable results: rough masonry blocks, honeycombed concrete and no-fines concrete, along with surfaces resulting from incomplete compaction, loss of grout, spalling or tooling. The reason is not fussy. The rebound hammer method is suitable only for close-texture concrete, and all correlations assume full compaction, because the strength of partially compacted concrete bears no unique relationship to the rebound number.

The procedure itself is short and unforgiving. The point of impact must be at least 25 mm from any edge or shape discontinuity (Cl. 6.2). The hammer must be held at right angles to the surface of the member; the test is done horizontally on vertical surfaces, which is preferred, or vertically upwards or downwards on horizontal surfaces, and if the situation demands it can be held at intermediate angles, in which case the rebound number for the same concrete will be different (Cl. 6.3). The test is conducted around all the points of observation on all accessible faces of the structural element, and the concrete surfaces must be thoroughly cleaned before any measurement (Cl. 6.4). Around each point of observation six readings are taken, and the average of those readings, after deleting outliers in accordance with IS/ISO 16269 (Part 4), becomes the rebound index for that point.

That last clause carries more weight than it appears to. One reading means nothing. Six readings, filtered for outliers, at each point, on every accessible face, is the minimum that produces a number with a meaningful spread. A report that gives fifteen rebound values for a whole beam has not surveyed the beam; it has sampled it, and the report should say so.

Two operational points that get lost in reports. The anvil check happens before and after the test, not once at the start of the campaign. And the whole survey is done with one instrument, because instruments of the same type differ from 1 to 3 units, which is a large fraction of the difference the engineer is trying to detect between two elements.

## Lesson: From rebound number to strength, and everything that moves it

The rebound number increases as the strength increases, but it is also affected by a long list of parameters, and IS 516 (Part 5/Sec 4) Cl. 7 sets them out. A practitioner needs to know each one, because each one produces a specific and predictable error.

**Carbonation.** Cl. 7.1.5 states that the influence of carbonation of the concrete surface on the rebound number is very significant, that carbonated concrete gives an overestimate of strength which in extreme cases can be up to 50 percent, and that the carbonation depth must be checked where the age of the concrete is more than six months, with the result reproduced in the test report. This is the largest single error in the method and it is entirely one-directional: an old, exposed, carbonated beam reads as stronger than it is. The check is cheap, it is covered by IS 516 (Part 5/Sec 3), and it is mandatory above six months.

**Surface texture and moisture.** Cl. 7.1.3 records that trowelled and floated surfaces are harder than moulded surfaces and tend to overestimate the strength, and that a wet surface gives an underestimate, which in structural concrete can be about 20 percent lower than an equivalent dry concrete. The two errors point in opposite directions, so the state of the surface at the time of the test has to be recorded. A survey done after rain is not comparable with a survey done on a dry afternoon.

**Age.** Cl. 7.1.4 notes that the relationship between hardness and strength varies with time, that the initial rate of hardening, subsequent curing and exposure conditions all influence it, and that the effect of age can be ignored for concrete above 14 days old. Below 14 days the reading is not comparable with the correlation and the test should not be used for strength.

**Cement type.** Cl. 7.1.1 records that concretes made with high alumina cement can give strengths 100 percent higher than the equivalent with ordinary Portland cement, and that concretes made with supersulphated cement can give 50 percent lower strength. A correlation built on OPC and applied to a sulphate-resistant mix, or the reverse, is meaningless.

**Aggregate type.** Cl. 7.1.2 records that normal aggregates such as gravels and crushed rock give similar correlations, but concrete made with lightweight aggregates requires special calibration. A structure with light aggregate in some elements and normal aggregate in others cannot be read with one curve.

**Position in the pour.** Cl. 7.1.6 records that the influence of the vertical distance from the bottom of concrete placement is very significant, and that a higher rebound number is generally observed near the bottom, because compaction concentrates the aggregate there. A slab read at the soffit and a slab read at the top are not the same measurement.

**Surface condition of the correlation.** Cl. 7.1.7 requires that the surface conditions used in developing the correlation be the same as those of the locations being assessed.

**Depth of the reading.** Cl. 8.1 is the one that governs how the number may be used at all. Rebound indices are indicative of the compressive strength of concrete to a limited depth from the surface. If the concrete in the member has internal micro-cracking, flaws or heterogeneity across the section, the rebound indices will not represent the section. Consequently the estimation of strength by the rebound hammer cannot be held to be very accurate, and the probable accuracy of prediction can be up to plus or minus 25 percent depending on the correlation curve and the methodology adopted. If the relationship between rebound index and compressive strength can be checked against cores taken from the structure, or against standard specimens made with the same concrete materials and mix proportion, then the accuracy of the results and the confidence in them are greatly increased.

Read that last sentence as an instruction, not an encouragement. The check is not optional if the number is going into an assessment.

## Lesson: Building the correlation the estimate depends on

There are two routes to a correlation, and the choice between them is a practical judgement about whether the structure can be cored at all.

**The cube route.** IS 516 (Part 5/Sec 4) Cl. 5.2.1 describes it. The most satisfactory way of establishing a correlation between compressive strength and rebound number is to measure both properties simultaneously on concrete cubes. The cube specimens are wet cured for 27 days, then removed from wet storage and kept in the laboratory atmosphere for about 24 hours before testing, so that the cube surface condition matches the surface condition on which rebound readings will be taken. The cubes are held in a compression testing machine under a fixed load, the rebound numbers are measured using the particular hammer for which the conditions are to be established, and the compressive strength is then determined in accordance with IS 516 (Part 1/Sec 1). The standard is explicit that the direct correlation between rebound numbers and the strength of wet cured and wet tested cubes is not recommended, and that it is necessary to establish a correlation between the strength of wet tested cubes and the strength of dry tested cubes on which the rebound readings are taken.

The scale of the cube route depends on the project. For bigger projects, at least three cubes each for three different concrete grades are to be cast and tested for establishing the correlation. For smaller projects a general correlation can be derived from concrete cubes used in the region with similar materials including cement type, and the same correlation is to be repeated every year. That annual repetition is easy to forget and it is the reason a five-year-old survey on a five-year-old building does not agree with last year's survey: the mix, the cement and possibly the source have changed.

**The core route.** IS 516 (Part 5/Sec 4) Cl. 5.2 covers it. Rebound numbers measured on the structure are correlated with core strengths measured on corresponding members. At least two replicate cores are to be taken from at least six locations with different rebound numbers, and for smaller projects the number of cores may be limited to six. The test conditions and surface conditions of the locations used for the correlation must be similar to those where strength is to be estimated.

The standard attaches a precondition to the core route that a great many reports ignore: the locations where the tests are conducted and the cores taken should have an ultrasonic pulse value of 3.50 km/s or greater for grades below M25, and 3.75 km/s or greater for grades above M25, measured by the direct method of probing in accordance with IS 516 (Part 5/Sec 1). In other words, the cores are only useful where the concrete is demonstrably sound along the path. Coring a member whose pulse velocity is 3.0 km/s gives a core that may be unrepresentative of a section full of voids, and a correlation built on it will flatter the rebound readings everywhere else.

Cl. 8.2 turns the same idea into a rule for the field. Because of the various limitations of the rebound hammer test, the combined use of the ultrasonic pulse velocity test and the rebound hammer test is necessary for proper interpretation. If the quality of the concrete assessed by pulse velocity is 3.50 km/s for grades below M25 and 3.75 km/s for grades above M25, only then is the in-situ compressive strength assessed from the rebound hammer valid, and this is to be taken as indicative of the strength of concrete in the entire cross-section of the member represented by both tests. Cl. 8.3 closes the door: in cases where the quality of concrete assessed by UPV is doubtful, no assessment of concrete strength is to be made from the rebound hammer test.

So the defensible sequence is: establish the pulse velocity first, use it to decide where the cores go, build the correlation from those cores, and only then convert rebound numbers into strengths. A report that presents the rebound hammer result without the UPV result has skipped a step that the standard makes mandatory.

# Chapter: The ultrasonic pulse velocity

## Lesson: How the pulse travels, and the three ways to send it

The ultrasonic pulse is generated by an electro-acoustical transducer. When the pulse is induced into concrete from a transducer it undergoes multiple reflections at the boundaries of the different material phases, and a complex system of stress waves is developed comprising longitudinal (compressional), shear (transverse) and surface (Rayleigh) waves. The receiving transducer detects the onset of the longitudinal waves, which are the fastest (IS 13311 Part 1, Cl. 3.1). Because the velocity of the pulses is almost independent of the geometry of the material through which they pass and depends only on its elastic properties, the pulse velocity method is a convenient technique for investigating structural concrete.

The measurement is a transit time over a known path. The pulse velocity is given as V = L/T, where L is the path length and T the transit time (Cl. 4.1.2). The apparatus must be capable of measuring transit times to an accuracy of plus or minus 1 percent over a range of 20 microseconds to 10 milliseconds, which is verified against two reference specimens, normally steel bars (Cl. 4.2).

The three configurations are what distinguish a competent UPV survey from a superficial one:

- **Direct transmission (cross probing).** Transducers on opposite faces. The maximum energy is propagated at right angles to the face of the transmitting transducer, so the receiving transducer on the opposite face collects the strongest signal. This is the only configuration that gives a velocity for the whole section.
- **Semi-direct transmission.** Transducers on adjacent faces. Used when one opposite face is inaccessible but a corner region is not.
- **Indirect transmission (surface probing).** Both transducers on the same face. This is the fallback, and it is the weakest: the signal produced at the receiving transducer has an amplitude of only 2 to 3 percent of that produced by cross probing, and the test results are greatly influenced by the surface layers of concrete, which may have different properties from the concrete inside the structural member. The indirect velocity is invariably lower than the direct velocity on the same concrete element, and this difference may vary from 5 to 20 percent depending largely on the quality of the concrete under test (IS 13311 Part 1, Cl. 4.2 and Cl. 5.41).

A survey that mixes configurations without recording which was used at each point cannot be interpreted, because a 1 km/s difference between two points may be nothing more than the difference between a direct and an indirect reading.

Path length is governed by two rules. Because aggregate size influences the pulse velocity measurement, the minimum path length should be 100 mm for concrete in which the nominal maximum size of aggregate is 20 mm or less, and 150 mm for concrete in which it is between 20 and 40 mm (Cl. 5.3). And, because a rough surface scatters the pulse, a minimum path length of 150 mm is recommended for the direct transmission method where one unmoulded surface is involved, and a minimum of 400 mm for the surface probing method along an unmoulded surface (Cl. 4.2.3). Transducer natural frequency should preferably be within the range of 20 to 150 kHz, with high frequency transducers preferable for short path lengths and low frequency for long ones; transducers of 50 to 60 kHz are useful for most applications (Cl. 5.2).

Coupling is a real source of error and it is easy to get right. There must be adequate acoustical coupling between the concrete and the face of each transducer, and typical couplants are petroleum jelly, grease, liquid soap and kaolin glycerol paste. If the concrete surface is very rough it must be smoothed and levelled over the area where the transducer is placed, and where the surface has been formed by other means such as trowelling it is desirable to measure the pulse velocity over a longer path length than would normally be used.

Finally, the survey pattern. In view of the inherent variability of the test results, sufficient readings are taken by dividing the entire structure into a suitable grid of 30 cm by 30 cm or even smaller, and each junction point of the grid becomes a point of observation (Cl. 5.4). A grid is what converts a set of readings into a map, and the map is what finds the crack.

## Lesson: Reading the velocity, and what the number will not tell you

The grading that practitioners use is IS 13311 Part 1, Table 2, and it is stated for cross probing:

| Pulse velocity by cross probing (km/s) | Quality grading |
|---|---|
| Above 4.5 | Excellent |
| 3.5 to 4.5 | Good |
| 3.0 to 3.5 | Medium |
| Below 3.0 | Doubtful |

The note to the table is the operative part: in the case of doubtful quality it may be necessary to carry out further tests. Doubtful is not a conclusion, it is a referral.

Two qualifications sit behind the table and matter more than the table itself. Cl. 7.2 states that since the actual pulse velocity values depend on a number of parameters, any criterion for assessing quality on the basis of pulse velocity can be held to be satisfactory only to a general extent. However, when the comparison is made among different parts of a structure which have been built at the same time with supposedly similar materials, construction practices and supervision, the assessment of quality becomes more meaningful and reliable. This is the strongest legitimate use of the method. Comparing a 1998 wing with a 2019 extension, on velocity alone, is not an assessment; comparing the columns within the 1998 wing, on the same mix and the same age, is.

**Cracks and flaws.** The principle clause states the mechanism: if there is a crack, void or flaw inside the concrete which comes in the way of transmission of the pulses, the pulse strength is attenuated and it passes around the discontinuity, thereby making the path length longer, and consequently lower velocities are obtained. The practical reading of that is a mapping exercise. On a grid, a crack perpendicular to the line of propagation produces a band of low velocity along its trace, and the outline of that band localises the crack. The grid spacing sets the resolution, which is why the 30 cm grid matters and why a crack found in a 30 cm grid may be several centimetres wide. Velocity alone does not give the depth of the crack; it tells you where it is.

**Reinforcement.** Cl. 6.5 records that the pulse velocity measured in reinforced concrete in the vicinity of reinforcing bars is usually higher than in plain concrete of the same composition, because the pulse velocity in steel is 1.2 to 1.9 times the velocity in plain concrete, and under certain conditions the first pulse to arrive at the receiving transducer travels partly in concrete and partly in steel. The apparent increase depends upon the proximity of the measurement to the bar, the diameter and number of the bars, and their orientation with respect to the path of propagation. This is the direct answer to the question "does the reading mean my concrete is weak" when the path passes close to a bar.

**Moisture.** Cl. 6.1 records that pulse velocity through concrete increases with increased moisture content, that this influence is greater for low strength concrete than for high strength concrete, and that the pulse velocity of saturated concrete may be up to 2 percent higher than that of similar dry concrete. Two consequences: wet and dry surveys are not comparable, and the wet case is the one that flatters the concrete.

**Temperature.** Cl. 6.3 records that variations in concrete temperature between 5 and 30 degrees Celsius do not significantly affect the pulse velocity measurement, that at temperatures between 30 and 60 degrees Celsius there can be a reduction in pulse velocity of up to 5 percent, and that below freezing temperature the free water freezes within the concrete, resulting in an increase in pulse velocity of up to 7.5 percent.

**Stress.** Cl. 6.4 records that when concrete is subjected to a stress abnormally high for the quality of the concrete, the pulse velocity may be reduced because of the development of micro-cracks, and that this influence is likely to be greatest when the pulse path is normal to the predominant direction of the stress. A member that is overloaded will read low, and the low reading is real information about the member rather than a defect.

**Strength.** Cl. 7.3 allows the assessment of compressive strength from pulse velocity, with an important proviso: if the actual concrete materials and mix proportions adopted in the structure are available, an estimate of strength can be made by establishing a suitable correlation between the pulse velocity and the compressive strength of concrete specimens made with those materials and mix proportions, under environmental conditions similar to those in the structure. The estimated strength may vary from the actual strength by plus or minus 20 percent, and the correlation obtained may not be applicable to concrete of another grade or made with different types of materials.

So a UPV-derived strength carries a plus or minus 20 percent band, and it carries it only if the correlation was built on the same materials, the same mix and comparable environmental conditions. Applied to the wrong mix, it is not an estimate at all, it is a number with a decimal point.

# Chapter: Cover, corrosion and reading the results together

## Lesson: Cover to reinforcement

Cover is the single most consequential number on this programme, because it governs the rate at which carbonation, chlorides and moisture reach the steel. A structure with adequate strength and inadequate cover fails through corrosion, not through bending.

**What the instrument measures.** A cover meter works by magnetic or electromagnetic means and returns the distance from the surface to the nearest bar, measured to the bar surface, together with an indication of bar diameter where the instrument can determine it. It does not return the size of the bar as a fact; it returns a size inferred from the signal, and the operator sets or confirms the bar diameter for the calibration. The reading is in millimetres and should be recorded as read, with the instrument identity and the calibration record attached.

**Calibration.** Before use, the instrument is set against bars of known diameter. The procedure is straightforward: place bars of the diameters expected in the member on a flat surface well away from any other steel, take readings over them, and adjust the instrument until the readings match the known diameters and the known cover above them. Where a calibration block is supplied with the instrument, it is used and its certificate is referenced. A cover meter that has never been checked on a bar of the correct diameter will read a cover that is wrong by an unknown amount, and the error is in the direction that matters: an under-reading of the bar diameter gives an under-reading of the cover, and the engineer concludes the cover is adequate when it is not.

**Units, tolerance and what the reading is compared against.** The acceptance criterion comes from IS 456, not from the instrument manual. IS 456 Cl. 26.4.2 and Table 16 give the nominal cover to reinforcement to meet durability requirements, depending on the exposure condition of Table 3:

| Exposure (IS 456 Table 3) | Nominal concrete cover, not less than (mm) |
|---|---|
| Mild | 20 |
| Moderate | 30 |
| Severe | 45 |
| Very severe | 50 |
| Extreme | 75 |

The notes to Table 16 are part of the requirement. Note 1 permits the nominal cover to be reduced by 5 mm for main reinforcement up to 12 mm diameter in mild exposure. Note 2 states that unless specified otherwise, the actual concrete cover should not deviate from the required nominal cover by more than plus 10 mm with a deviation of zero in the negative direction, which is the tolerance a cover reading is judged against. Note 3 permits a reduction of 5 mm for severe and very severe exposures where the concrete grade is M35 and above.

Cl. 26.4.1 adds a floor that is independent of exposure: the nominal cover shall be not less than the diameter of the bar. Cl. 26.4.2.1 requires that for a longitudinal reinforcing bar in a column the nominal cover shall in any case be not less than 40 mm, or not less than the diameter of the bar, whichever governs, with a nominal cover of 25 mm permitted in columns of minimum dimension 200 mm or under whose reinforcing bars do not exceed 12 mm. Cl. 26.4.2.2 requires a minimum cover of 50 mm for footings.

**Reading a slab against a beam.** The two are not comparable readings, and the difference is a specification problem before it is a measurement problem. A slab is a flat plate, its cover is set by the exposure condition and the bar diameter, and its soffit is the face most likely to be short of cover because the top mat was walked on or the chairs were compressed. A beam is deeper, usually carries larger bars, and often sits in a more sheltered position. The same instrument, the same day, on the two members, produces two numbers that must be compared with two different criteria. Read a slab soffit and then apply the beam's nominal cover to it and you will conclude that a sound slab is short of cover.

Two further caveats. In congested reinforcement the cover meter identifies the nearest steel, and where bars are stacked the reading may belong to a bar other than the one the drawing intends, so dense mats need more points and a plan of where each reading was taken. And the instrument responds to ferrous material generally, so a conduit, a tie rod or a cast-in plate will be reported as a bar if it lies closer to the surface than the reinforcement does.

## Lesson: Half-cell potential, and why it is a screening tool

The principle is electrochemistry. The corrosion potential of the steel in concrete, written Ecorr, is measured as a potential difference against a reference electrode, the half-cell. The numerical value of the measured potential difference depends on the type of reference electrode used and on the corrosion condition of the steel in concrete, which is why the electrode type must always be stated on the report (IS 516 (Part 5/Sec 2) Cl. 3). The most common electrode is the copper/copper sulphate cell; the standard tabulates the equivalent criteria for the mercurous chloride and silver/silver chloride cells as well.

**The interpretation table.** IS 516 (Part 5/Sec 2) Table 1 gives the criteria for the corrosion condition of reinforcement in concrete:

| Cu/CuSO4 electrode | Hg/HgCl2 electrode | Ag/AgCl electrode | Likely corrosion condition |
|---|---|---|---|
| Greater than -200 mV, or less negative than -200 mV | Greater than -126 mV | Greater than -106 mV | Low: greater than 90 percent probability that no reinforcing steel corrosion is occurring in that area at the time of measurement |
| -200 mV to -350 mV | -126 mV to -276 mV | -106 mV to -256 mV | Corrosion activity of the reinforcing steel in that area is uncertain |
| Less than -350 mV, or more negative than -350 mV | Less than -276 mV | Less than -256 mV | High: greater than 90 percent probability that reinforcing steel corrosion is occurring in that area at the time of measurement |
| Less than -500 mV | Less than -426 mV | Less than -406 mV | Severe corrosion |

**Method essentials that affect the data.** The voltmeter is battery operated with plus or minus 3 percent end-of-scale accuracy at the ranges in use, and an input impedance of not less than 10 megohm at full scale of 0.1 V. The electrical connection to the reinforcing steel is a direct electrical connection by means of a compression-type ground clamp, or by brazing or welding a protruding rod to the positive terminal of the voltmeter. After placing the half-cell on the concrete surface, if the measured value does not change or fluctuate with time, pre-wetting is not necessary; if it does change or fluctuate, pre-wetting is required for long enough that the voltage reading is stable within 0.02 V for at least five minutes, and there must be no free surface water between grid points when measurement begins (Cl. 5.5). Readings are recorded to the nearest 0.01 V and corrected for temperature if the half-cell temperature is outside 22.2 plus or minus 5.5 degrees Celsius (Cl. 5.6).

**Grid spacing.** The standard's note is practical rather than academic: a spacing of 1.2 m has been found satisfactory for the evaluation of bridge decks, generally larger spacing increases the probability that localised corrosion areas will not be detected, spacing should be reduced where adjacent readings show differences exceeding 0.15 V, and minimum spacing should generally provide at least a 0.1 V difference between readings. Where large areas of electrically interconnected embedded steel exist, such as bridge decks or reinforced columns and beams, the potential difference technique is used, with potentials measured in a closely spaced grid and plotted as equipotential contour maps to identify high and low corrosion rate areas (Cl. 6.1.2).

**Why it is a screening tool.** The standard is unambiguous in its Scope clause. The half-cell potential test usually indicates the level of possibility of the occurrence of reinforcement corrosion as a result of electrochemical action. Subsequent resistivity measurements in zones which are demonstrated to be at risk may indicate the likelihood of corrosion actually occurring. But the combination of these methods cannot positively confirm that corrosion has occurred or is occurring, or assess the extent of any corrosion; they represent the most effective nondestructive approach currently available. A note in Cl. 6.1.2 adds the reason a more negative reading cannot be read as a rate: half-cell potentials may or may not be an indication of corrosion current, because increasing concentrations of chloride can reduce the ferrous ion concentration at a steel anode, thus lowering the potential, and unless that chemistry and the presence or absence of competing electrode reactions are known, a half-cell potential should not be interpreted as indicative of corrosion rate, or even as indicative of a corrosion reaction.

The criteria in Table 1 also carry stated conditions on where they may not be used without either experience or destructive examination of some areas: concrete carbonated to the level of the embedded steel, indoor concrete not subject to frequent wetting, outdoor concrete of highly variable moisture or oxygen content at the steel, and comparisons of change over time on a rehabilitated structure where the rehabilitation changed the moisture or oxygen content.

**Repeatability and the report.** Two half-cell readings taken at the same location with the same cell should not differ by more than 0.01 V when the cell is disconnected and reconnected, and readings at the same location with two different cells should not differ by more than 0.02 V (Cl. 7.1.2 and 7.1.3). The report must state the type of cell, the estimated average temperature of the half-cell during the test, the method of pre-wetting and the method of attaching the voltmeter lead to the reinforcement, an equipotential contour map or a cumulative frequency plot or both, and the percentage of the total half-cell potentials more negative than -0.35 V for the Cu/CuSO4 electrode.

## Lesson: Reading the results together, and the report a structural engineer can rely on

The individual methods are all compromised in isolation. A defensible interpretation comes from the order in which the questions are asked, and from being explicit about what each result does and does not establish.

**Set the sampling plan before the instruments are booked.** The first step is to write down the question in one sentence and the population it applies to. "Has the chloride ingress reached the reinforcement in the deck slab of the north bay?" is answerable by a grid. "How strong is the third floor?" is not answerable by NDT unless a correlation is going to be built, and the question should be rephrased to ask what the engineer needs to know. Then choose the grid, the locations and the frequency, and record them before the data exists, so that the plan cannot be adjusted after the readings come in.

**Then work in this order, because each step conditions the next.**

1. **Confirm the element and the as-built record.** Which pour, which grade, which age, what was the weather and the curing. A strength estimate for concrete placed in a monsoon month with a curing lapse is a different exercise.
2. **Cover.** Cover governs the arrival of carbonation and chloride at the steel. A cover reading below the IS 456 Table 16 requirement changes the priority of everything else.
3. **Carbonation depth**, wherever the age exceeds six months, since both the rebound correction and the corrosion risk depend on it.
4. **Ultrasonic pulse velocity**, on the grid, with the configuration recorded at every point. This establishes whether the section is sound, and it gates the rebound hammer.
5. **Rebound hammer**, only if the pulse velocity is at least 3.50 km/s for grades below M25 or 3.75 km/s for grades above M25, and only with a correlation attached.
6. **Half-cell potential**, where the question is corrosion, on a grid with the electrode type stated.
7. **Cores**, where the strength of the element or the extent of corrosion has to be established rather than inferred, and where a correlation has to be built.

**Correlate with the cubes.** The cube results for the same grade, from the same period, are the reference against which the NDT estimate must be checked. IS 456 Cl. 16 is the reason this matters: when the acceptance criteria are not met, the route is further testing or an assessment of the structure, and NDT calibrated against the cube results for the same concrete is part of that route. If the rebound-derived strength disagrees with the cubes by more than the plus or minus 25 percent the correlation carries, the conclusion is that the correlation is wrong, not that the structure is wrong. One well-chosen set of cores settles the argument for the whole survey.

**What the report must contain.** A structural engineer relying on the report needs to be able to audit it:

- The question the survey was commissioned to answer, and the population it covers.
- The element identification, the age, the grade and the mix, and the as-built reference for each location tested.
- For every instrument used: identity, calibration or verification record, and the date.
- The correlation used, where a strength is quoted: the cubes or cores it was built from, the equation, the range of validity, and the date it was established.
- The conditions of test: surface condition and moisture, the direction of impact for every rebound reading, the path configuration and length for every velocity reading, the pre-wetting method and the electrode type for every potential reading.
- The grid or point layout, with the results, and the carbonation depth and cover readings alongside.
- The results stated with the accuracy the standard attaches to them: plus or minus 25 percent for a rebound-derived strength, plus or minus 20 percent for a UPV-derived strength, the probability bands for the potential readings.
- A statement of what was not established, and what further test would establish it.

**What the report must not do.** It must not quote a strength without the correlation and its range. It must not present a velocity without the configuration, because an indirect reading and a direct reading differ by 5 to 20 percent. It must not present a potential map without the electrode type, the grid and the pre-wetting method. And it must not conclude that corrosion is occurring, or quantify a corrosion rate, from potential data alone, because the standard that governs the method says so explicitly.
