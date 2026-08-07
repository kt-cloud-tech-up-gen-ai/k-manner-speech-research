import copy
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path


STUDY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(STUDY_ROOT / "scripts"))

import build_xpersona_corpus as builder
import validate_corpus as validator


def fixture_records(prefix: str, count: int) -> list[dict]:
    records = []
    for index in range(count):
        records.append(
            {
                "persona": [f"나는 {prefix} 취미 {index}을 좋아해.", f"나는 {prefix} 지역 {index}에 살아."],
                "dialogue": [
                    [
                        f"안녕, 오늘 {prefix} 계획 {index}-{pair}은 어떻게 돼?",
                        f"반가워, 나는 {prefix} 활동 {index}-{pair}을 하려고 해.",
                    ]
                    for pair in range(5)
                ],
            }
        )
    return records


class CorpusPipelineTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.test_source = self.root / "test.json"
        self.valid_source = self.root / "valid.json"
        self.test_source.write_text(json.dumps(fixture_records("시험", 4), ensure_ascii=False), encoding="utf-8")
        self.valid_source.write_text(json.dumps(fixture_records("개발", 4), ensure_ascii=False), encoding="utf-8")
        self.artifacts = self.root / "artifacts"
        builder.build_corpus(
            self.test_source,
            self.valid_source,
            self.artifacts,
            retrieved_at="2026-08-03",
            select_per_split=3,
            require_pinned_source_hashes=False,
        )

    def tearDown(self):
        self.temp.cleanup()

    def paths(self):
        return {
            "source_path": self.artifacts / "inputs/xpersona_ko.source.v1.jsonl",
            "candidate_path": self.artifacts / "inputs/xpersona_ko.tts_candidates.v1.jsonl",
            "ledger_path": self.artifacts / "manifests/xpersona_ko.license-ledger.v1.tsv",
            "summary_path": self.artifacts / "manifests/xpersona_ko.summary.v1.json",
        }

    def test_build_and_validate_small_fixture(self):
        result = validator.validate(**self.paths())
        self.assertEqual(result["source_dialogues"], 8)
        self.assertEqual(result["candidates"], 6)
        self.assertEqual(result["candidate_utterances"], 48)
        self.assertEqual(result["candidate_by_split"], {"test": 3, "validation": 3})

    def test_corrupt_text_hash_is_rejected(self):
        paths = self.paths()
        rows = validator.read_jsonl(paths["candidate_path"])
        broken = copy.deepcopy(rows)
        broken[0]["turns"][0]["tts_input"]["sha256"] = "0" * 64
        with paths["candidate_path"].open("w", encoding="utf-8") as handle:
            for row in broken:
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        with self.assertRaisesRegex(validator.ValidationError, "text hash mismatch"):
            validator.validate(**paths)

    def test_noncontiguous_segment_is_rejected(self):
        paths = self.paths()
        rows = validator.read_jsonl(paths["candidate_path"])
        rows[0]["turns"][-1]["source_turn_index"] += 2
        builder.write_jsonl(paths["candidate_path"], rows)
        with self.assertRaisesRegex(validator.ValidationError, "segment boundary mismatch"):
            validator.validate(**paths)

    def test_speaker_mismatch_is_rejected_by_loaded_schema(self):
        paths = self.paths()
        rows = validator.read_jsonl(paths["candidate_path"])
        rows[0]["turns"][1]["speaker_id"] = "A"
        builder.write_jsonl(paths["candidate_path"], rows)
        with self.assertRaisesRegex(validator.ValidationError, "expected constant 'B'"):
            validator.validate(**paths)

    def test_ledger_metadata_tamper_is_rejected(self):
        paths = self.paths()
        with paths["ledger_path"].open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        rows[0]["source_url"] = "https://example.invalid/fake.json"
        with paths["ledger_path"].open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=validator.LEDGER_FIELDS, delimiter="\t")
            writer.writeheader()
            writer.writerows(rows)
        with self.assertRaisesRegex(validator.ValidationError, "ledger fields mismatch"):
            validator.validate(**paths)

    def test_persona_phone_and_sensitive_content_are_quarantined(self):
        raw = fixture_records("위험", 1)[0]
        raw["persona"].extend(
            [
                "내 전화번호는 010-1234-5678이야.",
                "나는 강제로 결혼했어.",
                "나는 16살이야.",
                "난 네 살이야.",
            ]
        )
        self.assertFalse(builder.MINOR_SPEAKER_RE.search("내 아들은 4살이야."))
        source = builder.source_record(
            "test", 0, raw, "0" * 64, retrieved_at="2026-08-03"
        )
        candidate = builder.candidate_record(
            source,
            builder.best_window(builder.flatten_dialogue(raw["dialogue"]), raw["persona"]),
        )
        self.assertEqual(candidate["qc"]["status"], "quarantine")
        self.assertTrue(
            {"phone", "high_risk_content", "minor_speaker_context", "sensitive_persona"}.issubset(
                candidate["qc"]["flags"]
            )
        )

    def test_quarantined_candidate_cannot_fill_selection(self):
        raw = fixture_records("격리", 1)[0]
        raw["persona"].append("나는 현재 소년원에 있어.")
        source = builder.source_record("test", 0, raw, "0" * 64, "2026-08-03")
        candidate = builder.candidate_record(
            source,
            builder.best_window(builder.flatten_dialogue(raw["dialogue"]), raw["persona"]),
        )
        with self.assertRaisesRegex(ValueError, "non-quarantined"):
            builder.select_candidates([candidate], 1)

    def test_unpinned_source_bytes_are_rejected_by_default(self):
        with self.assertRaisesRegex(ValueError, "does not match pinned"):
            builder.build_corpus(
                self.test_source,
                self.valid_source,
                self.root / "should-not-build",
                retrieved_at="2026-08-03",
                select_per_split=3,
            )

    def test_same_inputs_rebuild_byte_identically(self):
        rebuilt = self.root / "rebuilt-artifacts"
        builder.build_corpus(
            self.test_source,
            self.valid_source,
            rebuilt,
            retrieved_at="2026-08-03",
            select_per_split=3,
            require_pinned_source_hashes=False,
        )
        for relative_path in (
            "inputs/xpersona_ko.source.v1.jsonl",
            "inputs/xpersona_ko.tts_candidates.v1.jsonl",
            "manifests/xpersona_ko.license-ledger.v1.tsv",
            "manifests/xpersona_ko.summary.v1.json",
        ):
            self.assertEqual(
                (self.artifacts / relative_path).read_bytes(),
                (rebuilt / relative_path).read_bytes(),
            )

    def test_unreviewed_candidates_are_not_tts_ready(self):
        with self.assertRaisesRegex(validator.ValidationError, "human QC approval is incomplete"):
            validator.validate(**self.paths(), require_tts_ready=True)

    def test_tts_ready_requires_vad_and_delivery_stances(self):
        candidate = validator.read_jsonl(self.paths()["candidate_path"])[0]
        candidate["qc"].update({"status": "pass", "human_approval_required": False, "flags": []})
        annotations = candidate["annotations"]
        annotations["review_status"] = "approved"
        context = annotations["context"]
        context.update(
            {
                "setting": "회의실",
                "situation": "일정 조율",
                "relationship": "colleagues",
                "power": "equal",
                "closeness": "work_peer",
                "formality": "haeyoche",
                "channel": "in_person",
                "noise_expected": "low",
                "communication_distance": "near",
                "publicness": "private",
                "urgency": "normal",
                "speech_acts": ["proposal"],
            }
        )
        for item in annotations["turns"]:
            item.update(
                {
                    "intended_emotion": "neutral",
                    "emotion_intensity_1to5": 2,
                    "delivery_style": "차분하게",
                    "review_status": "approved",
                }
            )
        candidate["tts_plan"].update(
            {
                "model": "gemini-2.5-flash-tts",
                "voice_map": {"A": "VoiceA", "B": "VoiceB"},
                "style_prompt": "차분한 두 화자 대화",
                "prompt_version": "v1",
            }
        )
        with self.assertRaisesRegex(validator.ValidationError, "turn annotations are incomplete"):
            validator.validate_tts_ready([candidate])
        for item in annotations["turns"]:
            item.update(
                {
                    "expected_valence": 0,
                    "expected_arousal": 0,
                    "expected_dominance": 0,
                }
            )
        with self.assertRaisesRegex(validator.ValidationError, "expected delivery stances"):
            validator.validate_tts_ready([candidate])

    def test_production_contract_rejects_unpinned_fixture_hashes(self):
        with self.assertRaisesRegex(validator.ValidationError, "pinned production input"):
            validator.validate(**self.paths(), require_production_contract=True)

    def test_invalid_qc_metrics_type_is_rejected_by_loaded_schema(self):
        paths = self.paths()
        rows = validator.read_jsonl(paths["candidate_path"])
        rows[0]["qc"]["metrics"] = "not-an-object"
        builder.write_jsonl(paths["candidate_path"], rows)
        with self.assertRaisesRegex(validator.ValidationError, "expected type"):
            validator.validate(**paths)

    def test_nonstandard_nan_and_wrong_summary_count_are_rejected(self):
        paths = self.paths()
        summary_text = paths["summary_path"].read_text(encoding="utf-8")
        paths["summary_path"].write_text(
            summary_text.replace('"candidate_count": 6', '"candidate_count": NaN'),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(validator.ValidationError, "non-standard JSON constant"):
            validator.validate(**paths)

        summary = json.loads(summary_text)
        summary["candidate_utterance_count"] = 1
        paths["summary_path"].write_text(
            json.dumps(summary, ensure_ascii=False), encoding="utf-8"
        )
        with self.assertRaisesRegex(validator.ValidationError, "candidate utterance count"):
            validator.validate(**paths)

    def test_synthetic_original_example_contract(self):
        example = json.loads((STUDY_ROOT / "templates/synthetic_original.example.json").read_text(encoding="utf-8"))
        self.assertEqual(example["track"], "synthetic_original")
        self.assertTrue(example["rights"]["original_work_attestation"])
        self.assertFalse(example["rights"]["external_text_copied"])
        self.assertEqual({speaker["speaker_id"] for speaker in example["speakers"]}, {"A", "B"})
        self.assertGreaterEqual(len(example["turns"]), 4)
        self.assertLessEqual(len(example["turns"]), 10)
        self.assertEqual([turn["turn_index"] for turn in example["turns"]], list(range(len(example["turns"]))))
        self.assertTrue(
            {
                "setting", "relationship", "channel", "noise_expected",
                "communication_distance", "publicness", "urgency",
            }.issubset(example["context"])
        )

    def test_synthetic_original_draft_forms(self):
        drafts_dir = STUDY_ROOT / "artifacts/inputs/synthetic-original"
        paths = sorted(drafts_dir.glob("user-ko-*.json"))
        expected_ids = [f"user-ko-{index:04d}" for index in range(1, 6)]
        self.assertEqual([path.stem for path in paths], expected_ids)
        schema = json.loads(
            (STUDY_ROOT / "schema/synthetic-original.schema.json").read_text(encoding="utf-8")
        )

        allowed_emotions = {
            "neutral",
            "joy",
            "sadness",
            "anger_frustration",
            "anxiety_fear",
            "surprise",
            "warmth_playfulness",
            "mixed",
        }
        required_context = {
            "setting",
            "situation",
            "relationship",
            "power",
            "closeness",
            "formality",
            "channel",
            "noise_expected",
            "communication_distance",
            "publicness",
            "urgency",
            "speech_acts",
            "expected_delivery",
        }

        for path, expected_id in zip(paths, expected_ids, strict=True):
            draft = json.loads(path.read_text(encoding="utf-8"))
            validator.validate_schema_value(draft, schema, schema)
            self.assertEqual(draft["schema_version"], "1.0.0")
            self.assertEqual(draft["script_id"], expected_id)
            self.assertEqual(draft["track"], "synthetic_original")
            self.assertTrue(draft["rights"]["original_work_attestation"])
            self.assertFalse(draft["rights"]["external_text_copied"])
            self.assertEqual(set(draft["context"]), required_context)
            self.assertTrue(draft["context"]["speech_acts"])
            self.assertTrue(
                all(
                    isinstance(speech_act, str) and speech_act.strip()
                    for speech_act in draft["context"]["speech_acts"]
                )
            )
            self.assertEqual(
                [speaker["speaker_id"] for speaker in draft["speakers"]],
                ["A", "B"],
            )
            expected_delivery = draft["context"]["expected_delivery"]
            self.assertEqual(
                set(expected_delivery),
                {"required_stances", "allowed_stances", "discouraged_stances"},
            )
            for stance_group in expected_delivery.values():
                self.assertIsInstance(stance_group, list)
                self.assertTrue(stance_group)
                self.assertTrue(
                    all(isinstance(stance, str) and stance.strip() for stance in stance_group)
                )
            self.assertGreaterEqual(len(draft["turns"]), 4)
            self.assertLessEqual(len(draft["turns"]), 10)
            self.assertEqual(
                [turn["turn_index"] for turn in draft["turns"]],
                list(range(len(draft["turns"]))),
            )
            self.assertEqual({turn["speaker_id"] for turn in draft["turns"]}, {"A", "B"})
            for turn in draft["turns"]:
                self.assertIn(turn["speaker_id"], {"A", "B"})
                self.assertGreaterEqual(len(turn["text"].strip()), 2)
                self.assertLessEqual(len(turn["text"]), 160)
                self.assertIn(turn["intended_emotion"], allowed_emotions)
                self.assertIn(turn["emotion_intensity_1to5"], range(1, 6))
                self.assertTrue(turn["delivery_style"].strip())
            self.assertIn(draft["review_status"], {"draft", "reviewed", "approved", "excluded"})
            if draft["review_status"] in {"reviewed", "approved"}:
                self.assertNotIn("TODO", json.dumps(draft, ensure_ascii=False))
            if draft["rights"]["rights_status"] == "approved":
                self.assertIsInstance(draft["rights"]["intended_project_license"], str)
                self.assertTrue(draft["rights"]["intended_project_license"])
            if draft["review_status"] == "approved":
                self.assertEqual(draft["rights"]["rights_status"], "approved")


if __name__ == "__main__":
    unittest.main()
