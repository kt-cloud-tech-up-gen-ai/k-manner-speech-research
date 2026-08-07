from pathlib import Path

from k_manner_emotion.research_matrix import validate_research_matrix


def test_committed_research_matrix_is_complete_and_digest_valid():
    root = Path(__file__).resolve().parents[1]
    result = validate_research_matrix(root / "protocol" / "research-matrix.yaml")
    assert result == {"entries": 8, "valid": True, "accessed_at": "2026-08-04"}

