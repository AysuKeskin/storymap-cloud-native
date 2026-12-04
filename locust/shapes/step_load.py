"""E1 — step load: hold each user level for STEP_SECONDS, then step up.

Env: STEPS (default "25,50,100,200,300,400"), STEP_SECONDS (default 180),
SPAWN_RATE (users/s while stepping, default 10).
"""
import os

from locust import LoadTestShape


class StepLoad(LoadTestShape):
    steps = [int(x) for x in os.environ.get('STEPS', '25,50,100,200,300,400').split(',')]
    step_seconds = int(os.environ.get('STEP_SECONDS', '180'))
    spawn_rate = float(os.environ.get('SPAWN_RATE', '10'))

    def tick(self):
        step = int(self.get_run_time() // self.step_seconds)
        if step >= len(self.steps):
            return None  # stop the test
        return self.steps[step], self.spawn_rate
