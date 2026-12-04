"""E2/E3 — constant load: ramp to USERS, hold for DURATION seconds.

Env: USERS (default 200), DURATION (default 600), SPAWN_RATE (default 10).
"""
import os

from locust import LoadTestShape


class ConstantLoad(LoadTestShape):
    users = int(os.environ.get('USERS', '200'))
    duration = int(os.environ.get('DURATION', '600'))
    spawn_rate = float(os.environ.get('SPAWN_RATE', '10'))

    def tick(self):
        if self.get_run_time() >= self.duration:
            return None
        return self.users, self.spawn_rate
