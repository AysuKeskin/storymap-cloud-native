"""E4 (optional) — spike: BASE users, sudden jump to PEAK, back to BASE.

Shows how fast the HPA reacts. Env: BASE (50), PEAK (300), and the phase
lengths BEFORE (120 s), SPIKE (300 s), AFTER (300 s).
"""
import os

from locust import LoadTestShape


class SpikeLoad(LoadTestShape):
    base = int(os.environ.get('BASE', '50'))
    peak = int(os.environ.get('PEAK', '300'))
    phases = [int(os.environ.get(k, d)) for k, d in (('BEFORE', '120'), ('SPIKE', '300'), ('AFTER', '300'))]

    def tick(self):
        t = self.get_run_time()
        before, spike, after = self.phases
        if t < before:
            return self.base, 10
        if t < before + spike:
            return self.peak, 50
        if t < before + spike + after:
            return self.base, 50
        return None
