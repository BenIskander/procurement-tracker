"""Stable publication requires substantive independent clean-Windows evidence."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from ci_guest import REQUIRED, verify_guest_evidence
from ci_validate import digest
from verify_patch_upgrade import PREVIOUS_SHA256, PREVIOUS_OFFLINE_SHA256


class GuestEvidenceTests(unittest.TestCase):
    def test_current_evidence_and_fail_closed_scenarios(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "VERSION").write_text("0.2.3\n")
            assets = []
            for kind in ("source", "offline"):
                artifact = root / (kind + ".zip")
                artifact.write_bytes(kind.encode())
                assets.append({"path": str(artifact), "sha256": digest(artifact), "kind": kind})
            config = root / "fresh.wsb"
            config.write_text("<Configuration><Networking>Disable</Networking></Configuration>")
            case_path = root / "case.json"
            acceptance = root / "acceptance.json"
            case = {"schema": 1, "application": "BenIskander/procurement-tracker", "version": "0.2.3", "result": "passed",
                    "artifacts": [{"name": Path(a["path"]).name, "sha256": a["sha256"],
                    "bytes": Path(a["path"]).stat().st_size} for a in assets],
                    "guest": {"sandboxVersion": "1.0", "osBuild": "10.0.26100.1", "instanceId": "fresh-fictional-guest",
                    "configSHA256": digest(config), "networkEnabledAtBoot": False,
                    "startedAt": "2026-12-20T00:00:00Z", "finishedAt": "2026-12-20T00:10:00Z"},
                    "outcomes": {key: True for fields in REQUIRED.values() for key in fields},
                    "previousArchives": {"source": {"sha256": PREVIOUS_SHA256}, "offline": {"sha256": PREVIOUS_OFFLINE_SHA256}}}
            data = {"schema": 1, "application": "BenIskander/procurement-tracker", "version": "0.2.3",
                    "reviewer": "independent-verifier", "reviewedAt": "2026-12-20T00:11:00Z", "sourceCommit": "a" * 40,
                    "sourceFingerprint": "source", "artifacts": [{"name": Path(a["path"]).name, "sha256": a["sha256"],
                    "bytes": Path(a["path"]).stat().st_size} for a in assets],
                    "checks": {name: {"status": "passed", "evidence": ["case.json"]} for name in REQUIRED}}
            def write(current, current_case=case):
                case_path.write_text(json.dumps(current_case))
                current["files"] = [{"path": "case.json", "sha256": digest(case_path)}, {"path": "fresh.wsb", "sha256": digest(config)}]
                acceptance.write_text(json.dumps(current))
            with patch("ci_guest.source_fingerprint", return_value="source"), patch("ci_guest.git", return_value="same-tree"):
                write(copy.deepcopy(data))
                self.assertEqual(len(verify_guest_evidence(acceptance, assets, root)["checks"]), 6)
                for changed in ({"version": "0.2.2"}, {"sourceFingerprint": "old"}, {"sourceCommit": ""},
                                {"reviewer": "implementer"}, {"checks": {}}, {"artifacts": []},
                                {"reviewedAt": "2026-12-20T00:01:00Z"}):
                    with self.subTest(changed=changed), self.assertRaises(ValueError):
                        write(copy.deepcopy(data) | changed)
                        verify_guest_evidence(acceptance, assets, root)
                variants = []
                for changed in ({"schema": 0}, {"application": "another-app"}, {"version": "0.2.2"},
                                {"result": "failed"}, {"artifacts": []},
                                {"artifacts": [case["artifacts"][0], case["artifacts"][0]]},
                                {"artifacts": [case["artifacts"][0]]}):
                    variants.append(copy.deepcopy(case) | changed)
                for key, value in (("sha256", "old"), ("bytes", 0), ("name", "previous.zip")):
                    invalid = copy.deepcopy(case)
                    invalid["artifacts"][0][key] = value
                    variants.append(invalid)
                for key, value in (("networkEnabledAtBoot", True), ("instanceId", ""), ("osBuild", "10.0.19045")):
                    invalid = copy.deepcopy(case)
                    invalid["guest"][key] = value
                    variants.append(invalid)
                for key, value in (("nativeNonlocalBlocked", False), ("visionControlRecovered", 1)):
                    invalid = copy.deepcopy(case)
                    invalid["outcomes"][key] = value
                    variants.append(invalid)
                invalid = copy.deepcopy(case)
                del invalid["outcomes"]["citationsVerified"]
                variants.append(invalid)
                invalid = copy.deepcopy(case)
                invalid["previousArchives"]["offline"]["sha256"] = "old"
                variants.append(invalid)
                for index, invalid in enumerate(variants):
                    with self.subTest(case=index), self.assertRaises(ValueError):
                        write(copy.deepcopy(data), invalid)
                        verify_guest_evidence(acceptance, assets, root)
                write(copy.deepcopy(data))
                case_path.write_text("{}")
                with self.assertRaisesRegex(ValueError, "changed"):
                    verify_guest_evidence(acceptance, assets, root)
                config.write_text("<Configuration><Networking>Enable</Networking></Configuration>")
                invalid = copy.deepcopy(case)
                invalid["guest"]["configSHA256"] = digest(config)
                write(copy.deepcopy(data), invalid)
                with self.assertRaisesRegex(ValueError, "disabled"):
                    verify_guest_evidence(acceptance, assets, root)
            config.write_text("<Configuration><Networking>Disable</Networking></Configuration>")
            write(copy.deepcopy(data))
            with patch("ci_guest.source_fingerprint", return_value="source"), patch("ci_guest.git", side_effect=["old-tree", "current-tree"]), \
                    self.assertRaisesRegex(ValueError, "committed tree"):
                verify_guest_evidence(acceptance, assets, root)


if __name__ == "__main__":
    unittest.main()
