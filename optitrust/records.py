"""Signed, tamper-evident inspection records with a hash-chained ledger.

Every inspected part gets a record.json holding the SHA-256 of each photo, the measured
features, the verdict, the signer's key id and the inspector's Ed25519 signature.
Every record is also appended to a ledger (ledger/ledger.jsonl). Each ledger entry
contains the hash of the entry before it and is itself signed, so a record cannot be
quietly edited, deleted from the middle, re-ordered or backdated without the chain breaking.

What a signature proves: the record has not changed since it was signed, and it was
signed by the holder of this key. What it does NOT prove: that the inspector judged
correctly. That is why the photo hashes are inside the record: anyone with the photos
can re-check the verdict.

Key handling: the private key is encrypted with a password (asked for at the prompt, or
taken from the OPTITRUST_KEY_PASSWORD environment variable). Publish only the .pub file.

Usage:
    python -m optitrust.records keygen keys/inspector
    python -m optitrust.records sign data/unknown/part01 --key keys/inspector.key --verdict suspect --score 0.91
    python -m optitrust.records verify data/unknown/part01/record.json --pub keys/inspector.pub
    python -m optitrust.records verify-ledger --pub keys/inspector.pub
"""
import argparse
import base64
import getpass
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from . import __version__
from .features import IMG_EXT, part_features

DEFAULT_LEDGER = Path("ledger/ledger.jsonl")
GENESIS = "0" * 64
ENV_PW = "OPTITRUST_KEY_PASSWORD"


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def photo_hashes(part_dir: Path) -> dict:
    return {f.name: sha256(f.read_bytes())
            for f in sorted(part_dir.iterdir()) if f.suffix.lower() in IMG_EXT}


def key_id(public_key) -> str:
    raw = public_key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return sha256(raw)[:16]


def _password(confirm: bool = False) -> bytes:
    pw = os.environ.get(ENV_PW)
    if pw is None:
        pw = getpass.getpass("Key password: ")
        if confirm and pw != getpass.getpass("Repeat password: "):
            sys.exit("Passwords did not match.")
    if len(pw) < 8:
        sys.exit("Use a password of at least 8 characters.")
    return pw.encode()


def keygen(prefix: Path):
    priv, pub = prefix.with_suffix(".key"), prefix.with_suffix(".pub")
    if priv.exists():
        sys.exit(f"{priv} already exists. Refusing to overwrite a signing key.")
    prefix.parent.mkdir(parents=True, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    priv.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.BestAvailableEncryption(_password(confirm=True))))
    os.chmod(priv, 0o600)
    pub.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                                                  serialization.PublicFormat.SubjectPublicKeyInfo))
    print(f"Wrote {priv} (encrypted; keep it secret, never commit it)")
    print(f"Wrote {pub} (publish this). Key id: {key_id(key.public_key())}")


def load_private(keyfile: Path):
    data = keyfile.read_bytes()
    try:
        return serialization.load_pem_private_key(data, password=None)
    except TypeError:  # key is encrypted, as it should be
        try:
            return serialization.load_pem_private_key(data, password=_password())
        except ValueError:
            sys.exit("Wrong password for this key.")


def read_ledger(ledger: Path) -> list:
    if not ledger.is_file():
        return []
    return [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]


def sign(part_dir: Path, keyfile: Path, verdict: str, score, note: str, ledger: Path = DEFAULT_LEDGER):
    key = load_private(keyfile)
    entries = read_ledger(ledger)
    prev = entries[-1]["entry_hash"] if entries else GENESIS
    seq = entries[-1]["seq"] + 1 if entries else 1
    payload = {
        "part_id": part_dir.name,
        "inspected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "photos_sha256": photo_hashes(part_dir),
        "features": {k: round(v, 6) for k, v in part_features(part_dir).items() if v == v},
        "verdict": verdict,
        "suspect_score": score,
        "note": note,
        "signer_key_id": key_id(key.public_key()),
        "ledger_seq": seq,
        "ledger_prev": prev,
        "tool": f"optitrust {__version__}",
    }
    record = {"payload": payload, "signature": base64.b64encode(key.sign(canonical(payload))).decode()}
    out = part_dir / "record.json"
    out.write_text(json.dumps(record, indent=2))

    entry = {"seq": seq, "part_id": part_dir.name, "record_path": str(out),
             "record_sha256": sha256(canonical(record)), "prev_hash": prev,
             "signed_at": payload["inspected_at"], "signer_key_id": payload["signer_key_id"]}
    entry["entry_hash"] = sha256(canonical(entry))
    entry["entry_signature"] = base64.b64encode(key.sign(entry["entry_hash"].encode())).decode()
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a") as fh:
        fh.write(json.dumps(entry, sort_keys=True) + "\n")
    print(f"Signed record written to {out} (ledger entry #{seq})")


def _check_chain(entries: list, pub) -> list:
    problems, prev = [], GENESIS
    for n, e in enumerate(entries, start=1):
        body = {k: v for k, v in e.items() if k not in ("entry_hash", "entry_signature")}
        if e.get("seq") != n:
            problems.append(f"entry {n}: sequence number is {e.get('seq')}, expected {n} (entry missing or re-ordered)")
        if e.get("prev_hash") != prev:
            problems.append(f"entry {n}: does not link to the entry before it (an entry was removed or changed)")
        if sha256(canonical(body)) != e.get("entry_hash"):
            problems.append(f"entry {n}: contents were edited after signing")
        try:
            pub.verify(base64.b64decode(e.get("entry_signature", "")), e.get("entry_hash", "").encode())
        except (InvalidSignature, ValueError):
            problems.append(f"entry {n}: signature invalid (not signed by this key)")
        prev = e.get("entry_hash")
    return problems


def verify(record_file: Path, pubfile: Path, ledger: Path = None) -> bool:
    pub = serialization.load_pem_public_key(pubfile.read_bytes())
    rec = json.loads(record_file.read_text())
    try:
        pub.verify(base64.b64decode(rec["signature"]), canonical(rec["payload"]))
    except InvalidSignature:
        print("FAIL: signature does not match. The record was altered or signed by someone else.")
        return False
    if rec["payload"].get("signer_key_id") not in (None, key_id(pub)):
        print("FAIL: record names a different signing key.")
        return False
    current = photo_hashes(record_file.parent)
    if current != rec["payload"]["photos_sha256"]:
        changed = sorted({k for k, _ in set(current.items()) ^ set(rec["payload"]["photos_sha256"].items())})
        print(f"FAIL: photos changed since signing: {changed}")
        return False
    if ledger is not None:
        entries = read_ledger(ledger)
        problems = _check_chain(entries, pub)
        if problems:
            print("FAIL: ledger is broken:\n  " + "\n  ".join(problems))
            return False
        h = sha256(canonical(rec))
        if not any(e["record_sha256"] == h for e in entries):
            print("FAIL: this record is not in the ledger (it was replaced or never logged).")
            return False
    print("OK: signature valid and photos unchanged" + (" and record found in an intact ledger." if ledger else "."))
    return True


def verify_ledger(ledger: Path, pubfile: Path) -> bool:
    pub = serialization.load_pem_public_key(pubfile.read_bytes())
    entries = read_ledger(ledger)
    if not entries:
        print(f"Ledger {ledger} is empty or missing.")
        return False
    problems = _check_chain(entries, pub)
    for n, e in enumerate(entries, start=1):
        p = Path(e["record_path"])
        if not p.is_file():
            problems.append(f"entry {n}: record file {p} is missing")
        elif sha256(canonical(json.loads(p.read_text()))) != e["record_sha256"]:
            problems.append(f"entry {n}: record file {p} was changed after it was logged")
    if problems:
        print("FAIL:\n  " + "\n  ".join(problems))
        return False
    print(f"OK: {len(entries)} entries, chain intact, every record matches. Head: {entries[-1]['entry_hash'][:16]}")
    print("Tip: publish the head hash (e.g. in a git commit) so the end of the ledger cannot be trimmed unnoticed.")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("keygen"); k.add_argument("prefix", type=Path)
    s = sub.add_parser("sign"); s.add_argument("part_dir", type=Path); s.add_argument("--key", type=Path, required=True)
    s.add_argument("--verdict", choices=["suspect", "not suspect", "inconclusive"], required=True)
    s.add_argument("--score", type=float); s.add_argument("--note", default="")
    s.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    v = sub.add_parser("verify"); v.add_argument("record", type=Path); v.add_argument("--pub", type=Path, required=True)
    v.add_argument("--ledger", type=Path, help="also check the record is in an intact ledger")
    vl = sub.add_parser("verify-ledger"); vl.add_argument("--pub", type=Path, required=True)
    vl.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    a = ap.parse_args(argv)
    if a.cmd == "keygen":
        keygen(a.prefix)
    elif a.cmd == "sign":
        sign(a.part_dir, a.key, a.verdict, a.score, a.note, a.ledger)
    elif a.cmd == "verify":
        sys.exit(0 if verify(a.record, a.pub, a.ledger) else 1)
    else:
        sys.exit(0 if verify_ledger(a.ledger, a.pub) else 1)


if __name__ == "__main__":
    main()
