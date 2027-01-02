# evo.packs

Build, catalog, and freshness-check **content packs** for evo.ai — a corpus
turned into an artifact a customer installs into Ask AI in one action. The pack
system on the evo.ai side is designed in
[evomedia-net/evo.ai#191](https://github.com/evomedia-net/evo.ai/issues/191).

**A pack is not tied to a subject or a file type.** The packs built so far are
regulatory — OSHA, EPA, DOT hazmat and NFPA public material — because that is
what an air-gapped evo.ehs needs in order to answer a question that is not
about the customer's own records. Nothing in the pipeline below assumes that:
collect, extract, ocr, index, build and catalog care about documents, not about
what the documents are.

This repo is the pipeline from publisher website to installable artifact. The
corpus it produces (~33 GB of source documents) never enters git — it lives
at `$RAG_DOCS` on the build machine. What ships is text: ~1.2 GB across every
pack, embedded at install time on the customer's evo.ai.

## Pipeline

```
collect  ->  extract  ->  ocr  ->  index  ->  build  ->  catalog
                                                 \-> check (freshness, report only)
```

| Stage | Does | Writes |
| --- | --- | --- |
| `collect <source>` | Fetch one publisher's corpus, politely, resumably | `$RAG_DOCS/<corpus>/` + `manifest.csv` |
| `extract` | Text layer for every document; classify what is usable | `$RAG_DOCS/_TEXT/`, `_extraction_audit.csv` |
| `ocr` | PyMuPDF + tesseract over what extract flagged image-only | `_TEXT/` (source PDFs untouched) |
| `index` | Embed/exclusion index + cross-corpus master index | `_TEXT_DEDUPE.csv`, `MASTER-INDEX.csv` |
| `build` | One `tar.zst` + `manifest.json` per pack, `embed=yes` text only | `dist/` |
| `catalog` | `packs.json` describing every built artifact | `packs.json` |
| `check` | Has the publisher changed anything since capture? | `state/freshness_*.json` |

Every stage is idempotent and resumable. A rate-limit block or a crash costs
the remaining work, not the done work.

## Quickstart

```bash
pip install -e ".[dev]"
export RAG_DOCS=C:\path\to\RAG-Docs      # PowerShell: $env:RAG_DOCS = "C:\path\to\RAG-Docs"

evopacks collect cfr-29                  # ~1 minute, 7 API calls
evopacks collect osha-interp             # ~45 minutes at the rate osha.gov tolerates
evopacks extract
evopacks ocr                             # needs tesseract on PATH or $TESSERACT_DIR
evopacks index
evopacks build
evopacks catalog --release-base https://github.com/evomedia-net/evo.packs/releases/download/v0.0.0.1.0
evopacks sign --key <path>/evopacks-signing.pem   # the signature - see Signing below
evopacks check --due
evopacks status
```

`pdftotext` (poppler) must be on PATH for `extract`. `ocr` needs tesseract and
PyMuPDF; it deliberately does **not** use ocrmypdf, whose ghostscript
dependency could not be installed on the build machine.

## Packs

Defined in `pack-specs/*.json`. Two kinds:

- **content** — one corpus (or one EPA section), ships text
- **meta** — a bundle: `members` install with it, `recommends` are offered

| Pack | Kind | Members / corpus | Rights |
| --- | --- | --- | --- |
| `osha` | meta | `cfr-29` *(required)*, `osha-interpretations`, `osha-directives`, `osha-publications` | public domain |
| `epa` | meta | one `epa-<section>` per EPA topic section (`epa-lead`, `epa-rmp`, `epa-rcra`, …) | public domain |
| `dot-hazmat` | content | 49 CFR 171–180 | public domain |
| `nfpa-public` | content | NFPA free tip sheets, lesson plans, FPRF research | NFPA copyright, free to redistribute with attribution |

Both meta-packs `recommend` `dot-hazmat`: OSHA governs a chemical in the
workplace, EPA released or disposed, DOT in transit, and hazmat questions
surface in all three contexts.

**Not a pack, on purpose:** NFPA's licensed standards (the incorporated-by-
reference editions on archive.org). Out of scope entirely.

**Never embedded:** text from spreadsheets. 321 XLSX files were 28% of all
extracted text and are monitoring dumps, not prose. `index` flags them
`bulk-data-spreadsheet`; `build` skips them.

## Sources and the traps in each

Numbers are from the 2026-08-31 capture.

| Source | Docs | How it is enumerated | What bit us |
| --- | --- | --- | --- |
| OSHA publications | 1,269 | `/publications/all`, one `views-row` per language | Per-link `title` attribute is unreliable — the `<b lang=>` marker is the truth |
| OSHA interpretations | 5,941 | listing ∪ sitemap | Listing omits 92; **CloudFront serves page 0 for every `?page=N`** without `no-cache`; WAF blocks ~5 req/s |
| OSHA directives | 788 | listing ∪ sitemap | Listing shows only current (377); **first PDF link on every page is the site nav's osha2254.pdf** — 205 wrong copies before dedupe caught it |
| 29 / 49 CFR | 794 / 1,050 | eCFR API, per part | **HTTP 406 without `Accept-Encoding`**; titles in `<HEAD>` not `<SUBJECT>`; `173.4a` breaks numeric sort |
| EPA | 12,835 | sitemap → 9,017 EHS pages → harvested links | **Sitemap has zero PDFs**; some assets 500 without `?rev=`; legacy `http://` hosts stall workers; `nepis.epa.gov` refused (robots: 1 req/10 s) |
| NFPA public | 737 | sitemap → `/downloadable-resources/` + research pages, EN + `/es/` | PDFs under robots-disallowed `/-/media/`; fetched from an enumerated list, not crawled |

All of that is encoded in `evopacks/config.py` (per-host rate policy) and
`evopacks/http.py` (shared backoff, magic-byte checks, short timeouts).

## Rights

`rights_tier` is a required field on every pack and travels into every
manifest. Two tiers exist:

- **`public-domain`** — US federal works, 17 U.S.C. § 105. EPA, OSHA, CFR.
- **`free-redistribution`** — `nfpa-public`. Attribute NFPA; don't resell.

## Freshness

`evopacks check` runs the method each pack declares and **reports only**:

| Method | Packs | Why |
| --- | --- | --- |
| `api_date` | cfr-29, dot-hazmat | eCFR publishes `up_to_date_as_of`; a date compare |
| `manifest_hash` | osha-publications, osha-interpretations, nfpa-public | Diff the URL set — a vanished URL is a signal a hash diff never shows |
| `new_identifier` | osha-directives | A revised CPL lands under a **new number**; hash diff finds nothing |
| `harvest` | epa | EPA relocates PDFs; only a re-harvest sees it. Manual (`--run-harvest`) |

## Signing, and carrying packs to a sealed deployment

A deployment with no route to the internet cannot fetch the catalog or an
artifact. Its operator copies the files of a release instead — `packs.json`,
its signature files and the `.tar.zst` artifacts — into the evo.ai pack folder,
by whatever the site uses to carry files in: a scanned USB stick, write-once
media, a data diode
([evo.ai#242](https://github.com/evomedia-net/evo.ai/issues/242)). The folder
may hold a subset; a pack is installable when its artifact is there.

The sha256 in `packs.json` proves each artifact matches the catalog beside it.
It cannot prove the catalog came from this pipeline, because the catalog and
the artifacts travel together. **The signature does:** a signature over
the exact bytes of `packs.json`, checked by evo.ai against the public key it
pins in `EVOPACKS_PUBLIC_KEY`. Trust runs signature → catalog → each artifact's
sha256 → the manifest inside.

**The release signing key's public half** — what a deployment pins, and what
`verify` checks against. It is an ML-DSA-65 key (FIPS 204, post-quantum), and
evo.ai has it built in:

```
EVOPACKS_PUBLIC_KEY=mldsa65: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
```

The SHA-256 of that value, from `mldsa65:` to the end, is
`dbbd055a540fb566369b585a646c23667c8a1a5e9a53814a776355d5b88e9e27`.

The Ed25519 key it replaces still signs each release too, for an evo.ai from
before the change:

```
EVOPACKS_PUBLIC_KEY=FVcZNsJneDI093x+9M04gyTrlTYh+2tYn0GQCpD/dGA=
```

Releases from `v0.0.0.1.3` on carry `packs.json.mldsa65.sig` (added to that
release after it was published, with `packs.json` unchanged). Releases from
`v0.0.0.1.1` on carry `packs.json.sig` (that release was signed
after it was published; its `packs.json` is byte-for-byte the one it shipped
with). A signature by any other key is refused.

```bash
evopacks keygen --out <path outside every repo>/evopacks-signing.pem   # once per key type
evopacks catalog --release-base https://github.com/evomedia-net/evo.packs/releases/download/<tag>
evopacks sign --key <path>/evopacks-signing.pem                        # writes the signature file
gh release upload <tag> packs.json packs.json.*sig dist/*.tar.zst
```

Before carrying a folder in, check it where it was copied:

```bash
evopacks verify <folder> --public-key <base64 public key>
```

It checks the signature, then every artifact present against its sha256, and
exits non-zero on a bad signature or a mismatched artifact. A pack whose
artifact is absent is reported, not failed.

- **Two key types.** Each has its own signature file, and the key a deployment
  pins decides which one is checked:

  | Key type | Signature file | What a deployment pins |
  |---|---|---|
  | ML-DSA-65 (FIPS 204, post-quantum), what `keygen` mints | `packs.json.mldsa65.sig` | `mldsa65:` and the base64 of the 1,952-byte public key |
  | Ed25519, with `keygen --type ed25519` | `packs.json.sig` | the base64 of the 32-byte public key |

  A deployment that pins an ML-DSA-65 key never accepts the Ed25519 signature
  in its place.
- **Changing keys.** Sign a release with both keys in one command, `evopacks
  sign --key <old> --key <new>`, and every deployment can verify it, whichever
  key it pins. Re-pin the deployments one at a time, then stop signing with the
  old key. An evo.ai from before ML-DSA-65 support reads only
  `packs.json.sig`, so update it before pinning the new key.
- **Format.** A signature file is the base64 of the raw signature over the exact
  bytes of `packs.json`, on one line. Re-running `catalog` after `sign`
  invalidates the signature; sign last. A known-answer test in this repo and
  in evo.ai pins the format, so neither side can drift from the other.
- **The private key** is a PKCS#8 PEM file that lives outside every repository
  and is backed up out of band. `keygen` refuses to write inside a git working
  tree, and refuses to overwrite an existing key. Losing the key means minting
  a new one and re-pinning every deployment; leaking it means anyone can sign a
  catalog.
- **Freshness checks need the publishers' sites**, so for a sealed deployment
  `evopacks check` runs where the folder is built, not on the box.

## Layout

```
evopacks/
  config.py       $RAG_DOCS, per-host rate policy, forbidden hosts
  http.py         one polite fetch layer: backoff, cache, magic bytes
  collect/        ecfr, osha, osha_publications, epa, nfpa_public
  extract/        text (pdftotext/html/docx/xlsx), ocr (pymupdf+tesseract)
  index/          dedupe (embed index), master (MASTER-INDEX.csv)
  build/          pack (tar.zst + manifest.json), catalog (packs.json), sign (packs.json.sig)
  check/          freshness
  cli.py
pack-specs/       one JSON per pack
scripts/          md_txt.py: README.txt from README.md (the suite checks it)
ragf/             retrieval smoke-test cases for evo.ragframework
tests/            pure-function tests; no network
state/            per-run state (gitignored)
dist/             built artifacts (gitignored; published as GitHub Releases)
```

## Does the corpus actually retrieve?

Everything above measures *collection* quality — what was downloaded, what has
a text layer, what is duplicated. None of it measures whether a question gets
the right document back.

`ragf/corpus-smoke.jsonl` is 18 cases for
[evo.ragframework](https://github.com/evomedia-net/evo.ragframework), each a
question a real EHS user would ask, with a fact that is verifiably in the
corpus:

```bash
ragf validate ragf/corpus-smoke.jsonl
ragf run --adapter evoai --url http://localhost:8005 --token "$RAGF_TOKEN" \
         --tenant <tenant-uuid> --cases ragf/corpus-smoke.jsonl \
         --db results.db --label "packs v0.0.0.1.0"
```

The cases are chosen to fail loudly rather than quietly:

- **Facts, not vibes** — "10 working days" for the hepatitis B vaccine, "6 feet"
  for construction fall protection, "172.101" for the Hazardous Materials
  Table. A regex either finds it or it doesn't.
- **One case per corpus layer**, so a failure says *which* pack is not
  retrieving: rule text (`cfr-29`), interpretation letters, enforcement
  directives, EPA guidance, DOT hazmat, NFPA.
- **`interp-archived-flagged` is the important one.** It asks about a 1976
  interpretation and passes only if the answer signals the letter is archived
  and may no longer represent OSHA policy. 27% of the letters carry that
  notice; presenting one as current guidance is this corpus's main way of
  being confidently wrong.
- **`control-off-topic-gated`** asks the capital of France and expects a
  refusal — a corpus this large must not make the assistant bluff.

Run it against a tenant with the packs installed, before and after, and diff
with `ragf compare`. A pack changes retrieval for every existing question on
that tenant, so it can regress answers that work today.

## Versioning

Five segments, `v{major}.{rc}.{beta}.{alpha}.{build}` — `version.json` is
authoritative. Currently alpha. Pack artifact versions are separate and
date-stamped from the corpus capture (`2026.08.31`): a pack version names what
shipped, so two builds from one capture share a version.

## Licence

MIT — see [LICENSE](LICENSE).

That covers **this pipeline**. It does not cover the corpora it fetches:
each pack carries its own `rights_tier` and ships it in every manifest —
`public-domain` for the US federal material (EPA, OSHA, CFR, 17 U.S.C. § 105)
and `free-redistribution` for the NFPA public documents, which are NFPA
copyright, published free for redistribution with attribution and not for
resale. NFPA's licensed incorporated-by-reference standards are not
distributed here at all.
