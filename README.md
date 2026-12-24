# Replication package: project-declared and learned blame ignore lists and line-based ownership

This package accompanies an article by Emre Can Yılmaz on project-declared ignore revisions and line-based ownership.

The study uses a census of 435 GitHub repositories with at least 5,000 stars. It measures how honoring a repository's `.git-blame-ignore-revs` file changes `git blame` attribution and line-based ownership measures (RQ1 to RQ4). The folder `detector/` holds a detector that is trained on the project declarations and recommends which commits blame should ignore (RQ5). It is evaluated on held-out repositories and applied to 150 popular repositories that declare nothing. Version 2.1.0 adds a validation sample of 240 commits with reviewed labels.

## Contents

| Path | Content |
|---|---|
| `scripts/build_frame.py` | Enumerates GitHub repositories with at least 5,000 stars, checks for a root `.git-blame-ignore-revs` file, fetches commit and contributor counts, and applies the inclusion criteria. |
| `scripts/measure.py` | Clones one repository and measures the touched, random, and historical file samples under the four blame lanes. |
| `scripts/supplement.py` | Line-level heuristic comparison, survival of declared and matched commits, and the inputs of the later-maintenance baselines. |
| `scripts/bulk.py` | Later-commit counts without commits that touch more than 20 files. |
| `scripts/variants.py` | Reruns the declared lane with only formatter and whitespace commits, and with approximate mappings treated as unblamable. |
| `scripts/extra_lanes.py` | Measures touched files above 5,000 lines, and the `-w -M -C -C -C` lane on a subsample. |
| `scripts/github_check.py` | Compares the declared lane with the blame that the GitHub GraphQL API reports. |
| `scripts/declarations_check.py`, `scripts/unresolved.py`, `scripts/mechanism.py` | Describe the ignore files, classify inactive entries, and characterize owner changes. These steps need the clones or the GitHub API. |
| `scripts/analyze_*.py` | Compute every estimate, interval, and test reported in the article. |
| `scripts/make_numbers.py`, `scripts/figures.py` | Write the numbers, tables, and figures of the article. |
| `scripts/measurement_contract.py` | Git helpers: pinned Git runner, `.mailmap` identity normalization, ignore-file parsing. |
| `data/frame_*.json*`, `data/frame.json`, `data/study_repos.txt` | The sampling frame, the presence check, repository metadata, and the 435 included repositories. |
| `data/study/`, `data/supplement/`, `data/bulk/`, `data/variants/`, `data/extra/`, `data/github_check/` | One JSON measurement record per repository and analysis. |
| `data/analysis/` | All analysis outputs, including the intermediate files of the steps that need clones. |
| `data/category_sample.json` | The random sample of 100 commit subjects on which the commit-category rule was refined. |

## Detector study (`detector/`)

| Path | Content |
|---|---|
| `detector/configs/detector.json` | Paths, seeds, split fraction, flag rate, number of folds, and bootstrap resamples. |
| `detector/src/` | Commit features (`common.py`, `features.py`), the labeled and unlabeled pools and the repository split (`pools.py`), the size-matched unlabeled commits (`matched_pool.py`), model selection on development repositories (`develop_matched.py`), leakage checks (`leakage.py`), the blame lanes with the detected ignore list (`lanes.py`), the RQ7 sample (`rq7_frame.py`), the frozen analysis (`analyze.py`), the macro file writer (`paper_numbers.py`), and the validation sample (`human_sample.py`, with the rating page template `human_rating.template.html`). `develop.py` is an earlier design of the model selection that the final model does not use. |
| `detector/results/<run>/` | One folder per recorded run. Each holds `run.json` (commit, command, times, exit status, input checksums) and `run.log`. |
| `detector/results/analysis-final/` | Per-repository tables and `analysis.json` of the frozen analysis on the final repositories. |
| `detector/results/numbers.json`, `detector/paper/numbers.tex` | The values that the article reports for RQ5. |
| `detector/results/human-validation/` | The validation sample: the detector scores of up to 200 uniformly drawn commits per RQ5 reach repository (`rq7_scores.csv`), the drawn items with their diffs (`items.json`), the stratum of each item (`key.json`), the rating page (`rating.html`), the reviewed labels (`labels.json`), the shares per stratum (`analysis.json`), and the macros (`numbers_validation.tex`). |

RQ5 of the article has three parts: ranking (detection on 162 held-out repositories, primary measure size-matched PU-AUC), attribution (recovery and reassignment of the detected list against `-w` and `-w -M -C` on the same repositories), and reach (the detected list in 150 repositories without an ignore file). The ranking, the attribution, and the two ablations are planned, the reach is descriptive. The folder and key names `rq5`, `rq6`, and `rq7` refer to these three parts. Every other analysis is exploratory, and so is the validation sample, which was drawn after the final evaluation.

| RQ | Label | Result files | Macros |
|---|---|---|---|
| RQ5 ranking | planned | `detector/results/analysis-final/analysis.json` (`rq5`), `rq5_repo.csv` | `\DetMatched*`, `\DetUniform*`, `\DetRecall*`, `\DetFlagged*` |
| RQ5 attribution | planned | `detector/results/rq6-final/`, `analysis.json` (`rq6`), `rq6_repo.csv` | `\DetSix*` |
| RQ5 reach | planned (descriptive) | `detector/results/rq7-final/`, `analysis.json` (`rq7`), `rq7_repo.csv` | `\DetSeven*` |
| RQ5 ranking checks (pooled measures, logistic regression, subsets, flag rates, content of flagged commits, label shuffles) | exploratory | `detector/results/exploratory/rq5-checks/summary.json` | `\DetX*` |
| RQ5 attribution with keyword and size lists | exploratory | `detector/results/exploratory/rq6-lists/`, `rq6-lists-tests/tests.json` | `\DetXList*` |
| Validation sample (four strata, 240 commits) | exploratory | `detector/results/human-validation/analysis.json` | `\Val*` |

To suggest an ignore file for another repository with the frozen detector, run `python src/suggest.py /path/to/repo > .git-blame-ignore-revs` in `detector/` with the packages of `detector/requirements.txt`. The script prints each flagged commit with its date, author, and subject as a comment. Review the list before you commit it.

To rebuild the RQ5 numbers from the deposited result files, run `make numbers` in `detector/` (minutes; needs only the files in this package). `make validation` rebuilds the shares of the validation sample from `labels.json`. `make reproduce` reruns the blame lanes of the final evaluation. It needs the clones of the 162 final and 150 reach repositories (about 140 GB) and takes several hours.

The validation sample has four strata: commits that the detector flags (A, 100) and does not flag (B, 40) among the uniformly drawn commits of the reach repositories, declared commits of the final repositories (C, 50), and unlabeled commits of the final repositories that the detector flags (D, 50). `python src/human_sample.py score`, `draw`, and `page` redraw the sample and need the same clones. The rating page shows each commit with its subject, statistics, and diff, in random order and without stratum or score. Each commit is labeled mechanical, mixed, not mechanical, or unsure. A language model (Claude Opus 5.6) proposed a label for each commit from the rating page alone. The author reviewed every proposal and decided each label.

## Privacy

Developer identities are normalized with each repository's `.mailmap` and replaced by SHA-256 hashes computed together with the repository name, and file paths are stored as hashes. Commit hashes and commit subject lines of the public repositories are kept, because they identify the declared commits.

## Requirements

- Python 3.13 with the packages in `requirements.txt` (`pip install -r requirements.txt`).
- For re-running the measurements only: Git 2.55.0, the GitHub CLI `gh` logged in, and about 150 GB of disk space for the clones. The scripts call Git at `/opt/homebrew/bin/git`; change the path in `scripts/measure.py` and `scripts/measurement_contract.py` if needed.

## Reproduce the results

For RQ1 to RQ4, to recompute every number, table, and figure from the stored measurements, run:

```
./run_all.sh
```

The run takes a few minutes and writes `output/numbers.tex`, `output/tables/`, and `output/figures/`. The macro values in `output/numbers.tex` are the numbers reported in the article.

To rebuild the frame and re-run every measurement as well, run `./run_all.sh --measure`. This clones all repositories and takes days. GitHub repositories change over time, so a new run measures newer revisions than the stored records, which were collected on 1 October 2026.

## License

The package supports derived replay: it regenerates every number, table, and figure from the deposited measurement records. The measurement scripts are included for end-to-end reruns, but repositories change over time.

Code: MIT License (`LICENSE`). Data: Creative Commons Attribution 4.0 International (`LICENSE-DATA`).
