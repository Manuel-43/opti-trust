# OptiTrust

**Optical screening for counterfeit electronic parts, with tamper-evident inspection records.**

Counterfeit chips (recycled parts that have been sanded, re-coated and re-marked, then sold as new) end up in cars, aircraft, medical and defense systems. Visual inspection is the first and cheapest screening step, but it depends on the inspector's eye. OptiTrust makes that step **measurable and repeatable** using controlled lighting physics, and **auditable** using signed, hash-chained records.

> Status: early development (started December 2026). The pipeline is tested on synthetic data. Results on real parts will be added as they are collected.!

![OptiTrust imaging rig: camera above the part, with raking light, cross-polarizers and a 365 nm UV source](docs/imaging-rig.png)

### Demo on synthetic data

![Synthetic demo: suspect scores, trade-off curve and strongest signals](docs/synthetic-demo.png)

*These results come from simulated parts, used to test the pipeline. They are not real-world accuracy. Results on real chips will replace this chart.*


## How it works

1. **Four lighting modes per part**, each revealing a different signature:
   | Mode | What it reveals |
   |---|---|
   | Brightfield (diffuse white) | Overall finish and marking quality |
   | Raking light (low angle) | Surface texture. Sanding leaves aligned scratches, while factory moulding texture is random |
   | Cross-polarized | Removes glare, isolating the coating itself. Comparing it with brightfield measures gloss |
   | UV (365 nm) | Re-coating materials often fluoresce differently from original moulding compound |
2. **Calibration:** a gray-card photo per session cancels lighting drift between sessions.
3. **Feature extraction:** texture orientation coherence, roughness, co-occurrence texture statistics, gloss ratio, UV level and patchiness.
4. **Screening model:** a cross-validated classifier, measured on known ground truth (authorized parts vs. deliberately tampered positive controls). The threshold is chosen for a target miss rate, and miss and false-alarm rates are reported with 95% confidence intervals, plus the list of failures.
5. **Signed records:** each inspection stores SHA-256 hashes of every photo, the features and the verdict, signed with Ed25519, and is appended to a signed, hash-chained ledger.

OptiTrust **screens**. It does not certify authenticity. A "suspect" result means "send for full lab testing" (X-ray, XRF, decapsulation, electrical test, per SAE AS6171).

## Quick start

```bash
pip install -r requirements.txt
python -m optitrust.analyze --demo                          # synthetic parts, tests the pipeline
python -m optitrust.analyze data/ --max-miss 0.05           # your real photos

python -m optitrust.records keygen keys/inspector           # asks for a key password
python -m optitrust.records sign data/unknown/part01 --key keys/inspector.key --verdict suspect --score 0.91
python -m optitrust.records verify data/unknown/part01/record.json --pub keys/inspector.pub --ledger ledger/ledger.jsonl
python -m optitrust.records verify-ledger --pub keys/inspector.pub

pip install -r requirements-dev.txt && python -m pytest     # run the tests
```

Run the commands from the repository root. Data layout, calibration, positive controls and safety: [docs/imaging-protocol.md](docs/imaging-protocol.md).

## What the signatures prove, and what they don't

| Threat | Protection |
|---|---|
| Someone edits a verdict or a photo after inspection | The record's signature and photo hashes no longer match |
| A record is deleted, re-ordered or swapped for an older one | Each ledger entry links to the previous one by hash and is itself signed, so the chain breaks |
| Someone signs records pretending to be the inspector | Only the holder of the private key can sign. Records name the signer's key id, and the public key is published in `keys/` |
| The private key is stolen from disk | The key is stored encrypted with a password, and is never committed |
| The newest ledger entries are trimmed off the end | Not detectable from the ledger alone. The ledger is committed to git and its head hash is published with each commit |
| **The inspector gives a wrong or dishonest verdict when signing** | **Not prevented by signatures.** The photo hashes are inside every record, so anyone holding the photos can re-check the verdict independently |

## Roadmap

- [x] Analysis pipeline and signed-record tool (tested on synthetic data)
- [x] Positive controls, gray-card calibration, repeatability check, threshold selection with confidence intervals
- [x] Encrypted signing key and hash-chained, signed ledger
- [ ] Imaging rig and placement jig: phone or USB microscope, polarizer film, raking LED, 365 nm UV
- [ ] Dataset v1: 20 authorized, 10 tampered controls, 20 unverified, one part number
- [ ] First real results, failures included
- [ ] Repeatability across sessions and cameras
- [ ] Interviews with test labs and parts buyers. What would make this useful to them?
- [ ] Phase 2: optical transceiver modules. Are they genuine, and are they healthy (telemetry plus laser aging physics)?
- [ ] Write-up and open dataset

## Ethics and safety

- Parts from unverified sellers are labeled **unverified**, never "fake", unless confirmed by lab testing.
- Tampered controls are made only from parts bought for this purpose. Unverified and tampered parts are bagged, labeled and kept. They are never resold or used.
- UV 365 nm: UV-blocking glasses for everyone present, never look into the lamp, keep skin exposure short.
- Sanding: sand wet, wear a mask and gloves (packaging contains silica filler).
- Private signing keys never enter the repo. Only `keys/*.pub` is tracked.

## Author

Emmanuel, BSc Applied Optics and Lasers, AAS Cybersecurity (in progress).
