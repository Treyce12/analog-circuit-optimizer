# Analog Circuit Optimizer

A four-agent Python framework for designing and evaluating analog amplifiers with ngspice. The first application is the Texas A&M ECEN 326 two-stage differential amplifier. In the recorded hybrid experiment, the selected circuit reduced **driven internal dissipation by 34.08%** and raised **open-loop bandwidth from 678 Hz to 234.66 kHz**. Independent replay passed all eight numerical electrical checks.

## Experimental results

The hand-design baseline is an ngspice reconstruction of a Multisim schematic. The optimized circuit uses a CD4007 differential input stage, a compensated BJT driver/output stage, a 4.5 V supply and 24 parallel output transistors. Python measures the voltage across the actual grounded 8 Ω load.

| Measurement | Reconstructed baseline · call 1 | Selected design · call 17 |
|---|---:|---:|
| Open-loop gain at 10 kHz | 115.71 V/V | 34.10 V/V |
| Minimum input resistance, 100 Hz–100 kHz | 220.51 kΩ | 250.75 kΩ |
| Open-loop −3 dB bandwidth | 678 Hz | 234.66 kHz |
| Symmetric swing at 500 mV peak, 10 kHz | 1.992 V peak | 2.083 V peak |
| Strongest harmonic, H2–H9 | −66.65 dBc | −59.98 dBc |
| THD | 0.0648% | 0.1276% |
| Shared rail | 5 V | 4.5 V |
| Driven supply power | 1.631 W | 1.308 W |
| Driven internal dissipation | 602.80 mW | 397.35 mW |

Claude made 40 proposal attempts. Python launched ngspice 23 times, including four timeouts and the final verification at call 23. Driven supply power fell 19.85% and open-loop bandwidth increased about 346-fold. See the [full comparison](runs/v2-claude-30/comparison.md), [iteration ledger](runs/v2-claude-30/iterations.csv) and [independent replay measurements](runs/v2-claude-30/call-23/measurements.json).

![Driven amplifier and rail power, with electrical constraint counts by simulator invocation](runs/v2-claude-30/convergence.png)

![Final replay showing differential and closed-loop gain, input impedance, load waveform and harmonics](runs/v2-claude-30/call-23/evidence.png)

## Architecture and objective

The Omega-inspired workflow gives four roles distinct responsibilities and returns rejected designs and measurements to the planner. V2 uses a bounded Python loop. The legacy V1 entry point uses LangGraph.

```mermaid
flowchart LR
    P["Claude planner · specifications and candidate"] --> V["Python · validate components and topology"]
    V --> S["Simulation · Python runs ngspice; Qwen diagnoses"]
    S --> C["Critic · Python verifies; Qwen interprets"]
    C --> R["Reporting · Qwen observations, Python logs and plots"]
    R -->|History, failures and trade-offs| P
    R --> F["Independent fixed-design replay"]
    L["Local llama.cpp server"] -. Qwen .-> S
    L -.-> C
    L -.-> R
```

The optimizer prioritizes electrical feasibility and device limits, then minimizes average internal dissipation. It sums driven stage supply powers, adds input power, and subtracts power absorbed by the external load, including its DC term. The comparison reports supply and load power separately.

## Reproducing the Results

**Fastest verification:** replay the archived netlists with Python 3.12 and native ngspice 47. No GPU, LLM or API credits are required. Exact simulation requires a separately licensed reference semiconductor export. The archived measurements and plots can also be inspected and regenerated without that export.

```powershell
git clone https://github.com/Treyce12/analog-circuit-optimizer.git
cd analog-circuit-optimizer
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
$env:PYTHONPATH = "src"
$env:NGSPICE_EXE = "C:\Spice64\bin\ngspice_con.exe"
.\.venv\Scripts\python.exe scripts/import_models.py "C:\path\to\components.cir"
.\.venv\Scripts\python.exe scripts/reproduce.py replay --calls 1 17 23 --out work/reference
```

| Mode | Planner | Worker observations | Required services |
|---|---|---|---|
| Fixed replay | Archived candidate | Archived decisions checked by Python | ngspice |
| Local-only | Qwen or compatible local model | Same local model | llama.cpp + ngspice |
| Hybrid · primary experiment | Claude Opus 5.5 | Local Qwen | Anthropic + llama.cpp + ngspice |
| API-only · publication extension | Claude | Claude | Anthropic + ngspice |

New LLM searches can propose different candidates. For complete launch, spending, replay, report generation and test commands, see [reproducibility](docs/reproducibility.md). The [local inference guide](docs/local_inference.md) includes pinned downloads and SHA-256 hashes. The [separate local experiment](runs/v2-unrestricted-count/comparison.md) has its own baseline, history and replay.

## Engineering limits

The 24-output-device simulation assumes identical current sharing. Physical operation, matching, thermal derating and safe operating area remain unverified. Distortion increased and differential gain, CMRR and stability margin decreased. The ideal-rail power accounting excludes regulator losses. The historical physical prototype produced no valid AC waveform. [Engineering assessment](docs/engineering_assessment.md)

## Repository map

| Path | Contents |
|---|---|
| `src/analog_optimizer/v2/` | Active orchestrator, circuit assembly, measurement, component verification and reporting |
| `src/analog_optimizer/` | Shared providers and ngspice helpers, plus the preserved V1 loop |
| `configs/`, `prompts/`, `circuits/` | Design space, actual role prompts, inventory, model-import metadata and baseline template |
| `runs/v2-claude-30/`, `runs/v2-unrestricted-count/` | Distinct recorded experiments, per-call circuits, metrics, logs and figures |
| `scripts/`, `tests/`, `docs/` | Replay and archive utilities, automated tests, setup and verification |

No software or model redistribution license is granted by this repository. [D8 checklist and publication record](docs/publication.md)

## Contributors

- **Treyce Tiemann** — Multi-agent AI architecture, Python orchestration, automated SPICE simulation, circuit optimization, and numerical verification.
- **Cameron Harrison** — Original amplifier design, Multisim simulations, circuit implementation, and laboratory testing.

Developed for ECEN 326 at Texas A&M University, Fall 2026.
