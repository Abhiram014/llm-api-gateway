from app.circuit_breaker import CircuitBreaker


class FakeClock:
    """A clock we control: time only moves when we call advance()."""

    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def advance(self, seconds: float):
        self.now += seconds


def make_breaker(clock: FakeClock) -> CircuitBreaker:
    return CircuitBreaker(failure_threshold=3, reset_seconds=30, clock=clock)


def test_opens_after_threshold_failures():
    breaker = make_breaker(FakeClock())

    for _ in range(3):
        assert breaker.allow_request()
        breaker.record_failure()

    assert breaker.state == "open"
    assert not breaker.allow_request()


def test_success_resets_the_failure_count():
    breaker = make_breaker(FakeClock())

    breaker.record_failure()
    breaker.record_failure()
    breaker.record_success()
    breaker.record_failure()
    breaker.record_failure()

    assert breaker.state == "closed"


def test_half_open_after_cooldown_allows_one_request():
    clock = FakeClock()
    breaker = make_breaker(clock)
    for _ in range(3):
        breaker.record_failure()

    clock.advance(29)
    assert not breaker.allow_request()

    clock.advance(1)
    assert breaker.allow_request()
    assert breaker.state == "half_open"
    assert not breaker.allow_request()


def test_half_open_success_closes_the_breaker():
    clock = FakeClock()
    breaker = make_breaker(clock)
    for _ in range(3):
        breaker.record_failure()
    clock.advance(30)
    breaker.allow_request()

    breaker.record_success()

    assert breaker.state == "closed"
    assert breaker.allow_request()


def test_half_open_failure_reopens_the_breaker():
    clock = FakeClock()
    breaker = make_breaker(clock)
    for _ in range(3):
        breaker.record_failure()
    clock.advance(30)
    breaker.allow_request()

    breaker.record_failure()

    assert breaker.state == "open"
    assert not breaker.allow_request()
    clock.advance(30)
    assert breaker.allow_request()
