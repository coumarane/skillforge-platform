import random

from skillforge.outbox import DELETION, EVALUATION, MAIL, RetryPolicy


def test_delay_grows_exponentially_within_equal_jitter_bounds_and_is_capped() -> None:
    policy = RetryPolicy(max_attempts=8, base_seconds=30, cap_seconds=3600)
    rng = random.Random(7)
    for attempts in range(1, 12):
        step = min(30 * 2 ** (attempts - 1), 3600)
        for _ in range(50):
            delay = policy.delay_seconds(attempts, rng)
            assert step // 2 <= delay <= step
    assert policy.delay_seconds(20, rng) <= 3600


def test_jitter_spreads_retries() -> None:
    rng = random.Random(1)
    delays = {MAIL.delay_seconds(6, rng) for _ in range(40)}
    assert len(delays) > 10


def test_every_consumer_is_bounded() -> None:
    for policy in (EVALUATION, MAIL, DELETION):
        assert 1 < policy.max_attempts <= 10
        assert policy.cap_seconds <= 3600
