# Reproducing the results

Use Windows 11, 64-bit Python 3.12, Git, and native ngspice 47 for the reference workflow. The executable uses a Windows file lock. Keep all new outputs in fresh work directories. No license is provided for semiconductor model redistribution.

## 1. Install the software

Clone the public repository and install the pinned Python dependencies.

```powershell
git clone https://github.com/Treyce12/analog-circuit-optimizer.git
cd analog-circuit-optimizer
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
$env:PYTHONPATH = "src"
$env:OMP_NUM_THREADS = "1"
```

If activation is restricted, substitute `.\.venv\Scripts\python.exe` for `python`. Extract the official Windows 64-bit distribution of ngspice 47, including the DLLs and support directories, then point to its console binary. [ngspice downloads](https://ngspice.sourceforge.io/download.html)

```powershell
$env:NGSPICE_EXE = "C:\Spice64\bin\ngspice_con.exe"
& $env:NGSPICE_EXE --version
```

## 2. Obtain the experimental inputs

**Archived traces.** Download the public release asset to regenerate reports or run the archive-based tests. The restore utility checks SHA-256 before extracting only the reference DAT files into their corresponding run folders.

```powershell
New-Item -ItemType Directory -Force work | Out-Null
curl.exe --fail --location --output work/ngspice-traces-v2.zip https://github.com/Treyce12/analog-circuit-optimizer/releases/download/v2.1.0/ngspice-traces-v2.zip
python scripts/restore_traces.py work/ngspice-traces-v2.zip
```

**Simulation models.** Obtain the authorized ECEN 326 Multisim component export (`components.cir`) from the project owner or course lab. It contains CD4007 NMOS/PMOS primitives, BD135/136, 2N2222A, 2N2907A, 2N3904/3906 and the 2N7000/ON D/G/S subcircuit. The 2N7000 card carries a proprietary license notice. The repository includes top-level circuit wiring, model names, instance dimensions and a fingerprint. The exact vendor model coefficients require separate access. A generic replacement changes the experiment.

```powershell
python scripts/import_models.py "C:\licensed-inputs\components.cir"
```

The importer checks the normalized reference card block and writes ignored local include files. Recording/report inspection works without the licensed input. Running SPICE requires it. Hybrid planning sends the active circuit and its models to the configured cloud endpoint; use that mode only if permitted for your model export.

## 3. Replay the three published circuits without an LLM

```powershell
python scripts/reproduce.py replay --calls 1 17 23 --out work/reference-replay
```

This copies the archived circuit and licensed include into one fresh directory per call, invokes ngspice in batch mode, extracts all saved numerical measures, evaluates the electrical decisions and compares them against the recorded values. The comparator uses relative tolerance 1e-5 and absolute tolerance 1e-8, recursively, for numerical values. The script exits with failure on a discrepancy. Run just `--calls 1` for the baseline. For the independent local experiment, add `--experiment v2-unrestricted-count --calls 1 2 4` instead.

To inspect the underlying final-circuit invocation manually:

```powershell
New-Item -ItemType Directory work/manual-call-23
Copy-Item runs/v2-claude-30/call-23/candidate.cir, circuits/v2/device-models.inc work/manual-call-23/
Push-Location work/manual-call-23
& $env:NGSPICE_EXE -b candidate.cir
Pop-Location
```

## 4. Regenerate reports and test the installation

```powershell
python scripts/reproduce.py report --out work/hybrid-report
python scripts/reproduce.py report --experiment v2-unrestricted-count --out work/local-report
python -m unittest discover -s tests
```

Each report command reads the archived ledger and restored baseline/final traces, then writes a new comparison, iteration CSV, convergence plot and waveform/Fourier figures. Use the replay command to independently check the measurement extraction; report regeneration uses the archived metrics. The original artifacts remain in runs/.

## 5. Run a new search

The examples use CLI arguments, process environment variables and the tracked configs/v2.json. The example environment file documents keys; Python does not automatically load it. The exact recorded hybrid limits were 30 simulator calls, 40 proposal attempts and a $3 estimated API ceiling. The budget includes final replay. Duplicate proposals can consume attempts without triggering ngspice.

**Local-only.** Start and verify the reference server as described in [local inference](local_inference.md). Supply QWEN_ENDPOINT, QWEN_KEY_FILE and optionally QWEN_MODEL in this shell.

```powershell
python -m analog_optimizer.v2.run --mode local-only --calls 12 --attempts 18 --out work/new-local
```

**Hybrid.** Start the local server for worker roles. Set an Anthropic key securely in this process. For example in PowerShell 7:

```powershell
$env:ANTHROPIC_API_KEY = Read-Host "Anthropic API key" -MaskInput
$env:ANTHROPIC_MODEL = "claude-opus-5-5"
python -m analog_optimizer.v2.run --mode hybrid --calls 30 --attempts 40 --max-usd 3 --out work/new-hybrid
```

**API-only.** This publication extension routes all four language roles through the same Claude Messages adapter. It needs neither a GPU nor a llama.cpp server. Set the same Anthropic variables and ngspice path. API-only requests for workers also debit the spending ledger.

```powershell
$env:V2_CLOUD_OUTPUT_TOKENS = "4096"
python -m analog_optimizer.v2.run --mode api-only --calls 8 --attempts 10 --max-usd 3 --out work/new-api
```

Only the Anthropic cloud adapter is implemented. The default endpoint is https://api.anthropic.com/v1. ANTHROPIC_ENDPOINT may select a trusted HTTPS endpoint implementing that exact interface; no third-party compatibility was tested. The planner and worker use one cloud model in API-only mode. The selected model must match the active pricing profile. Review current input/output prices before a paid run. The local ceiling reserves estimated cost before each request and retains the reserve when usage is unavailable. Unknown usage and operator-specific billing make the local estimate distinct from an invoice. [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing)

For a deterministic software smoke test, use `--mode mock --calls 3 --attempts 1 --out work/new-smoke`. This mode uses real ngspice and deterministic agent outputs. A new model-driven optimization can follow a different trajectory even with temperature zero. For interrupted new searches, repeat the command with `--resume` and identical configuration. Replay archived files via the replay utility.

## 6. Inspect the evidence

Each experiment root contains experiment.json, result.json, selected-bom.json, proposals.jsonl, usage.jsonl, iterations.jsonl, iterations.csv, comparison.md and figures. Per-call directories contain the circuit, ngspice.log and available measurements. The release adds raw DC, AC, two loop injections, required transient, 5 mV diagnostic and swing-test traces, including partial failed calls. A new search writes equivalent outputs to its --out directory.

```powershell
Get-Content work/new-hybrid/iterations.jsonl -Wait
Get-Content work/new-hybrid/usage.jsonl -Wait
(Get-Content work/new-hybrid/usage.jsonl | ConvertFrom-Json | Measure-Object change_usd -Sum).Sum
```
