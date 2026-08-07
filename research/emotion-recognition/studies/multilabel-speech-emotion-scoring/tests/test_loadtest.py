from k_manner_emotion.loadtest import run_load_test


def test_small_infrastructure_load_profile_is_schema_valid():
    result = run_load_test(
        repeats=1, one_minute_requests=2, five_minute_requests=1, concurrency=1
    )
    assert len(result["profiles"]) == 2
    assert all(profile["successes"] == profile["requests"] for profile in result["profiles"])

