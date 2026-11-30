# Raspberry Pi HAT compatibility dataset

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24691627.svg)](https://doi.org/10.5281/zenodo.24691627)

Which Raspberry Pi HATs, cases and add-on boards can be used together? This dataset describes 88 variants of
75 boards from 15 manufacturers: which GPIO pins, buses, I²C addresses and Pi 5 connectors (PCIe, fan, PoE) each
one uses, whether it passes the GPIO header through, and where it mounts. A rules engine checks all 3,814 pairs
for conflicts. Every stated fact records how it is backed and, where possible, the URL of the manufacturer
document it comes from.

Interactive version: [HAT-Check on raspberry.tips](https://raspberry.tips/en/raspberry-pi-hat-check) · German:
[raspberry.tips/raspberry-pi-hat-check](https://raspberry.tips/raspberry-pi-hat-check). The tool also shows the
supporting passages from the manufacturers' documents; they are not part of this dataset.

Mirrors: [Hugging Face](https://huggingface.co/datasets/raspberry-tips/raspberry-pi-hat-compatibility) · [Kaggle](https://www.kaggle.com/datasets/philippschweizer/raspberry-pi-hat-compatibility). This repository stays the canonical source and updates first.

## Files

| File | Content |
|---|---|
| `data/variants.csv` | One row per board variant: category, form factor, mount position, GPIO pass-through, HAT EEPROM, Pi 5 connectors, Pi models, GPIO pins and buses used, I²C addresses, facts the manufacturer leaves open, sources |
| `data/pairs.csv` | One row per pair of variants (3,814): verdict and number of conflicts, warnings, unclear points and footnotes |
| `data/findings.csv` | One row per finding (6,541): severity, rule, whether it affects the verdict, English explanation |
| `data/evidence.csv` | One row per stated fact (2,391): value, evidence type and source URL |
| `data/raw/<board>.json` | Full data per board as used by the rules engine |
| `scripts/conflicts.py` | Rules engine (`python scripts/conflicts.py data/raw pairs.json`) |

`variant_id` is the same id the tool uses, so `https://raspberry.tips/en/raspberry-pi-hat-check?boards=<id>,<id>`
opens a pair directly. Each row in `pairs.csv` contains that link, and its `verdict` is the one the tool shows.

## How the data was collected

- **Sources:** manufacturer product pages, documentation, datasheets, schematics and GitHub repositories,
  official device-tree overlays (raspberrypi/linux), the Meshtastic project for the Meshtastic HATs, a chip
  datasheet where the board's documentation refers to it, and archived copies of manufacturer pages. One fact
  comes from a moderator's answer on SunFounder's own forum. User forum posts and third-party pinout sites are
  not used.
- **Extraction:** the facts were extracted from stored copies of these sources with a language model, each with
  a supporting passage. Every passage was then checked against the stored source text; facts whose passage could
  not be found were removed or re-researched.
- **Review:** six fact-check rounds on random samples of tool verdicts, plus targeted research for gaps.
- **Checked:** November 2026, assuming a Raspberry Pi 5 unless a board names only older models.

### Evidence types (`evidence.csv`)

| `evidence_type` | Rows | Meaning |
|---|---:|---|
| `stated` | 1,694 | Stated in the manufacturer document at `source_url`; the supporting passage was matched word for word in a stored copy |
| `not_stated` | 535 | The manufacturer's sources don't state this; value is `unknown` |
| `research` | 115 | From follow-up research or a fact-check (e.g. read from a schematic or the manufacturer's example code), not matched word for word; where `source_url` is empty, the source is among the board's `sources` in `variants.csv` |
| `photo` | 37 | Read from the manufacturer's product photo during review |
| `measurement` | 8 | Our own measurement |
| `derived` | 2 | Derived from other stated facts (e.g. a Raspberry Pi 4 case has no Pi 5 PCIe connector) |

## Missing data stays missing

`unknown` is never treated as "fits". When a fact that matters for a pair isn't stated, the pair gets an
`unclear` finding instead of a clean result. `variants.csv` lists the open points per variant in
`unknown_fields`. Two kinds of gaps don't change the verdict and are only footnotes, as in the tool: an unknown
HAT+ class and an unknown mount position (`affects_verdict = false` in `findings.csv`).

Verdicts across all 3,814 pairs:

| `verdict` | Pairs | Share |
|---|---:|---:|
| `conflict` (won't work as stated) | 1,382 | 36.2 % |
| `warning` (works with changes, e.g. jumper, other slot, optional feature off) | 692 | 18.1 % |
| `unclear` (a fact that matters isn't stated) | 493 | 12.9 % |
| `no_known_conflict` | 1,247 | 32.7 % |

`no_known_conflict` means the rules found nothing. It is not a guarantee: mechanical fit (height, cooler), power
budget and software are only covered where the manufacturer states them.

## Rules

`scripts/conflicts.py` checks each pair for: the single PCIe, fan and PoE connectors of the Pi 5; the same GPIO
pin used by both boards; exclusive buses (I²S, UART); SPI chip selects; I²C address clashes; boards stacked on the
header without pass-through; two boards mounted under the Pi; two standard HATs with ID EEPROMs; Pi model
mismatches; cases and the boards that fit inside them. The field `source_mentions` records whether the
manufacturer's sources mention a topic at all (PCIe, fan, PoE, I²S, UART); the engine uses it to tell "not
stated" from "not relevant". The source documents themselves are not part of this repository.

## Citation

Philipp Schweizer, "Raspberry Pi HAT compatibility dataset", raspberry.tips, November 2026.
DOI: [10.5281/zenodo.24691627](https://doi.org/10.5281/zenodo.24691627) (always resolves to the latest version). See `CITATION.cff`.

## Licence

Data CC BY 4.0, code MIT — see `LICENSE`.
