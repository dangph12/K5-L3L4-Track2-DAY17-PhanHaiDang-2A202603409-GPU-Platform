"""Section 2 · autoscaling policies.  YOU EDIT THIS FILE (policy_queue).

A policy is called every DECIDE_EVERY seconds with an observation and a dict it may use
as memory. It returns the number of workers it wants (the controller clamps to [MIN, MAX]).

    Obs fields:
      t            seconds since start
      waiting      tasks in the queue, not started
      running      tasks being served right now
      ready        workers that finished cold start and take work
      starting     workers still in cold start (they cost money, serve nothing)
      cpu          mean CPU utilisation of ready workers, 0..1
      cold_s       cold start of one worker, seconds (from your Section 1 result)
      capacity     tasks/s one ready worker can serve
"""
from __future__ import annotations

import math
from dataclasses import dataclass

MIN_WORKERS, MAX_WORKERS = 1, 16
DECIDE_EVERY = 5


@dataclass
class Obs:
    t: float
    waiting: int
    running: int
    ready: int
    starting: int
    cpu: float
    cold_s: float
    capacity: float


def policy_cpu(obs: Obs, mem: dict) -> int:
    """Baseline, shaped like the Kubernetes HPA: desired = ceil(current * metric / target),
    tolerance 10 %, scale-down only after the recommendation has stayed lower for 30 s."""
    target, tol, window = 0.60, 0.10, 30
    current = obs.ready + obs.starting
    ratio = obs.cpu / target
    desired = current if abs(ratio - 1) <= tol else math.ceil(current * ratio)
    hist = mem.setdefault("recs", [])
    hist.append((obs.t, desired))
    mem["recs"] = hist = [(t, d) for t, d in hist if obs.t - t <= window]
    if desired < current:
        desired = max(d for _, d in hist)
    return desired


def policy_queue(obs: Obs, mem: dict) -> int:
    """Queue- and arrival-rate-aware autoscaler accounting for cold start and starting workers.

    Principles:
      1. Estimate arrival rate from served throughput + queue growth (dt = DECIDE_EVERY).
      2. Project upward arrival trend ahead proportional to cold_s so workers boot in time.
      3. Add backlog drain capacity sized to queue / drain_horizon.
      4. Compare desired total against (ready + starting) so booting workers are counted once.
      5. Never scale down while queue is non-empty; apply a cold-start-aware stabilization window.
    """
    cap = max(1e-6, obs.capacity)
    current = obs.ready + obs.starting

    prev_t = mem.get("prev_t")
    prev_wait = mem.get("prev_wait", 0)
    prev_ready = mem.get("prev_ready", obs.ready)

    if prev_t is None or obs.t <= prev_t:
        inst_lam = float(obs.running + obs.waiting)
        lam_ema = inst_lam
        slope = 0.0
    else:
        dt = float(obs.t - prev_t)
        if obs.waiting > 0 or prev_wait > 0:
            avg_served_rate = max(float(obs.running), 0.5 * (prev_ready + obs.ready) * cap)
        else:
            avg_served_rate = float(obs.running)
        inst_lam = max(0.0, avg_served_rate + (obs.waiting - prev_wait) / dt)
        prev_ema = mem.get("lam_ema", inst_lam)
        alpha = 0.6
        lam_ema = alpha * inst_lam + (1.0 - alpha) * prev_ema
        prev_slope = mem.get("slope", 0.0)
        inst_slope = (lam_ema - prev_ema) / dt
        slope = 0.5 * inst_slope + 0.5 * prev_slope

    mem["prev_t"] = obs.t
    mem["prev_wait"] = obs.waiting
    mem["prev_ready"] = obs.ready
    mem["lam_ema"] = lam_ema
    mem["slope"] = slope

    # Forecast arrival rate across cold-start lead time (bounded to avoid overshooting noise)
    lead_s = min(obs.cold_s, 25.0)
    projected_lam = max(inst_lam, lam_ema) + max(0.0, slope) * lead_s * 0.6

    # Drain backlog over a horizon that respects cold_s (don't over-spawn for short spikes)
    drain_s = max(float(DECIDE_EVERY), 0.5 * obs.cold_s)
    backlog_rate = obs.waiting / drain_s if obs.waiting > 0 else 0.0

    # Target ~80% utilisation for headroom against Poisson arrival variance
    target_util = 0.80
    raw_desired = math.ceil((projected_lam / target_util + backlog_rate) / cap)
    raw_desired = max(MIN_WORKERS, min(MAX_WORKERS, raw_desired))

    # Stabilization window for scale-down (avoid thrashing and re-paying cold_s)
    cooldown = max(15.0, min(30.0, obs.cold_s))
    hist = mem.setdefault("recs", [])
    hist.append((obs.t, raw_desired))
    hist = [(t, d) for t, d in hist if obs.t - t <= cooldown]
    mem["recs"] = hist

    desired = raw_desired
    if desired < current:
        if obs.waiting > 0:
            desired = current
        else:
            desired = min(current, max(d for _, d in hist))

    return max(MIN_WORKERS, min(MAX_WORKERS, desired))


POLICIES = {"cpu": policy_cpu, "queue": policy_queue}
