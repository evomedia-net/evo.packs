# Changelog

Notable changes to evo.packs, newest first. Each entry links the pull request that made it.

Versions have five parts, `v{major}.{rc}.{beta}.{alpha}.{build}`, and the build number
advances once per release. New changes go under Unreleased in the same pull request,
and the release moves them under its version.

## Unreleased

### Added

- **signing:** the catalog can be signed with a post-quantum key, ML-DSA-65 (FIPS 204), in `packs.json.mldsa65.sig` beside the Ed25519 `packs.json.sig`. `evopacks keygen` mints ML-DSA-65 unless `--type ed25519` is given, `evopacks sign` takes `--key` more than once so a release can carry both signatures, and `evopacks verify` checks the one that goes with the key it is given. Existing keys, signatures and releases keep working. Needs `cryptography` 47 or later

- **signing:** releases are signed with a new post-quantum key, ML-DSA-65, as well as the Ed25519 one. Its public half is in the README, and its signature, `packs.json.mldsa65.sig`, is on v0.0.0.1.3 too: that release's `packs.json` is unchanged

## v0.0.0.1.3 - 2026-12-05

### Added

- **catalog:** every pack carries a `description` a reader can use, and an `effective_as_of` date where the source states one (eCFR's "up to date as of" for the CFR packs; empty for guidance with no legal as-of date). Each document inside a pack keeps its own `date` (a letter's, a directive's, a CFR section's issue date) beside its `source_url`, the publisher's direct download link. `build --captured` now needs `--only`, because one capture date for every corpus is what stamped all 47 packs 2026-09-16 (Kelly, 2026-12-05)

### Fixed

- **dot-hazmat:** each Hazardous Materials Table entry is its own document, named first, so a question about one material reaches its row: "black carbon" now finds Carbon, animal or vegetable origin (Division 4.2, UN1361) instead of six rows of repeated column labels ([#20](https://github.com/evomedia-net/evo.packs/pull/20))
- **ecfr:** a table row that shares cells with the row above (a later packing group) keeps its columns; its values used to slide left, so the third packing group of carbon read "Identification Numbers: IB8, IP3, T1, TP33" ([#20](https://github.com/evomedia-net/evo.packs/pull/20))
- **packs:** every pack is rebuilt with its true download date: EPA, NFPA, OSHA letters and publications 2026-08-31, OSHA directives 2026-09-11, 29 CFR 2026-09-18, 49 CFR 2026-12-05 (re-collected at eCFR issue 2026-12-03). v0.0.0.1.1 and v0.0.0.1.2 said 2026-09-16 for all of them

## v0.0.0.1.2 - 2026-12-05

### Added

- **sign:** packs.json is signed and a folder can be verified, so a server with no network can tell a release from a copy ([#10](https://github.com/evomedia-net/evo.packs/pull/10))
- **dot-hazmat:** the pack ships the vocabulary 49 CFR is written in, so a plain question reaches the right sections ([#9](https://github.com/evomedia-net/evo.packs/pull/9))

### Fixed

- **dot-hazmat:** "transported", "truck", "tanker", "rail car", "bulk" and "black carbon" reach the 49 CFR words for them (transportation in commerce, cargo tank, tank car, bulk packaging, carbon black), so the hazmat transport questions Ask AI refused in testing find the regulations ([evo.ai#370](https://github.com/evomedia-net/evo.ai/issues/370))
- **osha:** the OSHA packs ship the vocabulary their corpus is written in - HAZWOPER, retrained, LOTO, HazCom and more ([#13](https://github.com/evomedia-net/evo.packs/pull/13))
- **ecfr:** CFR tables keep their rows and their column names ([#8](https://github.com/evomedia-net/evo.packs/pull/8))

### Documentation

- **paths:** the suite fails any document, twin included, that names a path on one workstation - a pack is built on one machine and installed on another, so a build-machine path means nothing to the server that reads the notes ([#16](https://github.com/evomedia-net/evo.packs/pull/16))
- **changelog:** the fleet format, evo.polaris's with no date on version headings; the .txt twins underline a third-level heading with ~ ([#15](https://github.com/evomedia-net/evo.packs/pull/15))
- **sign:** publish the release signing key's public half, so a deployment knows what to pin ([#11](https://github.com/evomedia-net/evo.packs/pull/11))
- a pack is not a regulatory format ([#6](https://github.com/evomedia-net/evo.packs/pull/6))

## v0.0.0.1.1

### Fixed

- **specs:** EPA member packs are named for their topic, not the bundle ([#4](https://github.com/evomedia-net/evo.packs/pull/4))
- **build:** packs get names a person can read, not slugs and ids ([#3](https://github.com/evomedia-net/evo.packs/pull/3))

### Maintenance

- MIT licence, and say what it does not cover ([#2](https://github.com/evomedia-net/evo.packs/pull/2))
- **ragf:** add 18 corpus retrieval smoke-test cases ([#1](https://github.com/evomedia-net/evo.packs/pull/1))

## v0.0.0.1.0

### Added

- corpus pipeline, pack builder, catalog, and freshness checker
