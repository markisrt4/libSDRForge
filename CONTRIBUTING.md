# Contributing to libSDRForge

Thanks for helping build libSDRForge. You can start with a documentation fix,
a repeatable test, or an improvement to an adapter you already use.

## Finding something to work on

Search the existing interfaces, implementations, examples and tests before
adding a new abstraction. Open an issue to discuss substantial design
changes. Explain the use case, affected services or hardware, and how
someone else could reproduce the result.

## Setting up a development environment

From a checkout of your feature branch, use Python 3.11 or later:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
deactivate
bash scripts/setup_quality_env.sh
bash scripts/dev_check.sh --all
```

The runtime `.venv` may use platform-specific dependencies. The separate
`.venv-quality` never inherits system packages and uses the CI-tested versions
in `requirements/quality-constraints.txt`. Use `QUALITY_PYTHON=python3.12`
when creating the environment with a specific interpreter. `--all` runs static
checks including public API documentation coverage; `--test` explicitly runs
unit tests, normally delegated to CI. `--format` applies fixes, while `--lint`
only checks. `--types`, `--docstrings`, `--docs` and `--build` select individual checks.
On Termux, install `python-numpy`, `python-scipy` and `ruff` with `pkg` before
quality setup. Only native scientific packages and their metadata are linked
into the isolated environment. Their installed versions replace the CI pins
in temporary constraints. Native Ruff is used directly and mypy uses
`--no-native-parser` while retaining strict typing. Do not modify the runtime
environment to satisfy static analysis.

A single workflow runs on pull requests, main pushes and manual dispatch.
Pytest runs on Python 3.11–3.13; static checks, packaging and Doxygen run
once on Python 3.13. Obsolete runs are cancelled. CI retains JUnit reports
and successful distribution artifacts.

## Doxygen version

Documentation checks require Doxygen 1.15.0. On Linux x86-64, the quality
setup script downloads the upstream release, checks its pinned SHA-256 digest,
and installs it inside the isolated quality environment. CI uses the same
installer. Set QUALITY_SKIP_DOXYGEN=1 for Python-only setup. On ARM and
Termux, use a trusted matching platform package or CI for documentation.
The system Doxygen package is not modified.

## A quick architecture tour

Start with the [architecture guide](docs/architecture.md) to see where
contracts, adapters and application responsibilities belong. Reuse an
existing contract when it fits the capability being added. Keep device
and service dependencies at the adapter boundary.

## Where tests belong

- `tests/` holds unattended pytest tests. Use focused unit tests for isolated
  behavior and integration tests for boundaries between real library
  components. Existing coverage includes IQ sources, demodulation, protocols, receiver lifecycle and replay.
- `component_test/` holds manual checks. See the
  [component test guide](component_test/README.md) for the command,
  prerequisites and expected result.
- `examples/` holds usage examples. Link existing scripts from the
  component test guide when the same command also verifies a real setup.

Prefer synthetic IQ or a small redistributable recording. Document source format, sample rate and frequency units. Public Python interfaces use Doxygen docstrings with @brief, @param and @return where applicable.

## Public interfaces and documentation

Annotate public Python APIs. Document inputs, units, outputs, failure
behavior and optional dependencies alongside the interface. Use Mermaid
for architecture, data flow and sequences. Update the README, relevant
design guide and affected example commands with behavior changes.

## Preparing a pull request

Work on a feature branch. Explain what changed, how to reproduce it,
which checks passed and which ones need hardware or a live service.
Remove private data and credentials from logs, preserve existing license
notices, and follow [AGENTS.md](AGENTS.md) for repository-specific checks.

After provisioning and pushing the reviewed branch, use `ci/forge open-pr --draft`
to find an existing pull request or create a draft.
