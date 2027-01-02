# Continuous integration

| Workflow | When | Does |
|---|---|---|
| `ci.yml` | PRs, pushes to `main` that touch code, a release, on demand | `changes` decides which jobs run; `all-checks` sums them up |
| `codeql.yml` | PRs, `main`, Mondays | CodeQL over the workflows, Python and Rust, without a build |
| `release.yml` | `vX.Y.Z` tags | `ci.yml` on the tag, then PyPI, the GitHub release's files and GitHub Pages |
| `new-release.yml` | on demand, `patch`, `minor` or `major` | raises the version, tags, and makes the GitHub release from the changelog |
| `compare.yml` | on demand | the starfile/starfile-rs comparison |
| `keep-caches-warm.yml` | every morning, and on a change to itself | reads every Rust cache so none expires |
| `clean-up-caches.yml` | after a workflow that writes caches runs on `main`, on demand | deletes the caches a newer one replaced |

A second push to a pull request cancels the run in flight; runs on `main`
are grouped by commit, so none cancels another.

`All checks` is the required check. CodeQL is required through the
ruleset's code scanning rule instead.

A version tag is `vX.Y.Z`, digits only; the workflows' filters take no
other. The `github-pages` environment deploys from `main` and from tags
matching `v[0-9]*.[0-9]*.[0-9]*`, the closest its patterns come.

## ci

| Job | Does |
|---|---|
| `lint` | `ruff check .`, `ruff format --check .`, complexipy (≤ 7) and `mypy`, once, from the `lint` group without building the crate |
| `build_with_cargo` | `cargo fmt --check`, clippy at `-D warnings`, `cargo build`, `cargo test`, `--locked`, on Linux, macOS and Windows |
| `build_with_pip` | `pip install . --group test` and `pytest`, three platforms × Python 3.10–3.15 |
| `coverage` | `cargo llvm-cov` over the Rust tests and the Python ones, through an instrumented editable install, so `lib.rs` is measured; `pytest --cov`; clippy as JSON |
| `sonar-scan` | hands the three reports to SonarQube Cloud and waits for the quality gate; not on a tag |
| `benchmarks` | CodSpeed, below |
| `documentation` | the Python (pdoc) and Rust (`cargo doc`) references; on a tag, the site for Pages |
| `sdist`, `wheels` | the distributions, below |
| `development` | on a push to `main`, replaces the `development` prerelease with the wheels |
| `all-checks` | the one required check: fails if a job that ran failed or was cancelled |

`changes` runs `scripts/affected.py`, which compares the change with its
base:

- **Pull request:** a job runs when the change reaches what it checks. That
  covers its files (Rust, the package and its tests, Python sources,
  `pyproject.toml` outside the groups it does not install, the tools'
  configuration, the docs' sources, the benchmarks) and its own block in
  the workflow. `sdist` and `wheels` run for the packaging alone:
  `Cargo.toml`, `Cargo.lock`, `LICENSE`, the `sdist` and `test` groups. A change before `jobs:`,
  to `changes`, or to the script itself runs everything. A job that runs
  runs its whole matrix.
- **Push to `main`:** only what a run leaves behind. `build_with_cargo`, and
  `build_with_pip` on 3.15 alone, run when `Cargo.toml` or `Cargo.lock`
  change, since those are the Rust caches' key, and so does
  `documentation`. `coverage`, `sonar-scan` and `benchmarks` run when the
  code changes, and `sdist`, `wheels` and `development` when what the
  package ships does. A new stable `rustc` also changes the key, and
  its caches are written at the next change to `Cargo.lock`.
- **On demand, or a release's tag:** everything.

- One extra cell, Linux on 3.10, installs the **floor** of every range
  (pyarrow, polars, pandas, numpy) instead of the newest.
- `fail-fast` is on: one failing cell cancels the rest. The Rust build is
  cached per platform; the pip job sets `CARGO_TARGET_DIR` so maturin's
  build is cached.
- Only `main` writes caches: `rust-cache` through `save-if`, CodSpeed's
  instruments through `cache-instruments`. A pull request restores main's Rust
  caches and installs the instruments itself.
- Actions are pinned by digest except the organisation's own, taken from
  `main`. Renovate updates the rest with a 14-day minimum release age and
  turns on auto-merge, which still waits on the checks and a code-owner
  review.
- The Rust toolchain follows stable, so a new clippy can fail an untouched
  build.

## Static analysis

SonarQube Cloud runs from CI (automatic analysis is off: it cannot read Rust
or coverage). `sonar-project.properties` lists the sources, the tests, the
three report paths, `sonar.python.version=3.10`, excludes `scripts/` from
coverage, and turns off Sonar's own clippy run, since `coverage` already
produced it.

Findings accepted in the SonarQube interface rather than fixed: the missing
lock file and the free resolution of `pip install . --group test`.

## Benchmarks

CodSpeed runs `pytest benchmarks --codspeed` over 100 000 generated rows
under CPU simulation, which leaves out system calls: I/O-heavy benchmarks
are understated, and `scripts/compare.py` is what measures wall time.
`CRYOGLOT_BENCH_ROWS` changes the size locally. The tools install from pinned
wheels and the package from a wheel maturin builds, with `--no-deps`.

`compare.yml` runs `python -m scripts.compare`, which reads and writes ten million rows here and in
starfile and starfile-rs; `--measure memory` reports peak memory, each
operation in a process of its own; `--svg` redraws the README's charts.

## Release

The sdist is built first and every wheel from it, so the sdist is proven to
build. Wheels are abi3 from 3.10, tested by cibuildwheel on 3.10–3.14.

`release.yml` calls `ci.yml` on the tag's commit, so what is published is
what was tested. It then publishes to PyPI by trusted publishing, through
the `pypi` environment, attaches the distributions to the tag's GitHub
release and deploys the site to GitHub Pages. It grants `ci.yml`
`contents: write` and `id-token: write`, because a called workflow may not
ask for more than its caller allows, even in a job that is skipped.

`new-release.yml`, run on `main`, raises the part of the version it is
given in `Cargo.toml` and `Cargo.lock`, moves `CHANGELOG.md` into the notes
of the release and empties it, and pushes that commit and its tag to `main`
as the W2W app, which the ruleset lets past. A tag pushed by the app, unlike
one pushed with `GITHUB_TOKEN`, starts `release.yml`.
An empty changelog stops it before anything changes.
