# Publishing the AIMIP Phase 1 dataset to Hugging Face

This directory is a rerunnable workflow that assembles the AIMIP Phase 1 model submissions and
ERA5 reference data into a versioned Hugging Face dataset repository,
[`allenai/aimip-phase1-submissions`](https://huggingface.co/datasets/allenai/aimip-phase1-submissions).

The AIMIP archive is hosted by DKRZ at `s3://ai-mip` (see the [Data section of the evaluation
README](../evaluations/README.md#data)). The Hugging Face dataset is a snapshot of that archive,
published to give the manuscript a DOI-backed, immutable revision to cite and to provide a second
access route. The two coexist: DKRZ is the live archive, Hugging Face the citable snapshot.

The dataset keeps the `local_data/` layout the evaluation notebooks expect, so

```bash
hf download allenai/aimip-phase1-submissions --type dataset --local-dir local_data
```

at the repo root is enough to run `evaluations/notebooks/E1`–`E5` (or set `AIMIP_DATA_ROOT`).

## What is included

Scope is declared in [`dataset.yaml`](dataset.yaml) and is **evaluation-only**: everything the
E1–E5 notebooks on `main` read.

| Included | Not included |
|---|---|
| Ai2 ACE2.1-ERA5 (+ its dataset card and license) and ACE2.2-ERA5 | MPI-M MPI-ESM1-2-LR (CMIP6 template, CC BY-SA) |
| ArchesWeather-V2, ArchesWeatherGen-V2 | native-resolution `ERA5/mon` (used only by an example notebook) |
| DLESyM | `GPCP-SG` (not read by the notebooks) |
| Google NeuralGCM, NeuralGCM-HRD | Jupyter checkpoint directories, truncated upload leftovers |
| NVIDIA cBottle-1-3 (+ its README, data card, config) | placeholder "area for uploads" READMEs |
| UMD-PARETO MD-1p5 | |
| ERA5 1° monthly and daily reference data (`ERA5/mon_1deg_dkrz_v3`, `ERA5/day_1deg_arco`) | superseded versions: NeuralGCM and NeuralGCM-HRD `v202512*`, DLESyM `v20250825`, MD-1p5 `v20251214`, cBottle-1-3 `v20260120` and `v20260217`, ERA5 `mon_1deg` and `day_1deg` (all in `phase1-2026-09`) |
| root `LICENSE.txt` and `README.md` (dataset card) | |

About 4,060 files and 1.73 TB, each submission at the version the evaluations read. Per-group documentation is published exactly as the groups
submitted it; nothing is generated on their behalf. Small files that override or add to the
source tree live in [`assets/`](assets/) (root dataset card, root license). Per-group
documentation comes from the DKRZ store like the data, so update it there and refresh `source_dir`
(`make fetch-source`) before staging a new revision; Ai2's is maintained in the `dataset/` folder
of [ai2cm/ACE2.1-ERA5-AIMIP](https://github.com/ai2cm/ACE2.1-ERA5-AIMIP).

## Prerequisites

- The shared conda environment: `make env` (creates or updates `aimip-evaluations` from
  `../evaluations/environment.yml`, which includes `huggingface_hub[hf_xet]` and `pyyaml`).
- A Hugging Face account with write access to the `allenai` organization: `hf auth login`, then `make test-env`.
- A source tree in the `local_data` layout. `make fetch-source` syncs the in-scope prefixes from
  the DKRZ archive with `aws s3 sync` (requires the AWS CLI and access to the store); otherwise
  point `source_dir` in `dataset.yaml` at an existing mirror.
- `staging_dir` on the same filesystem as `source_dir` (the staging tree is hard links, so it
  costs no extra disk).

## Running it

```bash
make env            # once
make test-env       # imports + `hf auth whoami`
make fetch-source   # optional: materialize source_dir from DKRZ
make stage-dry      # print the plan: files and GB per submission
make stage          # hard-link source files + copy assets into staging_dir
make manifest       # sha256 of every staged file, 8 workers (~25 min) -> publish/MANIFEST.sha256
make check          # scope rules, expected totals, staged tree vs. manifest (seconds); must print CHECK OK
make create-repo    # private dataset repo
make probe          # 8.3 GB timing upload (ERA5/day_1deg_arco); note the MB/s before continuing
make upload         # runs `check`, then uploads; resumable, rerun after an interruption
make verify         # uploaded revision vs. MANIFEST.sha256 (seconds)
make publish        # flip to public
make tag TAG=phase1-YYYY-MM
```

Then generate the DOI in the dataset's **Settings → DOI** page (UI only), and commit
`MANIFEST.sha256` as the record of what that revision contains.

Run `make manifest` and `make upload` under `nohup` or `tmux`. Regenerate the manifest before
uploading a new revision: `make upload` runs `make check` first, which fails while
`MANIFEST.sha256` still describes the previous revision.

### Why the manifest

It buys two things over `hf cache verify`; neither is about catching errors the CLI would miss.

- **Speed.** `hf cache verify` hashes local files single-threaded at ~180 MB/s, about 3 hours here.
  `make manifest` uses 8 workers (~25 min) and `make verify` then compares against the sha256 the
  Hub reports per file, in seconds.
- **An attestation independent of the Hub**, committed here. For a DOI'd dataset that is the reason
  to keep it.

The CLI's check is the stronger one: it reads the bytes on disk now, while `make verify` compares
hashes taken earlier and cannot see local corruption since. Use `verify` routinely, `verify-full`
when the local tree itself is in doubt.

The manifest is **not** uploaded: one published inside the dataset describes the revision it sits
in, so any later edit strands it. That is what happened to `phase1-2026-09`, whose embedded copy
predates a dataset card edit. `make verify` ignores it.

## Small edits after publishing

Editing the root dataset card or root license does not need the staging tree. Change the file
under [`assets/`](assets/), commit it here, and push just that file:

```bash
make upload-assets FILE=README.md                      # one file
make upload-assets MSG="Refresh card and licenses"     # everything under assets/
```

Each call is one commit on the dataset's `main` branch, so do this before generating a DOI for a
revision that should include the change. `make verify` reports a mismatch for the edited file until
the staging tree and manifest are refreshed with `make stage` then `make manifest`.

## Changing the scope

Edit `dataset.yaml` (`include`, `exclude_globs`, `expected`), then rerun from `make stage`
(`stage` prunes files that dropped out of scope) through `make verify`. `make upload` mirrors the
staging tree, so files that dropped out of scope are deleted from the repo; earlier revisions and
their tags keep them. The client commits a large upload to `main` in batches: deletions go in the
first commit, additions follow as `(part N)` commits, and only the last is complete. Tag and
generate the DOI after `make verify` passes, with no other commit in between (the DOI covers the
current `main`). Generate a new DOI for revisions that should be citable on their own.

## Expectations

| Step | Rough cost |
|---|---|
| `make upload` | 2–5 h for the first upload (1.78 TB, 2026-09) from a cloud VM; measure with `make probe` first |
| `make manifest` (optional) | 30–40 min at ~1 GB/s local disk read |
| cloud egress | on the order of $150–210 for the first upload (1.78 TB leaving GCP) |

Hugging Face repository limits (checked September 2026): <100k files per repo, ≤10k entries per
folder, files <200 GB. This dataset is well inside all three (≤26 files per folder, largest file 5.4 GB).
