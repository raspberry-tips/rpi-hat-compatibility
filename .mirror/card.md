# Raspberry Pi HAT Compatibility

Which Raspberry Pi HATs, cases and add-on boards work together? This dataset describes **88 variants of 75 boards** from 15 manufacturers: the GPIO pins, buses and I²C addresses each one uses, whether it needs the Pi 5's PCIe, fan or PoE connector, whether it passes the GPIO header through, and where it mounts. A rules engine checks all **3,814 pairs** for conflicts. Every stated fact records how it is backed and, where possible, the URL of the manufacturer document.

- **Interactive tool:** [HAT-Check on raspberry.tips](https://raspberry.tips/en/raspberry-pi-hat-check) (German: [raspberry.tips/raspberry-pi-hat-check](https://raspberry.tips/raspberry-pi-hat-check))
- **Source repository with the rules engine:** [github.com/raspberry-tips/rpi-hat-compatibility](https://github.com/raspberry-tips/rpi-hat-compatibility)
- **Citable, versioned archive:** [doi.org/10.5281/zenodo.24691627](https://doi.org/10.5281/zenodo.24691627)

This is a mirror. The GitHub repository is the canonical source and updates first.

## Files

| File | Content |
|---|---|
| `variants.csv` | One row per board variant: category, form factor, mount position, GPIO pass-through, HAT EEPROM, Pi 5 connectors, Pi models, GPIO pins and buses used, I²C addresses, facts the manufacturer leaves open, sources |
| `pairs.csv` | One row per pair: verdict as shown in the tool (`conflict`, `warning`, `unclear`, `no_known_conflict`) and counts |
| `findings.csv` | One row per finding: severity, rule and an English explanation |
| `evidence.csv` | One row per stated fact: value, evidence type and source URL |

`variant_id` matches the tool, so `https://raspberry.tips/en/raspberry-pi-hat-check?boards=<id>,<id>` opens any pair.

## Method

- **Sources:** manufacturer product pages, documentation, datasheets, schematics and GitHub repositories, plus official device-tree overlays. No user forum posts, no third-party pinout sites.
- **Verdicts** follow the tool: across all 3,814 pairs 36 % conflict, 18 % warning, 13 % unclear, 33 % no known conflict.
- **Evidence types:** `stated` (in the manufacturer document at `source_url`, matched word for word in a stored copy), `research` (follow-up research, e.g. from a schematic), `photo` (read from the manufacturer's product photo during review), `measurement`, `derived`, and `not_stated`. The supporting passages are shown in the tool, not included here.
- **Missing data stays missing.** A fact the manufacturer doesn't state is `unknown` and produces an `unclear` finding, never a clean result. `no_known_conflict` means the rules found nothing; it is not a guarantee.
- Checked in November 2026, assuming a Raspberry Pi 5 unless a board names only older models.

## Citation

Philipp Schweizer, *Raspberry Pi HAT compatibility dataset*, raspberry.tips, 2026. DOI: [10.5281/zenodo.24691627](https://doi.org/10.5281/zenodo.24691627)

## License

Data: CC BY 4.0. Please credit "raspberry.tips" and link to the source. Code in the source repository: MIT.
