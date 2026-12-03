# Engineering assessment

The primary experiment used a reconstructed hand amplifier as its electrical reference. The previous Multisim report measured about 294 kHz on the **closed-loop** output response. The reference ngspice model measures 678 Hz differential open-loop bandwidth, and its closed-loop bandwidth is 295.94 kHz. The new 234.66 kHz result is the measured open-loop half-power crossing, not the optimized closed-loop bandwidth of 1.791 MHz.

## What changed

The hybrid search retained a MOS differential input stage and changed the stage loading, local feedback, Miller compensation and output drive. The selected 4.5 V design uses 24 parallel output transistors. Component count is informational. Local feedback reduces excess gain and raises the open-loop pole. The 10 kHz open-loop gain fell from 115.71 to 34.10 V/V while remaining above the required gain. The selected input resistance exceeds 250 kΩ. [Selected design and BOM](../runs/v2-claude-30/selected-bom.json)

The independent replay at the required 500 mV peak, 10 kHz input produced 2.083 V peak symmetric swing. H2–H9 in that same transient yielded 0.1276% THD. The strongest harmonic was −59.98 dBc, below the −30 dBc limit. A separate larger-input swing test and a 5 mV diagnostic have their own traces. Substituting either trace into the required distortion calculation would change the test conditions.

## Tradeoffs and failure handling

Reducing the driven internal dissipation from 602.80 to 397.35 mW came with measurable costs. Matched-model CMRR fell from 111.55 to 66.30 dB. Phase margin fell from 77.85° to 46.10°, only 1.10° above the project's engineering screen. Gain margin declined from 34.98 to 10.54 dB, and THD nearly doubled. The nominal result supports component and temperature corner testing before any hardware performance claim. Parallel output devices introduce current-sharing and thermal questions that an identical-model simulation cannot resolve.

Calls 9, 11, 15 and 21 timed out. Their partial evidence is archived. Duplicate candidates and rejected proposals appear in the proposal history and consume proposal budget. No timeout was awarded passing measurements. The final comparison uses the independently repeated call 17 design. The complete record includes agent observations as generated, including mistaken physical interpretations. Python's measured values and constraint checks determine the verdict. [Proposal history](../runs/v2-claude-30/proposals.jsonl) · [Run assessment](../runs/v2-claude-30/assessment.md)

## Measurement boundary

The output drives a grounded 8 Ω resistor, so DC load power is significant. Python reports internal dissipation as supply plus signal-input power less external load power. Supply power includes the DC load contribution. The ideal stage rails omit regulator losses. The original physical prototype produced no valid AC output; it cannot validate the optimized design. A reported instructor exception permits the hybrid MOS/BJT topology. Full device thermal verification, measured matching and a working hardware demonstration remain open.
