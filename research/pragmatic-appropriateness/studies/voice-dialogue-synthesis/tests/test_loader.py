import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import common


def test_full_dataset_structure():
    rows = common.load_dataset()
    assert common.validate_dataset(rows) is True
    assert len(rows) == 938
    assert len(common.group_by_scenario(rows)) == 100
    assert len(common.speaker_pairs(rows)) == 200


def test_missing_column_raises(tmp_path):
    broken = tmp_path / "broken.csv"
    broken.write_text("data_id,text\nabc,hello\n", encoding="utf-8")
    with pytest.raises(ValueError, match="필수 컬럼 누락"):
        common.load_dataset(broken)


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        common.load_dataset(tmp_path / "nope.csv")


def test_wrong_row_count_raises():
    rows = common.load_dataset()
    with pytest.raises(ValueError, match="행 수 불일치"):
        common.validate_dataset(rows[:10])
