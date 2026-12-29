# Lab log

Dated entries: what was done, what was observed, what's next. Keep it honest, including failures.

---

## 2026-12-14
- Project started. Scope: optical screening of counterfeit electronic parts, with signed inspection records.
- Pipeline built and tested on synthetic parts. Signed-record tool verified, including detection of altered verdicts and altered photos.
- Design review by Muse raised six points: ground truth, repeatability, threshold calibration, UV safety and phone settings, key management, and market positioning. All adopted:
  - Accuracy is now measured on authorized parts vs. deliberately tampered positive controls. Unverified marketplace parts are only scored.
  - Gray-card calibration per session, a placement jig, and a repeatability check with a verdict-flip report.
  - Threshold chosen for a target miss rate, with 95% confidence intervals and a printed failure list.
  - Expanded UV, sanding and paint safety. Camera settings locked (manual app, RAW if possible).
  - Password-encrypted signing key, published public key, signed hash-chained ledger. Limits stated in the README.
- Next: order imaging equipment and parts, build the jig, draft interview questions for test labs and buyers.

---

## Template
### YYYY-MM-DD
- Did:
- Observed:
- Problems:
- Next:
