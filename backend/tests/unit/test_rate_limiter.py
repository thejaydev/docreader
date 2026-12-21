import threading

import pytest

from app.core.rate_limit import SlidingWindowLimiter, client_ip
from tests.fakes.auth import FakeClock

TEN_SECONDS_AFTER_THE_LIMIT = 10


@pytest.fixture
def limiter(clock: FakeClock) -> SlidingWindowLimiter:
    return SlidingWindowLimiter(limit=5, window_seconds=60, clock=clock)


class TestSlidingWindowLimiter:
    def test_allows_up_to_the_limit_then_refuses(self, limiter: SlidingWindowLimiter) -> None:
        results = [limiter.hit("198.51.100.7").allowed for _ in range(6)]

        assert results == [True] * 5 + [False]

    def test_a_refusal_says_how_long_to_wait_within_the_window(
        self, limiter: SlidingWindowLimiter, clock: FakeClock
    ) -> None:
        for _ in range(5):
            limiter.hit("198.51.100.7")
        clock.advance(20)

        decision = limiter.hit("198.51.100.7")

        assert decision.allowed is False
        assert decision.retry_after_seconds == 40

    def test_one_second_before_the_window_ends_it_still_refuses_and_then_it_allows(
        self, limiter: SlidingWindowLimiter, clock: FakeClock
    ) -> None:
        for _ in range(5):
            limiter.hit("198.51.100.7")

        clock.advance(59)
        assert limiter.hit("198.51.100.7").allowed is False
        clock.advance(1)
        assert limiter.hit("198.51.100.7").allowed is True

    def test_refused_attempts_do_not_push_the_recovery_time_back(
        self, limiter: SlidingWindowLimiter, clock: FakeClock
    ) -> None:
        for _ in range(5):
            limiter.hit("198.51.100.7")
        for _ in range(100):
            clock.advance(0.5)
            limiter.hit("198.51.100.7")

        clock.advance(10)
        assert limiter.hit("198.51.100.7").allowed is True

    def test_each_key_has_its_own_allowance(self, limiter: SlidingWindowLimiter) -> None:
        for _ in range(5):
            limiter.hit("198.51.100.7")

        assert limiter.hit("203.0.113.9").allowed is True

    def test_the_window_slides_instead_of_resetting_all_at_once(
        self, limiter: SlidingWindowLimiter, clock: FakeClock
    ) -> None:
        for _ in range(3):
            limiter.hit("198.51.100.7")
        clock.advance(30)
        for _ in range(2):
            limiter.hit("198.51.100.7")

        clock.advance(31)

        assert [limiter.hit("198.51.100.7").allowed for _ in range(4)] == [True] * 3 + [False]

    def test_memory_stays_bounded_when_ten_thousand_different_clients_arrive(
        self, clock: FakeClock
    ) -> None:
        small = SlidingWindowLimiter(limit=5, window_seconds=60, clock=clock, max_keys=1000)

        for number in range(10_000):
            small.hit(f"10.{number // 65536}.{(number // 256) % 256}.{number % 256}")

        assert small.size <= 1000

    def test_old_keys_are_forgotten_once_their_window_has_passed(
        self, limiter: SlidingWindowLimiter, clock: FakeClock
    ) -> None:
        limiter.hit("198.51.100.7")
        clock.advance(61)
        limiter.hit("203.0.113.9")

        assert limiter.size == 1

    @pytest.mark.parametrize("limit", [0, -1])
    def test_a_limit_below_one_is_refused(self, clock: FakeClock, limit: int) -> None:
        with pytest.raises(ValueError, match="limit"):
            SlidingWindowLimiter(limit=limit, window_seconds=60, clock=clock)

    def test_a_hundred_threads_get_exactly_the_allowance_and_no_more(
        self, clock: FakeClock
    ) -> None:
        shared = SlidingWindowLimiter(limit=10, window_seconds=60, clock=clock)
        barrier = threading.Barrier(100)
        decisions: list[bool] = []
        guard = threading.Lock()

        def attempt() -> None:
            barrier.wait()
            allowed = shared.hit("198.51.100.7").allowed
            with guard:
                decisions.append(allowed)

        threads = [threading.Thread(target=attempt) for _ in range(100)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert decisions.count(True) == 10
        assert decisions.count(False) == 90


class TestClientIp:
    def test_uses_the_connection_address_by_default(self) -> None:
        assert client_ip(peer="203.0.113.9", forwarded_for="6.6.6.6", trust_proxy=False) == (
            "203.0.113.9"
        )

    def test_a_trusted_proxy_supplies_the_last_forwarded_address(self) -> None:
        assert client_ip(
            peer="10.0.0.2", forwarded_for="6.6.6.6, 203.0.113.9", trust_proxy=True
        ) == ("203.0.113.9")

    def test_spoofed_entries_earlier_in_the_chain_are_ignored(self) -> None:
        assert client_ip(
            peer="10.0.0.2", forwarded_for="1.1.1.1, 2.2.2.2, 203.0.113.9", trust_proxy=True
        ) == ("203.0.113.9")

    @pytest.mark.parametrize("header", [None, "", "not-an-ip", "999.1.1.1", "1.1.1.1,"])
    def test_a_missing_or_malformed_header_falls_back_to_the_connection(
        self, header: str | None
    ) -> None:
        assert client_ip(peer="10.0.0.2", forwarded_for=header, trust_proxy=True) == "10.0.0.2"

    def test_a_missing_peer_still_gives_a_stable_key(self) -> None:
        assert client_ip(peer=None, forwarded_for=None, trust_proxy=False) == "unknown"

    def test_ipv6_addresses_in_the_same_64_bit_prefix_share_a_bucket(self) -> None:
        first = client_ip(peer="2001:db8:abcd:12::1", forwarded_for=None, trust_proxy=False)
        second = client_ip(peer="2001:db8:abcd:12:ffff::9", forwarded_for=None, trust_proxy=False)
        other = client_ip(peer="2001:db8:abcd:13::1", forwarded_for=None, trust_proxy=False)

        assert first == second != other
