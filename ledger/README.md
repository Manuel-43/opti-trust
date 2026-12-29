# Ledger

`ledger.jsonl` is created here by `python -m optitrust.records sign`. Each line is one signed inspection entry, linked by hash to the entry before it.

Commit this file. Git history gives the ledger an outside timestamp and makes trimming the end visible. Check it with:

```bash
python -m optitrust.records verify-ledger --pub keys/inspector.pub
```
