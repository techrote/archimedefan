"""Uncertainty arithmetic with explicit covariance and interpretation.

These functions report standard/expanded uncertainties conditional on supplied
components. A coverage factor of two is not automatically a 95% confidence
interval. Correlation is a property of the measurement process, not a shortcut
for obtaining a smaller uncertainty. See NIST TN 1297, Appendix A.
"""

from __future__ import annotations

import math
from typing import Callable, Sequence

import numpy as np


def validate_covariance(covariance: Sequence[Sequence[float]], size: int | None = None) -> np.ndarray:
    cov = np.asarray(covariance, dtype=float)
    if cov.ndim != 2 or cov.shape[0] != cov.shape[1] or (size is not None and cov.shape != (size, size)):
        raise ValueError("covariance must be square and match the input dimension")
    if not np.all(np.isfinite(cov)):
        raise ValueError("covariance must be finite")
    if np.any(np.diag(cov) < 0):
        raise ValueError("covariance diagonal must be non-negative")
    # Test the normalized correlation matrix, not a tolerance in mixed units.
    scale = np.sqrt(np.diag(cov))
    active = scale > 0
    if np.any(cov[~active, :] != 0) or np.any(cov[:, ~active] != 0):
        raise ValueError("zero-variance inputs cannot have nonzero covariance")
    if np.any(active):
        normalized = cov[np.ix_(active, active)] / np.outer(scale[active], scale[active])
        if not np.allclose(normalized, normalized.T, rtol=1e-10, atol=1e-12):
            raise ValueError("covariance must be symmetric")
        if float(np.linalg.eigvalsh((normalized + normalized.T) * .5).min()) < -1e-10:
            raise ValueError("covariance must be positive semidefinite")
    return (cov + cov.T) * .5


def standard_uncertainty(sensitivity: Sequence[float], covariance: Sequence[Sequence[float]]) -> float:
    jac = np.asarray(sensitivity, dtype=float)
    if jac.ndim != 1 or not np.all(np.isfinite(jac)):
        raise ValueError("sensitivity must be a finite one-dimensional vector")
    cov = validate_covariance(covariance, len(jac))
    variance = float(jac @ cov @ jac)
    if not math.isfinite(variance):
        raise ValueError("uncertainty propagation overflowed")
    return math.sqrt(max(0.0, variance))


def numerical_jacobian(
    function: Callable[[np.ndarray], Sequence[float] | float],
    values: Sequence[float], scales: Sequence[float] | None = None,
) -> np.ndarray:
    """Central differences, with explicit input scales for quantities near zero."""
    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or not np.all(np.isfinite(x)):
        raise ValueError("values must be a finite one-dimensional vector")
    s = np.maximum(np.abs(x), 1.0) if scales is None else np.asarray(scales, dtype=float)
    if s.shape != x.shape or not np.all(np.isfinite(s)) or np.any(s <= 0):
        raise ValueError("scales must be positive finite values matching input dimension")
    y = np.atleast_1d(np.asarray(function(x), dtype=float))
    if y.ndim != 1 or not np.all(np.isfinite(y)):
        raise ValueError("function must return a finite scalar or one-dimensional vector")
    jac = np.empty((len(y), len(x)))
    step_scale = np.cbrt(np.finfo(float).eps)
    for i in range(len(x)):
        step = step_scale * max(abs(x[i]), s[i])
        xp, xm = x.copy(), x.copy()
        xp[i] += step
        xm[i] -= step
        yp = np.atleast_1d(np.asarray(function(xp), dtype=float))
        ym = np.atleast_1d(np.asarray(function(xm), dtype=float))
        if yp.shape != y.shape or ym.shape != y.shape or not np.all(np.isfinite(yp)) or not np.all(np.isfinite(ym)):
            raise ValueError("function is not finite with consistent shape near supplied inputs")
        jac[:, i] = (yp - ym) / (2 * step)
    return jac


def propagate_linear(
    function: Callable[[np.ndarray], Sequence[float] | float], values: Sequence[float],
    covariance: Sequence[Sequence[float]], scales: Sequence[float] | None = None,
) -> dict:
    """First-order law of propagation of uncertainty, including correlations."""
    x = np.asarray(values, dtype=float)
    cov = validate_covariance(covariance, len(x))
    y = np.atleast_1d(np.asarray(function(x), dtype=float))
    if not np.all(np.isfinite(y)):
        raise ValueError("output must be finite")
    jac = numerical_jacobian(function, x, scales)
    out_cov = jac @ cov @ jac.T
    validate_covariance(out_cov, len(y))
    return {
        "estimate": y.tolist(), "sensitivity": jac.tolist(),
        "covariance": out_cov.tolist(),
        "standard_uncertainty": np.sqrt(np.maximum(0, np.diag(out_cov))).tolist(),
        "method": "first_order_covariance_propagation",
        "interpretation": "Conditional on the measurement equation and supplied covariance; nonlinear and unmodelled effects are not covered.",
    }


def paired_comparison(
    reference: Sequence[float], candidate: Sequence[float],
    shared_relative_standard_uncertainty: float = 0.0,
    shared_absolute_standard_uncertainty: float = 0.0,
    independent_reference_standard_uncertainty: float = 0.0,
    independent_candidate_standard_uncertainty: float = 0.0,
    coverage_factor: float = 2.0,
) -> dict:
    """Mean paired difference B-A including shared calibration errors.

    A truly common additive calibration error cancels from B-A. A common scale
    error contributes (B-A)*u_scale, rather than independent errors on A and B.
    Independent components here are uncertainties of each group mean, so they
    are deliberately not divided by sqrt(n) again.
    """
    a, b = np.asarray(reference, dtype=float), np.asarray(candidate, dtype=float)
    if a.ndim != 1 or b.shape != a.shape or len(a) < 2 or not np.all(np.isfinite(a)) or not np.all(np.isfinite(b)):
        raise ValueError("at least two finite matched observations per group are required")
    uncertainties = [shared_relative_standard_uncertainty, shared_absolute_standard_uncertainty,
                     independent_reference_standard_uncertainty, independent_candidate_standard_uncertainty]
    if any(not math.isfinite(x) or x < 0 for x in uncertainties):
        raise ValueError("standard uncertainties must be finite and non-negative")
    if not math.isfinite(coverage_factor) or coverage_factor <= 0:
        raise ValueError("coverage_factor must be positive and finite")
    differences = b-a
    mean = float(differences.mean())
    ua = float(differences.std(ddof=1) / math.sqrt(len(a)))
    shared_scale = mean * shared_relative_standard_uncertainty
    ub = math.sqrt(shared_scale**2 + independent_reference_standard_uncertainty**2 + independent_candidate_standard_uncertainty**2)
    uc = math.hypot(ua, ub)
    expanded = coverage_factor * uc
    return {
        "paired_repeats": len(a), "difference_candidate_minus_reference": mean,
        "reference_mean": float(a.mean()), "candidate_mean": float(b.mean()),
        "type_a_standard_uncertainty": ua,
        "type_b_standard_uncertainty": ub,
        "shared_scale_contribution": abs(shared_scale),
        "shared_additive_contribution": 0.0,
        "assumed_shared_additive_standard_uncertainty": shared_absolute_standard_uncertainty,
        "combined_standard_uncertainty": uc, "coverage_factor": coverage_factor,
        "expanded_uncertainty": expanded, "expanded_interval": [mean-expanded, mean+expanded],
        "interpretation": "Expanded standard-uncertainty interval; a coverage probability is not established. Paired repeats must be independent blocks with genuinely shared calibration.",
    }
