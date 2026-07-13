"""Kalman filter for a TIME-VARYING hedge ratio (Option B live-beta path).

The static pipeline estimates the hedge ratio once by OLS on the formation
window and then freezes  spread = log(P_i) - (alpha + beta * log(P_j))  for the
whole 6-month trading window. The true relationship drifts, so a stale beta
stops cancelling the common sector move and the z-score fires on drift that is
not really mean-reverting.

Here we let the regression coefficients evolve as a random walk and re-estimate
them every day with a linear Kalman filter (the classic "Kalman pairs" setup,
Chan 2013):

    state       theta_t = [alpha_t, beta_t]          (random walk)
                theta_t = theta_{t-1} + w_t ,  w_t ~ N(0, W)
    observation y_t = x_t . theta_t + eps_t ,    eps_t ~ N(0, R)
                y_t = log(P_i,t) ,  x_t = [1, log(P_j,t)]

The state-noise covariance uses Chan's one-scalar parameterization
    W = delta / (1 - delta) * I2
so a single knob `delta` controls how fast the hedge ratio adapts (bigger delta
=> faster, noisier beta; delta -> 0 recovers the frozen-beta limit).

We do NOT trade the filter's innovation here (that is the rejected Option A). We
only use the filtered coefficients theta_t = [alpha_t, beta_t]; the caller
rebuilds a live spread from them and z-scores it against a rolling window.
The innovation e_t and its variance Q_t are returned too (cheap, useful for
diagnostics), but Option B ignores them.
"""
from __future__ import annotations

import numpy as np


def filter_beta(log_i, log_j, theta0, P0, R, delta):
    """Run the 2-state Kalman filter over aligned log-price arrays.

    Parameters
    ----------
    log_i, log_j : 1-D arrays of log prices for stock i (y) and stock j (x),
                   same length, chronological, no gaps/NaNs.
    theta0       : initial state [alpha0, beta0] (e.g. the formation OLS fit).
    P0           : 2x2 initial state covariance (diffuse -> large diagonal).
    R            : observation-noise variance (scalar), e.g. formation residual var.
    delta        : Chan drift knob; W = delta/(1-delta) * I2.

    Returns
    -------
    dict with per-day arrays (length == len(log_i)), each the FILTERED value
    after seeing that day's observation (no lookahead):
        alpha : alpha_t
        beta  : beta_t
        e     : innovation e_t = y_t - x_t . theta_{t|t-1}   (one-step forecast error)
        Q     : innovation variance Q_t = x_t . P_{t|t-1} . x_t + R
    """
    y = np.asarray(log_i, dtype=float)
    x1 = np.asarray(log_j, dtype=float)
    n = y.shape[0]

    theta = np.asarray(theta0, dtype=float).copy()      # [alpha, beta]
    P = np.asarray(P0, dtype=float).copy()               # 2x2
    W = (delta / (1.0 - delta)) * np.eye(2)              # state-noise covariance

    alpha_out = np.empty(n)
    beta_out = np.empty(n)
    e_out = np.empty(n)
    Q_out = np.empty(n)

    for t in range(n):
        x = np.array([1.0, x1[t]])                       # regressor incl. intercept

        # predict: random-walk state, covariance grows by W
        P = P + W

        # innovation (one-step-ahead forecast error) and its variance
        y_hat = x @ theta
        e = y[t] - y_hat
        Q = x @ P @ x + R

        # update: Kalman gain, correct the state, shrink the covariance
        K = (P @ x) / Q
        theta = theta + K * e
        P = P - np.outer(K, x) @ P

        alpha_out[t] = theta[0]
        beta_out[t] = theta[1]
        e_out[t] = e
        Q_out[t] = Q

    return {"alpha": alpha_out, "beta": beta_out, "e": e_out, "Q": Q_out}
