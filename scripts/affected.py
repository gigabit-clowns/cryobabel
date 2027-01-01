# SPDX-License-Identifier: LGPL-2.1-or-later

"""Say which of build-and-test's jobs a change reaches.

    python -m scripts.affected BASE [--main | --everything]

Prints `name=value` lines for `$GITHUB_OUTPUT`: `true` or `false` for each
job, and the Python versions and extra cells of the pip matrix.

On a pull request a job runs when the change reaches what it checks, its own
definition in the workflow included. On `main` a job runs only for what it
leaves behind: the Rust caches, rebuilt when their key's inputs change, one
cell per key, and the coverage SonarQube analyses, when the code changes.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess

from scripts.changed import reaches_past

WORKFLOW = ".github/workflows/build-and-test.yml"
MANIFEST = "pyproject.toml"
PLANNERS = ("scripts/affected.py", "scripts/changed.py")
PYTHONS = ["3.10", "3.11", "3.12", "3.13", "3.14", "3.15"]
OLDEST = {"os": "ubuntu-latest", "python-version": "3.10", "extras": "oldest"}
GROUPS = [
	"test",
	"develop",
	"lint",
	"sdist",
	"docs",
	"bench",
	"coverage",
	"compare",
]
INSTALLS = {
	"lint": ["lint"],
	"pip": ["test"],
	"coverage": ["coverage", "test", "develop"],
}

CACHE_KEY = ("Cargo.toml", "Cargo.lock")
RUST = ("src/", *CACHE_KEY, "clippy.toml", "rustfmt.toml")
PACKAGE = ("src/", *CACHE_KEY, "python/", "tests/")
JOBS = ("cargo", "lint", "pip", "coverage")
BLOCKS = {
	"build_with_cargo": "cargo",
	"lint": "lint",
	"build_with_pip": "pip",
	"coverage": "coverage",
	"sonar-scan": "coverage",
	"all-checks": None,
}
JOB = re.compile(r"^ {2}([A-Za-z0-9_-]+):\s*$")
REVISION = re.compile(r"[0-9a-f]{7,40}|HEAD")


def _git(*args: str) -> str:
	return subprocess.run(
		["git", *args], capture_output=True, text=True, check=True
	).stdout


def _shown(ref: str, path: str) -> str | None:
	try:
		return _git("show", f"{ref}:{path}")
	except subprocess.CalledProcessError:
		return None


def blocks(workflow: str) -> dict[str, str]:
	"""Return a workflow's text before `jobs:`, keyed `""`, and each job's."""
	found: dict[str, list[str]] = {"": []}
	current = ""
	inside = False
	for line in workflow.splitlines():
		if line.startswith("jobs:"):
			inside = True
		elif inside and (named := JOB.match(line)):
			current = named.group(1)
			found[current] = []
		found[current].append(line)
	return {name: "\n".join(lines) for name, lines in found.items()}


def workflow_reaches(before: str | None, after: str | None) -> set[str]:
	"""Return the jobs whose definitions differ between two workflows."""
	if before is None or after is None:
		return set(JOBS)
	old, new = blocks(before), blocks(after)
	moved = {
		name
		for name in old.keys() | new.keys()
		if old.get(name) != new.get(name)
	}
	if moved - BLOCKS.keys():
		return set(JOBS)
	return {job for name in moved if (job := BLOCKS[name])}


def manifest_reaches(before: str | None, after: str | None) -> set[str]:
	"""Return the jobs two `pyproject.toml`s differ for."""
	if before is None or after is None:
		return set(INSTALLS)
	return {
		job
		for job, kept in INSTALLS.items()
		if reaches_past(before, after, [g for g in GROUPS if g not in kept])
	}


def _touches(files: list[str], paths: tuple[str, ...]) -> bool:
	return any(
		file == path or (path.endswith("/") and file.startswith(path))
		for file in files
		for path in paths
	)


def reached(files: list[str], manifest: set[str]) -> set[str]:
	"""Return the jobs whose checks the changed `files` reach."""
	jobs = set(manifest) if MANIFEST in files else set()
	if _touches(files, RUST):
		jobs |= {"cargo", "coverage"}
	if _touches(files, PACKAGE):
		jobs |= {"pip", "coverage"}
	if _touches(files, ("sonar-project.properties",)):
		jobs.add("coverage")
	if "ruff.toml" in files or any(f.endswith((".py", ".pyi")) for f in files):
		jobs.add("lint")
	return jobs


def on_main(files: list[str], code: set[str]) -> set[str]:
	"""Return the jobs a push to `main` runs: the caches and SonarQube."""
	caches = {"cargo", "pip"} if _touches(files, CACHE_KEY) else set()
	return caches | (code & {"coverage"})


def plan(jobs: set[str], full: bool) -> dict[str, str]:
	"""Return the outputs: each job, and the pip matrix's cells."""
	outputs = {job: str(job in jobs).lower() for job in JOBS}
	outputs["pythons"] = json.dumps(PYTHONS if full else PYTHONS[-1:])
	outputs["oldest"] = json.dumps([OLDEST] if full else [])
	return outputs


def since(base: str, main: bool) -> dict[str, str]:
	"""Return the outputs for the change from `base` to `HEAD`."""
	files = _git("diff", "--name-only", base, "HEAD").split()
	if _touches(files, PLANNERS) and not main:
		return plan(set(JOBS), full=True)
	manifest = manifest_reaches(
		_shown(base, MANIFEST), _shown("HEAD", MANIFEST)
	)
	code = reached(files, manifest)
	if main:
		return plan(on_main(files, code), full=False)
	workflow = workflow_reaches(
		_shown(base, WORKFLOW), _shown("HEAD", WORKFLOW)
	)
	return plan(code | workflow, full=True)


def main() -> None:
	"""Print the outputs for the change the command line names."""
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("base")
	mode = parser.add_mutually_exclusive_group()
	mode.add_argument("--main", action="store_true")
	mode.add_argument("--everything", action="store_true")
	arguments = parser.parse_args()
	if arguments.everything:
		outputs = plan(set(JOBS), full=True)
	else:
		base = arguments.base
		if not REVISION.fullmatch(base):
			parser.error(f"{base!r} is not a commit hash")
		outputs = since(base, arguments.main)
	for name, value in outputs.items():
		print(f"{name}={value}")


if __name__ == "__main__":
	main()
