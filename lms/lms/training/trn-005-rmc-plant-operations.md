programme: TRN-005
title: RMC Plant Operations
hours: 14
domain: RMC Plant Operations & Lab Management
tags: RMC, Batching Plant, Calibration, Dispatch, Cube Logs
short_introduction: For plant operators and QC teams — batching, calibration, mix release, dispatch and cube logs.
---

A ready-mixed concrete plant is a quality system that happens to run at speed. Every load that leaves the gate is a mixture of weighed powders, weighed stones, weighed water and one decision made about how wet those stones are. When a cube fails at 28 days, the answer is nearly always in one of four places: the stockpile, the weighbridge, the clock, or the paperwork. This programme is organised around those four places.

It is written for the people who run the plant — the batching operator, the weighbridge and dispatch staff, the laboratory technician — and for the QC team that has to stand behind the concrete the plant supplies. It works through the plant's own material and the laboratory that watches it, the batching cycle and its calibration routine, the release of a mix for production, and the dispatch record that follows the concrete to the site.

Every technical statement is set against the code that governs it: IS 4926:2003 for the supply of ready-mixed concrete and the plant's own quality control, IS 456:2000 for the acceptance of the concrete, IS 10262:2019 for the mix design being produced to, IS 383:2016 for the aggregate, IS 516 for the cube testing and IS 1199 for the sampling. Where a rule comes from the plant's own practice rather than from a standard, it is said so.

# Chapter: The plant and its material

## Lesson: Stockpiles, sizes and the water that comes with them

Everything that goes wrong downstream is often decided in the yard. The plant can batch to ±2 % on cement and still produce concrete that fails, if the aggregate it weighed was 8 % wetter than the mix design assumed.

**Separate the sizes, and stock them properly.** IS 456 Cl. 10.2.1 says the grading of aggregate should be controlled by obtaining the coarse aggregate in different sizes and blending them in the right proportions, the different sizes being stocked in separate stock-piles; that the material should be stock-piled for several hours, preferably a day before use; and that the grading of coarse and fine aggregate should be checked as frequently as possible, the frequency for a given job being set by the engineer-in-charge.

The reason for separate piles is not tidiness. A loader that takes 20 mm and 10 mm from one pile takes whatever it takes, and the concrete then carries a grading that nobody designed. Worse, the fine fraction migrates: it stays in the toe of the pile where the loader does not reach, and the coarse fraction stays on the face. The mix on the truck is then richer in stone than the design, the yield rises, and the water demand of the mix changes without anyone touching the water.

**Measure the water in the aggregate, because the aggregate is full of it.** IS 456 Table 10 gives the surface water carried by aggregate, and the difference between sand and stone is not marginal:

| Aggregate condition | Surface water, percent by mass | Litres per m³ of aggregate |
|---|---|---|
| Very wet sand | 7.5 | 120 |
| Moderately wet sand | 5.0 | 80 |
| Moist sand | 2.5 | 40 |
| Moist gravel or crushed rock | 1.25 to 2.5 | 20 to 40 |

The note under the table says it plainly: the coarser the aggregate, the less water it will carry.

Now put those numbers against a mix. Take M25 with 350 kg of cement, a design water-cement ratio of 0.55 and therefore 192.5 kg of water; 800 kg of sand and 1,100 kg of coarse aggregate, both dry masses. If the sand is moderately wet and the coarse aggregate is moist, the aggregates arrive carrying 40 + 22 = 62 kg of water. If the plant still adds the full 192.5 kg, the concrete leaves the gate with 254.5 kg of water and a water-cement ratio of 0.73. IS 456 Table 5 caps the free water-cement ratio at 0.55 for reinforced concrete in mild exposure and 0.50 in moderate exposure. The plant has not made a mistake the operator can see; it has made one that only appears 28 days later.

**The same water also changes the aggregate mass on the truck.** A hopper set to 848 kg of wet sand contains only 800 kg of sand. So an uncorrected wet stockpile moves both terms of the mix at once — too much water, too little sand, too little stone — and the two errors do not cancel.

**Moisture moves during the day.** A pile that was wet at dawn is drier by mid-morning after the loader has worked through it and the sun has been on the face. Rain wets the top of the sand pile while the bottom stays dry. Testing sand twice a shift is a floor, not a target: test after rain, test when a new truck is tipped, and test when the stockyard layout changes. Where moisture is measured continuously with a suitable instrument, IS 4926 Cl. 10.2.2.3 requires a system in place to indicate the necessary change in added water for changes in moisture content.

**The practical rule.** Every batch the plant produces today is the batch it will produce tomorrow, and the water in the aggregate is the largest single uncontrolled variable the plant has. Test the sand at least twice a shift, more often after rain; test the coarse aggregate at least daily and whenever the source or the stockpile changes; record the moisture with the time it was taken and the stockpile it came from; and treat a moisture value more than a few hours old as a guess.

## Lesson: The plant laboratory — the tests the plant runs on its own material

IS 4926 Cl. 5.3 is one sentence long and it is the plant's licence to operate: "Ready-mixed concrete plant shall have test facilities at its premises to carry out routine tests as per the requirement of the standard." The plant cannot defer its quality control to the customer's site laboratory. The tests that belong at the plant are the tests on the plant's own material, and their results are the plant's first line of defence.

**On the aggregates.** The sieve analysis is per IS 2386 (Part 1), and it produces two numbers that decide the mix: the grading, and the material finer than 75 µm. Deleterious substances are determined by the methods of IS 2386 (Part 2), and IS 383:2016 Table 2 sets the limits:

| Deleterious substance | Fine aggregate, uncrushed | Fine aggregate, crushed or manufactured | Coarse aggregate |
|---|---|---|---|
| Coal and lignite | 1.00 % | 1.00 % | 1.00 % |
| Clay lumps | 1.00 % | 1.00 % | 1.00 % |
| Material finer than 75 µm sieve | 3.00 % | 15.00 % crushed sand, 12.00 % mixed sand, 10.00 % manufactured | 1.00 % |
| Soft fragments | — | — | 3.00 % |
| Shale | 1.00 % | 1.00 % | 1.00 % |
| Total of all deleterious materials except mica | 5.00 % | 2.00 % | 5.00 % uncrushed, 2.00 % crushed |

For the fine aggregate grading, IS 383:2016 Table 9 places the sand in a zone and the zone fixes the mix:

| IS sieve | Zone I | Zone II | Zone III | Zone IV |
|---|---|---|---|---|
| 10 mm | 100 | 100 | 100 | 100 |
| 4.75 mm | 90–100 | 90–100 | 90–100 | 95–100 |
| 2.36 mm | 60–95 | 75–100 | 85–100 | 95–100 |
| 1.18 mm | 30–70 | 55–90 | 75–100 | 90–100 |
| 600 µm | 15–34 | 35–59 | 60–79 | 80–100 |
| 300 µm | 5–20 | 8–30 | 12–40 | 15–50 |
| 150 µm | 0–10 | 0–10 | 0–10 | 0–15 |

Two notes to the table carry real weight. Note 3: as the grading becomes progressively finer, from Zone I to Zone IV, the ratio of fine to coarse aggregate should be progressively reduced. Note 4: fine aggregate conforming to Zone IV should not be used in reinforced concrete unless tests have been made to ascertain the suitability of the mix proportions. Sand that drifts from Zone II to Zone III because a new supplier was introduced is a mix change, and it is a mix change that must be recognised and recorded.

**On the cement.** The batch certificate is a starting point, not an acceptance. The plant verifies against IS 4031 — Blaine fineness, consistency, setting time, soundness — and IS 712 for chemical analysis where the source is new or the certificate is missing. A plant that has never tested a consignment of cement is a plant that has never tested whether its cement works.

**On the admixtures.** IS 5512 governs the product. IS 456 Cl. 10.3.3 governs the dosage: retarders, plasticisers and superplasticisers shall be restricted to 0.5 %, 1.0 % and 2.0 % respectively by weight of cementitious materials, unless a higher value is agreed between the manufacturer and the constructor on the basis of a performance test. Note that the dosage is measured against the cementitious materials, so a mix with fly ash or GGBS changes the denominator the operator must use.

**On the fresh concrete.** Slump by IS 1199 (Part 2), the apparatus complying with IS 7320:1974. IS 4926 Cl. 10.2.2.1 requires concrete mixes to be randomly sampled and tested for workability and, where appropriate, plastic density, temperature and air content, with corrective action taken where significant variations from target values are detected.

**On the hardened concrete.** Compression testing to IS 516 Part 1, on a machine that meets the requirements of IS 14858 — that requirement is placed on the producer directly by IS 4926 Cl. 10.3.1.1.

**The control that sits over all of it.** IS 4926 Cl. 10.1.1 requires a control system operated to provide assurance that all materials purchased and used in production conform to the Indian Standards agreed with the material supplier and the requirements of the producer's mix design and quality control procedures. A certificate from a supplier is evidence; a plant test is assurance.

**The records.** IS 4926 Cl. 13 sets what the plant must keep and for how long: records providing confirmation of the quality and quantity of concrete produced, retained for a period of at least one year, and covering batching instructions, batching records, delivery tickets, equipment calibration and plant maintenance, material purchase, usage and stocks, material certificates and test results, and the control test results. That list is the plant's minimum, not its target.

# Chapter: Batching

## Lesson: The batching cycle — the weighers, the sequence and why the order matters

Batching is a sequence of weighings, and the sequence is part of the quality. IS 456 Cl. 10.2 is the rule that everything is weighed: the quantity of both cement and aggregate shall be determined by mass, solid admixture by mass, liquid admixture by volume or mass, and water weighed or measured by volume in a calibrated tank. IS 4926 Cl. 9.1.3 says the same and adds the detail that decides whether the batching is right: aggregates shall be measured by mass, allowance being made for the free moisture content of the aggregates; the added water shall be measured by volume or by mass; a liquid chemical admixture or paste shall be measured by volume or by mass and a solid admixture by mass.

**Build-up in the hopper is the plant's slowest error.** IS 4926 Cl. 9.1.3 requires that any build-up in the hopper during the day must be tared out or allowed for in the batch weights, and Cl. 9.1.2 requires a tare adjustment of up to 10 % of the nominal capacity of the weigh scale to be provided, so that the scale can be adjusted to zero at least once each day. A cement hopper that has been filling all morning has 20 kg sitting on the walls of the weigh hopper; if that is not tared, every batch of the day carries 20 kg of cement that was never weighed and never counted. That is a 6 % error on the cement of a 350 kg mix, and it is invisible on the display because the display shows what was commanded, not what was delivered.

**The charging sequence.** The standard sequence for a central mixer is: discharge any wash-out water, charge part of the water, charge the coarse aggregate, charge the sand, charge the cement, add the balance of the water with the admixture, and mix. Three reasons:

1. *Water before cement.* A wet drum lets the aggregate enter already coated, so the cement is dispersed into a wet aggregate bed rather than pasted onto bare steel. IS 4926 Cl. 9.1.4.1 requires that any water retained in the mixing drum for washing out purposes shall be completely discharged before loading concrete materials — that wash-out water is otherwise a silent addition to the batch and a source of cement paste carry-over from the previous mix.
2. *Cement last.* Cement introduced into an empty or dry drum sticks to the blades and the drum wall, forms a hard build-up, and reduces the effective mixing volume. Adding it into a wet aggregate bed gives the cement the whole mixing time to disperse.
3. *Admixture with the water, never onto the cement.* Concentrated admixture landing on dry cement can flash-set locally. Dose the liquid into the water stream, or into the wet aggregate, after the cement is in the drum and before the last of the water.

**The mixing time.** IS 456 Cl. 10.3.1 gives two minutes as guidance, with the manufacturer's recommendation to be followed for more efficient mixers. IS 4926 Cl. 9.1.4.2 is stricter about what the clock measures: the mixing time shall be measured from the time all the materials required for the batch, including water, are in the drum of the mixer, and shall not be less than that recommended by the manufacturer; where a continuous mixing plant is used the complete mixing time shall be sufficient to ensure that the concrete is of the required uniformity. For a truck mixer, IS 4926 Cl. 9.1.4.3 requires mixing to commence from the moment when all the materials required for the batch, including water, are in the rotating drum, and for completely truck-mixed concrete mixing to continue for not less than 60 revolutions of the drum at a rate of not less than 7 revolutions per minute, with the concrete visually inspected for uniformity before it leaves the plant. Sixty revolutions at seven revolutions per minute is nearly nine minutes of mixing in the truck — and it is why a truck mixer dispatched with the drum barely turning produces concrete the customer will blame on the site.

**Accuracy, and the difference between a command and a result.** IS 456 Cl. 10.2.2 requires the accuracy of the measuring equipment to be within ±2 % of the quantity of cement weighed. IS 4926 Annex E widens that: within ±2 % for cement and mineral admixtures, and within ±3 % for aggregate, chemical admixtures and water. The tighter tolerance sits on the two materials that set the strength, because a 3 % error on the aggregate is a grading and yield question, while a 3 % error on the cement is a strength question.

**Changes mid-shift.** IS 4926 Cl. 9.1.2 requires that, when more than one type or grade of cement is used, the weighing device and the discharge screw or other parts of the transfer system shall be empty before changing from one type of cement to another, and the same applies where fly ash is batched through the cement weigh system. Automatic systems shall not commence batching until all hoppers have been emptied or tared and the scales zeroed, unless they are designed to take account of build-up. Every control on the batching console and every weigh dial or display shall be clearly labelled with its function and, where it concerns the batching of materials, the material type. A console where the operator has to remember which of six similar keys is the water is a console that will eventually add 200 kg of water to a batch.

## Lesson: Calibration — what, how often, and what the record must say

Calibration at a concrete plant is usually treated as a compliance chore. It is not. The numbers on the display are the numbers in the mix, and the mix is the strength. A weigher that reads 2 % high on the cement does not change the slump and does not change the yield; it changes the water-cement ratio, and it does so on every load of the day.

**What must be calibrated, and to what.** IS 4926 Annex E sets the limits that apply to all ready-mixed concrete plants:

| Material being measured | Batching tolerance | Minimum calibration mass |
|---|---|---|
| Cement and mineral admixtures | within ±2 % of the quantity of the constituent | 500 kg of stamped weights, or 20 % of the scale capacity for low-capacity scales |
| Aggregate, chemical admixtures and water | within ±3 % of the quantity of the constituent | as above |

Annex E also fixes the resolution of the equipment: analogue scales shall have scale increments not exceeding 5 kg for cement and mineral admixtures, 25 kg for aggregate and 2 kg for water; digital readouts shall have scale increments not exceeding 2 kg for cement and mineral admixtures, 10 kg for aggregate and 1 litre for water; preset controls shall be calibrated in increments not exceeding 5 kg for cement and mineral admixtures, 10 kg for aggregate and 2 kg for water. A hopper that can only be set to the nearest 25 kg is a hopper that cannot hold a 15 kg correction for a wet sand change.

**When the weighing equipment is calibrated.** Annex E requires all weighing and measuring equipment to be tested and calibrated over its full working range at these intervals: mechanical and knife-edge systems at least once every two months, and electrical and load-cell systems at least once every three months. It also sets two separate accuracy figures that are easy to confuse: at the time of installation or reconditioning, the accuracy of the indicated mass at any point on the scale shall be within 0.25 % of the full scale reading; at any other time during operation, the accuracy shall be within 0.50 % of the full scale reading. So a scale that was within 0.25 % at installation is allowed to drift to 0.50 % before it is out of tolerance — and it is the drift, not the error, that the annual check has to find.

**The daily and monthly routine.** The intervals above are the backstop. The routine that keeps the plant accurate is much shorter, and most of it is not in a code at all:

- *Daily.* Zero every scale at the start of the shift and record the zero (IS 4926 Cl. 9.1.2 requires the scale to be adjusted to zero at least once each day). Tare out the visible build-up in the aggregate and cement hoppers. Check that the moisture meter is reading against the day's own test. Check the admixture tank level against the day's consumption, which is the cheapest available check on the dosing pump.
- *Monthly.* Check the accuracy of the chemical admixture dispenser with a calibrated container or weigh scales — IS 4926 Cl. 9.1.2 requires this at least once a month. Check the truck mixer water meter, which must be in operational condition and properly calibrated wherever water added through it is accounted for in the total mix water.
- *Quarterly and biennially.* The formal Annex E calibration, over the full working range, by competent and trained personnel with fully documented procedures, and with special attention paid to the health and safety aspects of the calibration procedure.

**The equipment that is not weighed but is still calibration.** A plant has instruments that decide whether a load is good and none of them appear in Annex E: the slump apparatus (IS 7320:1974), the compression testing machine (IS 14858), the balance in the laboratory, the moisture meter and the timer. Each has a check interval and a record in the plant's calibration register. The common failure is that the plant calibrates the weighers meticulously and lets the moisture meter drift, because the moisture meter has no code number attached to it.

**What the record has to say.** IS 4926 Cl. 10.1.5 requires a documented calibration procedure to be in place, and calibration records to contain details of any calibration, confirmation that any required corrective action has taken place, and the signature of the designated manager for that plant. Three elements, and each one answers a different question: what was found, what was done about it, and who accepted it. A calibration sheet with only the first is a log, not a control.

**The consequence that matters.** A 2 % error on the cement of a 350 kg mix is 7 kg. At a design water-cement ratio of 0.55, that pushes the ratio to about 0.575 and takes roughly 10 % off the strength of that load. No slump test will show it, no site will see it, and the cube at 28 days will be the only place it appears. Calibration is not about the certificate; it is about the cube.

# Chapter: The mix and its release

## Lesson: Target strength, production tolerance and who authorises the mix

Two numbers in IS 456 look like the same number and are not. Confusing them is the most common error in a plant's paperwork.

**The design number.** IS 10262:2019 Cl. 4.2 sets the target mean strength for mix proportioning: f'm = fck + 1.65 S, or fck + X, whichever is higher, where S is the standard deviation of the concrete and X is a factor given in Table 1 of that standard. The mix is designed so that no more than the specified proportion of test results is likely to fall below the characteristic strength. This is a design margin, and it is generous.

**The acceptance number.** IS 456 Cl. 16.1 accepts concrete only when both of two conditions are met: the mean strength determined from any group of four consecutive test results complies with column 2 of Table 11, and any individual test result complies with column 3 of Table 11. Table 11, as amended, reads:

| Specified grade | Mean of the group of four non-overlapping consecutive test results | Individual test result |
|---|---|---|
| M15 and above | fck + 0.825 × established standard deviation (rounded off to the nearest 0.5 N/mm²), or fck + 3 N/mm², whichever is greater | fck − 3 N/mm² |
| M20 and above | fck + 0.825 × established standard deviation (rounded off to the nearest 0.5 N/mm²), or fck + 4 N/mm², whichever is greater | fck − 4 N/mm² |

**A word of caution about the printed copies.** Table 11 was revised by Amendment No. 4 to IS 456:2000, and earlier printings of the code carry the earlier form (fck + 1.65σ, or fck + 5 and fck + 6, whichever is less). If a contract specification names the earlier criterion, that contract governs the acceptance decision — but the strength register must record which form was applied. What has not changed across the amendments is the shape of the rule: the mean of a group of four, and a floor under every individual result.

**Why the two numbers differ.** The design margin (1.65σ) exists so that the concrete *usually* passes. The acceptance margin (0.825σ) is the point at which the customer stops accepting. A plant that designs to a target mean strength of fck + 1.65σ and then batches to that target is running with no margin left for anything — no moisture error, no cement variation, no weighbridge drift. The plant's job is to keep the *production* mean above the target, not merely at it.

**The tolerance is not the acceptance.** IS 456 Cl. 10.2.6 forbids substitutions in the materials used on the work, or alterations to the established proportions, except as permitted in Cl. 10.2.4 and 10.2.5, and then only with additional tests to show that the quality and strength of concrete are satisfactory. Production tolerances tell the operator what he may vary; the acceptance decision is made on the results, against the grade, by the criteria of Cl. 16.1.

**Who releases a mix for production.** The mix release is a hold point, and it belongs to a person, not to a file. A released mix should carry, in writing: the grade and the specified characteristic strength; the target mean strength and the standard deviation it was designed against; the water-cement ratio and the maximum water-cement ratio permitted by the exposure condition of IS 456 Table 5; the nominal maximum size of aggregate; the target workability and the tolerance on it; every material with its source and its test certificate; the admixture type and dosage; and the trial mix results that established the slump and the strength. The release is what makes the batch reproducible — a new operator at 2 a.m. can batch to the released mix because the released mix says what to batch.

**Who may change it.** Nobody, except through the release route. IS 4926 Cl. 11 requires that a competent person who can interpret the specified requirements and relate them to the mix design criteria shall systematically review the specification and orders supplied by the purchaser, that this review shall be formally recorded together with any modification to the specification resulting from subsequent agreed documentation, and that the plant operator shall be given the correct instructions for batching and mixing. Where mixes or materials are offered as alternatives to the requested mixes, or where there is no specification supplied by the purchaser, orders whether received verbally or in writing shall be agreed with the purchaser and the fact recorded. A verbal order at 11 p.m. is still an order, and it still has to be written down and agreed before it is batched.

**The plant's own strength control.** IS 4926 Cl. 10.3.1.1 requires a quality control system to control the strength of designed mixes to the levels required, based on random tests of the mixes forming the major proportion of production, and requires the system to include continuous analysis of the results from cube tests to compare actual with target values, together with procedures for modifying the mix proportions to correct for observed differences. A plant that records cube results and files them is not running this system; a plant that plots the actual mean against the target mean and adjusts the mix when the gap opens is.

## Lesson: The batch ticket and the production record

The batch ticket is the plant's own evidence of what went into one truck. It is the first document anybody will ask for when a cube fails, and it is the document that is most often missing.

**What the plant must record for every load.** IS 4926 Cl. 10.2.1.4 is the requirement: for each load, written, printed or graphical records shall be made of the mass of the materials batched, the estimated slump, the total amount of water added to the load, the delivery ticket number for that load, and the time the concrete was loaded into the truck. IS 4926 Cl. 4.6.3 adds that the total amount of water added to the mix shall be recorded in the production record, so that the water carried in by the aggregate and the water added at the plant are separately visible.

Those five fields are not a formality. Take them apart. *The mass of the materials batched* is what the weighers actually delivered, not what the console was set to. *The estimated slump* is the operator's read at the point of discharge, and it is the first indication that something has changed. *The total amount of water added* includes the water in the aggregate, or it does not reconcile against the design at all. *The delivery ticket number* ties the batch to the invoice and to the customer. *The time of loading* starts the two-hour clock of Chapter 4.

**The daily production record.** IS 4926 Cl. 10.1.5 requires a daily production record for the plant, including details of which customers were supplied, which mixes were supplied and which delivery dockets were dispatched, and a record of what materials were used for that day's production including water and admixture. That is the record that makes a plant's day reconstructable: the sequence of loads, the mix for each, the water for each, and the tickets.

**Reconciliation.** IS 4926 Cl. 9.4 states that the delivery ticket forms the basis of invoicing. The reconciliation chain therefore runs: batch ticket to delivery ticket, delivery ticket to daily production record, daily production record to the invoice. A plant that cannot walk that chain on a given day has a problem it will find out about from the customer rather than from itself. Check it monthly: the sum of the delivered volumes for the day against the invoiced volume, and the cement drawn from the silo against the cement in the batches.

**Yield is a quality instrument.** If a 1 m³ batch produces 1.05 m³ in the truck, the aggregate was wetter than the plant believed and the water was over-added. If a batch produces 0.96 m³, material is being retained in the mixer, the drum is being under-cleaned, or the water is short. Yield reconciliation is not a production report; it is a running check on the moisture correction, and it is the fastest way to catch a broken moisture meter or a changed stockpile.

**Retention.** IS 4926 Cl. 13 requires the records to be retained for at least one year, covering batching instructions, batching records, delivery tickets, equipment calibration and plant maintenance, materials purchase, usage and stocks, material certificates and test results, and the control test results. A plant that keeps the delivery tickets for the invoice and discards the batch tickets has kept the document that proves what was sold and thrown away the document that proves what was made.

# Chapter: Dispatch and the record trail

## Lesson: The delivery ticket, the clock and the slump at discharge

The delivery ticket is the document that crosses the boundary from the plant's liability to the customer's work. IS 4926 Cl. 9.4: immediately before discharging the concrete at the point of delivery, the producer or his representative shall provide the purchaser with a preprinted delivery ticket for each delivery of concrete, on which is printed, stamped or written the minimum information detailed in Annex G. The delivery ticket forms the basis of invoicing.

**What Annex G requires on the ticket.** The producer's depot name or number; the serial number of the ticket; the date; the truck number; the name of the purchaser; the name and location of the site; the grade or mix description of the concrete; the specified target workability; the minimum cement content, if specified; the type and grade of cement, if specified; the maximum free water-cement ratio, if specified; the nominal maximum size of aggregate; the generic type or name of any chemical and mineral admixtures included; and a statement warning the purchaser of the precautions needed when working with cement and wet concrete.

**What is added on site.** Annex G then requires five further entries to be made at the point of delivery, and this is the half of the ticket that a plant usually loses: the time of arrival on site; the time when the discharge was completed; any water or admixture added by the supplier to meet the specified workability; any extra water or admixture added at the request of the purchaser or his representative, and his signature; the pouring location; and the signature of the purchaser or his representative confirming discharge of the load.

**The two-hour clock.** IS 4926 Cl. 5.2.2.1: the general requirement is that concrete shall be discharged from the truck mixer within two hours of the loading time, although a longer period may be permitted if retarding admixtures are used, or in cool and humid weather, or when chilled concrete is produced. Cl. 5.2.2.2 fixes where the clock starts: the time of loading shall start from adding the mixing water to the dry mix of cement and aggregate, or of adding the cement to the wet aggregate, whichever is applicable. That second definition catches a surprising number of plants, because in a wet-aggregate batch the cement goes in at the last moment, and the batch may have been sitting in the hopper for an hour before that. The clock runs from the cement, not from the truck.

**The rest of the journey.** IS 4926 Cl. 5.2.1.1 requires the concrete to be transported in a truck mixer in a manner that will prevent segregation, loss of any of the ingredients or ingress of foreign matter or water and maintain the required workability, and requires the vehicle to be positioned as close as practicable to the final position of the concrete to avoid rehandling or moving it horizontally. Cl. 9.1.4.3 requires concrete in a truck mixer to be agitated during transit and re-mixed at the site for at least two minutes so that it is of the required uniformity.

**The slump at the point of discharge.** IS 4926 Cl. 6.2.1: the test for acceptance is to be performed upon the producer's delivery vehicle discharge on site or upon discharge into the purchaser's vehicle. The workability shall be within +25 mm or +1/3 of the specified value, whichever is less. Two things follow that a plant must understand. First, this is an upper bound. IS 4926 sets no lower bound on slump, because a stiff mix is not a compliance failure — but a very stiff mix is usually a mix whose workability has been lost, and that is a quality problem, not a tolerance problem. Second, the tolerance is generous in absolute terms and tight in relative ones: a specified slump of 75 mm allows 100 mm; a specified slump of 150 mm allows 175 mm.

**The thirty-minute rule that belongs to both sides.** The same clause states that if discharge from the producer's vehicle is delayed on site due to lack of preparedness on behalf of the purchaser, the responsibility passes to the purchaser after a delay of more than 30 minutes. This is the clause that decides who owns a load that has been sitting on site for two hours because the pump was not ready.

**What the plant does when the slump is out of tolerance.** The load is not made compliant by adding water — adding water makes the water-cement ratio worse and the slump tolerance worse. The plant records the reading, refuses to discharge or discharges under a written concession, and refers the decision to the engineer, because IS 4926 Cl. 6.5 requires the action to be taken in the case of non-compliance to be declared and mutually agreed between the parties. The plant's defence is the record: the batch ticket, the delivery ticket, the moisture reading of the day and the calibration certificate. Without those four documents the plant has an opinion, and an opinion is not a defence.

## Lesson: The cube log and the plant's own strength record

**Sampling at the plant.** IS 4926 Cl. 6.3.2 sets the minimum testing frequency the producer applies in the absence of a recognised industry method of production control: one sample for every 50 m³ of production, or every 50 batches, whichever is the greater frequency, unless otherwise agreed between the parties. The purchaser may require a higher frequency, and must inform the producer of that requirement before supply. Three test specimens shall be made up for each sample for testing at 28 days.

**Where the sample is taken.** IS 4926 Cl. 6.1: for the assessment of compliance of ready-mixed concrete, the point and time of sampling shall be at discharge from the producer's delivery vehicle, or from the mixer to the site, or when delivered into the purchaser's vehicle; and it is critical that the sampling procedure and equipment used enable as representative a sample as possible of the quantity of concrete delivered. A sample taken at the plant before the truck has moved represents the batch and not the delivery.

**What decides the outcome.** IS 4926 Cl. 6.3.2 is blunt about it: in all cases, the 28-day compressive strength shall alone be the criteria for acceptance or rejection of the concrete. IS 456 Cl. 15.1.1 says the same from the testing side, and permits optional tests on beams for modulus of rupture at 72 ± 2 hours, or compressive strength tests at 7 days, to be carried out in addition to the 28-day test for a quicker idea of the quality — but the value for those optional tests must be arrived at on the basis of actual testing, and they never replace the 28-day result.

**The site's frequency, for the plant's awareness.** IS 456 Cl. 15.2.2 sets the minimum frequency of sampling of concrete of each grade by the quantity of concrete in the work: 1 to 5 m³ is one sample; 6 to 15 m³ is two; 16 to 30 m³ is three; 31 to 50 m³ is four; and 51 m³ and above is four plus one additional sample for each additional 50 m³ or part thereof. The note to that clause says at least one sample shall be taken from each shift, and that where concrete is produced at a continuous production unit such as a ready-mixed concrete plant, the frequency of sampling may be agreed mutually by supplier and purchaser. Cl. 16.3 adds the limit that matters for the plant: where the mean rate of sampling is not specified, the maximum quantity of concrete that four consecutive test results represent shall be limited to 60 m³.

**What the cube log must carry.** The plant's own log is the same log the site keeps, and it should carry: the sample and cube number; the date and time of casting; the delivery ticket and truck number; the mix and grade; the batch quantities, including the total water; the volume of concrete the sample represents; the age at test; the result; the reference to the test report; and, for the plant, the moisture reading and the calibration reference for the day.

**The analysis, which is the point of the log.** A pile of cube results is not a strength record. The strength record is the analysis: the running standard deviation by grade and mix, the running mean against the target mean, and the 7-day to 28-day ratio. IS 10262:2019 Cl. 4.2.1.1 requires at least 30 test results to constitute an acceptable record for the calculation of the standard deviation, and IS 456 Cl. 9.2.4 requires the standard deviation to be brought up to date after every change of mix design and calculated separately where there have been significant changes in the materials or the equipment. A plant that tracks this can see a trend while it can still be corrected. A plant that files the cubes sees the trend in a claim.

**Keep the balance of the sample.** Retain the remaining specimens of every sample, correctly identified, until the 28-day result is known and any question about the load is closed. They are the only physical evidence that can be retested at 56 or 90 days.

## Lesson: When the result fails — the handover, the assessment and the plant's exposure

A failing cube at the plant is not the end of the story, and the plant's job in the days that follow is procedural.

**The handover comes first.** When the plant's own 28-day result does not meet the criteria of IS 456 Cl. 16.1, the plant's evidence is its record trail, and it must be assembled before anyone asks: the batch ticket for the load, the delivery ticket, the moisture readings for the shift, the calibration certificates for the weighers and the moisture meter, the delivery and discharge times, the slump readings, the admixture dosing records, and the cube identification and test reports. IS 4926 Cl. 13 already requires these to exist; the difference between a plant that can produce them in an afternoon and a plant that cannot is the difference between a documented non-conformance and a dispute.

**The sequence that follows.** IS 456 Cl. 16.4 says that where the concrete is deemed not to comply, the structural adequacy of the parts affected shall be investigated and any consequential action as needed shall be taken. The route in practice is: extend the testing — test the retained samples at 56 and 90 days, since concrete that is under-strength at 28 days because of early loading or a curing lapse frequently reaches its strength later; test the structure with non-destructive methods, calibrated against the cube results for the same concrete, because NDT on its own decides nothing; take cores where the engineer's assessment requires it; and have a qualified engineer assess the element. IS 456 Cl. 17.4.3 gives the criterion for the core test: concrete in the member represented by a core test is acceptable if the average equivalent cube strength of the cores is equal to at least 85 % of the cube strength of the grade of concrete specified for the corresponding age, and no individual core has a strength less than 75 %. Not fewer than three cores shall be tested, and the points shall be representative of the whole of the concrete concerned (Cl. 17.4.1).

**The plant's own non-conformance route.** IS 4926 Cl. 6.5 requires the action to be taken in case of non-compliance to be declared and mutually agreed upon, and Cl. 6.4 requires any additional compliance criteria the purchaser wants to be declared to the producer before supply, mutually agreed in terms of definition, tolerance, frequency of assessment, method of test and significance of the result. A plant that has not agreed those terms in advance is arguing about the rules after the load has been placed. Under a quality management system aligned to ISO 9001:2015, Cl. 8.7 requires the organisation to control non-conforming outputs, and the plant's route for a failing load should be written to mirror it: identify, contain, evaluate the cause, decide the disposition, correct and prevent, and verify.

**Where the plant's exposure actually lies.** It is not the cube. It is the gap between what the plant did and what the plant can prove. A plant with a complete trail — a moisture reading for every shift, a batch ticket for every load, a calibration record for every weigher, a delivery ticket with the discharge time and the slump on it, and a cube log that identifies every specimen — can defend a marginal load, can show that the load was within the design w/c, and can demonstrate that the failure arose at the site. A plant without that trail has the same cube and no defence. This is why the calibration routine in Chapter 2 and the delivery-ticket discipline in this chapter are not paperwork: they are the plant's liability management.

**The last record.** Whatever the outcome — the load accepted, the load rejected, the load investigated and found sound — the file is closed with a document that says what was decided, by whom, on what evidence, and what was changed so that it does not happen again. A plant that closes a non-conformance with a repair and no preventive action has not closed it; it has recorded that the same thing will happen again, and given it a reference number.
