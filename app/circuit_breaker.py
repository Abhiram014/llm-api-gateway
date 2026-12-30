import time


class CircuitBreaker:
    """Stops calling a provider that keeps failing, then tests it again after a cool-down."""

    def __init__(
        self, failure_threshold: int = 5, reset_seconds: float = 30.0, clock=time.monotonic
    ):
        self.failure_threshold = failure_threshold
        self.reset_seconds = reset_seconds
        self.clock = clock
        self.state = "closed"
        self.failures = 0
        self.opened_at = 0.0

    def allow_request(self) -> bool:
        """May we call the provider right now?"""
        if self.state == "closed":
            return True
        if self.state == "open" and self.clock() - self.opened_at >= self.reset_seconds:
            self.state = "half_open"
            return True
        return False

    def record_success(self) -> None:
        self.state = "closed"
        self.failures = 0

    def record_failure(self) -> None:
        self.failures += 1
        if self.state == "half_open" or self.failures >= self.failure_threshold:
            self.state = "open"
            self.opened_at = self.clock()
