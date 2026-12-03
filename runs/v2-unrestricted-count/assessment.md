# Engineering assessment

The selected design is {'stage': 'sink', 'pair': 'CD4007', 'driver': '3906', 'parallel': 2, 'cm_pf': 10, 'rb': 10000, 'r2': 100000, 'r3': 1000, 'r1': 330, 'rsense': 3300, 're': 0.22, 'deg': 0, 'local_rf': 68000, 'rg': 220000, 'rf': 1080000, 'front': 4.75, 'rail': 4.75, 'output_family': 'BD135/136'}. Its independently measured open-loop bandwidth is 231168.0 Hz. The separate closed-loop measurement is 1703311.6 Hz.

The selected required 500 mV run produced 2.0857 V of symmetric excursion. The separate capability test used 0.5500 V peak input. Only the required waveform supplied H2–H9 and THD.

The numerical verifier found these failed electrical checks: []. Physical matching, temperatures, operating area and laboratory results remain unverified.

The planner's recorded reason for selecting the trial was: Seed 2 uses 10pF CM and 68k local RF to boost bandwidth while lowering rail to 4.75V for headroom, matching prior evidence of >200kHz.
Critic observation: The design is electrically feasible with a phase margin of 55.9 degrees and a gain margin of 20.3 dB, but the closed-loop bandwidth (1.70 MHz) is significantly higher than the open-loop bandwidth (231 kHz), indicating a potential stability risk or simulation artifact in the feedback loop analysis. The output swing is limited to 2.11 V, which is low for a 4.75 V rail, suggesting headroom loss in the output stage or biasing. The component thermal and laboratory performance are unverified, and full compliance is false due to these unverified states and the low swing. The tradeoff is between the 1

Invalid simulator calls: []. Non-dominated calls: [2, 3]. A timeout supplies no passing metrics.

The historical V1 critic mistook the tail-bias resistor for the main feedback resistor. V2 supplies the component map and active netlist. The generator fixes the 8 Ω load, topology connections and test conditions. The planner can still give an incorrect physical explanation for a valid component change. Numeric verdicts use saved simulator traces.

D1 architecture and additional manual engineering checks are in docs/v2.md. D2 exact rules and values are in experiment.json. D3 is iterations.csv and iterations.jsonl. D4 is convergence.png. D5 is comparison.md. D6 is the final call directory. Reproduction instructions and source files accompany the package.
