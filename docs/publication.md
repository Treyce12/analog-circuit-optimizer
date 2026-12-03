# D8 evidence and publication verification

## Deliverable inventory

| Required artifact | Authoritative location |
|---|---|
| Runtime prompts and actual system-message assembly | prompts/v2.json and src/analog_optimizer/v2/planning.py |
| Planner context, candidate validation and orchestration | src/analog_optimizer/v2/run.py, circuit.py and configs/v2.json |
| Simulator interface, measurements and deterministic checks | src/analog_optimizer/v2/measure.py, library.py, shared spice.py |
| Candidate circuits, component inventory and licensed model fingerprint | Per-call candidate.cir, circuits/v2/instances.json, inventory.json and model-fingerprint.json |
| Environment, model provenance and installation | requirements-lock.txt, .env.example, local_inference.md and reproducibility.md |
| Complete logs, proposals, API usage, errors, circuit decisions and plotted results | runs/v2-claude-30 and runs/v2-unrestricted-count |
| Raw DC, AC, return ratio and transient data | [v2.1.0 release asset](https://github.com/Treyce12/analog-circuit-optimizer/releases/tag/v2.1.0), restored into the original run layout |
| Independent final replay | Hybrid calls 17 and 23; local calls 2 and 4; scripts/reproduce.py |

D8 is reproducible **with the matching separately obtained model export**. A reviewer without that export can independently inspect the traces, check performance and regenerate figures. Authenticated read access is required for this private repository and release. No software license or third-party model rights have been inferred.

## Audit and publication boundary

The original working directory and Git history were retained as the local development backup. A fresh Git repository received an allowlisted copy, avoiding eight historical blobs with host-specific paths. A pattern scan of historical blobs found no common GitHub/Anthropic token or private-key signatures. Pattern scans do not prove absence of other secrets.

Source, configs, tests and runtime prompts retain their execution paths. The two requested V2 experiments retain their names and call numbering. The legacy LangGraph implementation remains importable. Release DAT files occupy the original relative paths after restoration. Export headers, model-card coefficients, native Multisim files, student reports, previous archives, backup scripts, development workspaces, virtual environments, dependencies, model weights and binaries stay outside Git. Public-facing replay decks replace the matching vendor card block with one local include. Host-specific project/model paths in published evidence are replaced with placeholders; numerical fields and agent decisions were preserved. The original evidence remains in the private development directory.

The 231,348,362-byte raw-trace ZIP exceeds GitHub's ordinary 100 MiB file limit and fits within the 2 GiB individual release asset limit. Its SHA-256 is `99730a8d264c74ae616b872936d9f651c082bcd372a3f95bbcf3739f1dd5f573`. [GitHub file limits](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github) · [GitHub release limits](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)

## Verification performed

- Installed the pinned requirements into a new Python 3.12 virtual environment on Windows.
- Imported the authorized reference models and checked their normalized SHA-256. Restored the release traces and regenerated the hybrid figures and comparison.
- Replayed hybrid calls 1, 17 and 23 with native ngspice 47. All three matched the archived values within the documented tolerances and reproduced the decisions.
- Ran the automated tests, including all four API-only roles through a simulated cloud transport and an explicit spending ceiling. A three-call mock-agent run exercised actual ngspice and final replay.
- The archived ledgers provide live evidence for hybrid and local-only operation. Local server setup is documented from the recorded working configuration. A fresh live local-only or paid cloud run was not required to reproduce the numerical result. API-only has no live paid validation.
