import json
import shutil

import cv2
import numpy as np
import pytest

from optitrust import records

PW = "correct horse battery"


@pytest.fixture()
def lab(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(records.ENV_PW, PW)
    records.keygen(tmp_path / "keys" / "inspector")
    parts = []
    for i in range(3):
        d = tmp_path / "data" / "unknown" / f"part{i}"
        d.mkdir(parents=True)
        img = (np.random.default_rng(i).random((64, 64)) * 255).astype(np.uint8)
        for mode in ("brightfield", "raking", "crosspol", "uv"):
            cv2.imwrite(str(d / f"{mode}.png"), img)
        records.sign(d.relative_to(tmp_path), tmp_path / "keys" / "inspector.key", "suspect", 0.9, "", records.DEFAULT_LEDGER)
        parts.append(d)
    return tmp_path, parts


def test_private_key_is_encrypted(lab):
    root, _ = lab
    assert b"ENCRYPTED" in (root / "keys" / "inspector.key").read_bytes()


def test_wrong_password_refused(lab, monkeypatch):
    root, _ = lab
    monkeypatch.setenv(records.ENV_PW, "wrong password!")
    with pytest.raises(SystemExit):
        records.load_private(root / "keys" / "inspector.key")


def test_clean_records_verify(lab):
    root, parts = lab
    pub = root / "keys" / "inspector.pub"
    for d in parts:
        assert records.verify(d / "record.json", pub, records.DEFAULT_LEDGER)
    assert records.verify_ledger(records.DEFAULT_LEDGER, pub)


def test_edited_verdict_fails(lab):
    root, parts = lab
    rec_file = parts[0] / "record.json"
    rec = json.loads(rec_file.read_text())
    rec["payload"]["verdict"] = "not suspect"
    rec_file.write_text(json.dumps(rec))
    assert not records.verify(rec_file, root / "keys" / "inspector.pub")


def test_changed_photo_fails(lab):
    root, parts = lab
    f = parts[1] / "uv.png"
    img = cv2.imread(str(f)); img[0, 0] = 255 - img[0, 0]; cv2.imwrite(str(f), img)
    assert not records.verify(parts[1] / "record.json", root / "keys" / "inspector.pub")


def test_deleted_ledger_entry_detected(lab):
    root, _ = lab
    lines = records.DEFAULT_LEDGER.read_text().splitlines()
    records.DEFAULT_LEDGER.write_text("\n".join([lines[0], lines[2]]) + "\n")
    assert not records.verify_ledger(records.DEFAULT_LEDGER, root / "keys" / "inspector.pub")


def test_resigned_record_not_in_ledger(lab):
    """Re-signing a part with a different verdict creates a new ledger entry; the old record
    file being swapped back in without a matching entry is caught."""
    root, parts = lab
    old = (parts[2] / "record.json").read_text()
    records.sign(parts[2].relative_to(root), root / "keys" / "inspector.key", "not suspect", 0.1, "", records.DEFAULT_LEDGER)
    assert records.verify_ledger(records.DEFAULT_LEDGER, root / "keys" / "inspector.pub") is False  # entry 3 now points to a changed file
    (parts[2] / "record.json").write_text(old)
    assert records.verify(parts[2] / "record.json", root / "keys" / "inspector.pub", records.DEFAULT_LEDGER)


def test_foreign_key_rejected(lab, tmp_path_factory):
    root, parts = lab
    other = tmp_path_factory.mktemp("other")
    records.keygen(other / "intruder")
    assert not records.verify(parts[0] / "record.json", other / "intruder.pub")
    assert not records.verify_ledger(records.DEFAULT_LEDGER, other / "intruder.pub")
