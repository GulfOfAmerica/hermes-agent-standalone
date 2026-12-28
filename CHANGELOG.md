# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.15.0] - 2026-12-28

### Changed

- `hermes_cli.__version__` now reports `0.15.0` and `__release_date__` is `2026.12.28`, matching the v0.15.0 release (previously `0.14.0`). `hermes --version` therefore prints `Hermes Agent v0.15.0 (2026.12.28)`.
- `hermes doctor --json` reports the in-tree version from `hermes_cli.__version__` instead of the installed distribution metadata, which could be stale or come from a different checkout. Installed metadata is still used as a fallback if the in-tree version is unavailable.
- The version in `pyproject.toml` is unchanged (still `0.13.0`) because `uv.lock` is frozen and must not be modified.

### Added

- `hermes doctor --json --output PATH` writes the JSON diagnostics report to `PATH` instead of stdout.
- `hermes doctor --json --output PATH --force` allows overwriting an existing report file.

### Fixed

- `hermes doctor --json --output PATH` refuses to overwrite an existing file unless `--force` is given, and exits with code 2. A missing output directory, a directory given as the output path, or a permission error also exits with code 2 and a clear message.
- `hermes doctor --output PATH` without `--json` is rejected with exit code 2.
- `hermes logs -n` / `--lines` values below 1 are rejected with exit code 2 instead of being interpreted as a tail offset.
