"""Experiment statistical engine: ITT lift, 95% confidence intervals, hypothesis tests, and balance checks."""

from __future__ import annotations

import math
import numpy as np
import pandas as pd
from scipy import stats


def compute_experiment_stats(exp_users_df: pd.DataFrame) -> dict:
    """Compute Intent-to-Treat experiment lift, 95% CIs, Welch t-test, Mann-Whitney U,
    and extensive-margin buyer conversion test using all assigned users as denominator.
    """
    ctrl = exp_users_df.loc[exp_users_df["experiment_group"] == "control", "night_orders"].to_numpy()
    trt = exp_users_df.loc[exp_users_df["experiment_group"] == "free_delivery", "night_orders"].to_numpy()

    if len(ctrl) == 0 or len(trt) == 0:
        return {
            "control_users": int(len(ctrl)),
            "treatment_users": int(len(trt)),
            "control_night_orders": int(np.sum(ctrl)) if len(ctrl) else 0,
            "treatment_night_orders": int(np.sum(trt)) if len(trt) else 0,
            "control_orders_per_user": 0.0,
            "treatment_orders_per_user": 0.0,
            "abs_diff": 0.0,
            "abs_diff_ci_95": [0.0, 0.0],
            "lift_pct": 0.0,
            "lift_ci_95_pct": [0.0, 0.0],
            "welch_t_stat": 0.0,
            "welch_p_value": 1.0,
            "mann_whitney_p_value": 1.0,
            "control_any_night_pct": 0.0,
            "treatment_any_night_pct": 0.0,
            "conversion_p_value": 1.0,
        }

    ctrl_mean = float(np.mean(ctrl))
    trt_mean = float(np.mean(trt))
    diff = trt_mean - ctrl_mean
    se_diff = float(math.sqrt(np.var(trt, ddof=1) / len(trt) + np.var(ctrl, ddof=1) / len(ctrl)))
    ci_abs = [diff - 1.96 * se_diff, diff + 1.96 * se_diff]

    if ctrl_mean > 0 and diff != 0:
        rel_lift = (diff / ctrl_mean) * 100.0
        se_rel = abs(diff / ctrl_mean) * math.sqrt(
            (se_diff / diff) ** 2 + ((np.std(ctrl, ddof=1) / math.sqrt(len(ctrl))) / ctrl_mean) ** 2
        )
        ci_rel = [(diff / ctrl_mean - 1.96 * se_rel) * 100.0, (diff / ctrl_mean + 1.96 * se_rel) * 100.0]
    else:
        rel_lift = 0.0
        ci_rel = [0.0, 0.0]

    t_stat, p_val = stats.ttest_ind(trt, ctrl, equal_var=False)
    _, mw_p = stats.mannwhitneyu(trt, ctrl, alternative="two-sided")

    ctrl_conv = float(np.mean(ctrl > 0))
    trt_conv = float(np.mean(trt > 0))
    pooled_p = (np.sum(ctrl > 0) + np.sum(trt > 0)) / (len(ctrl) + len(trt))
    se_prop = math.sqrt(pooled_p * (1 - pooled_p) * (1 / len(ctrl) + 1 / len(trt))) if 0 < pooled_p < 1 else 1.0
    z_conv = (trt_conv - ctrl_conv) / se_prop
    p_conv = float(2 * (1 - stats.norm.cdf(abs(z_conv))))

    return {
        "control_users": int(len(ctrl)),
        "treatment_users": int(len(trt)),
        "control_night_orders": int(np.sum(ctrl)),
        "treatment_night_orders": int(np.sum(trt)),
        "control_orders_per_user": round(ctrl_mean, 6),
        "treatment_orders_per_user": round(trt_mean, 6),
        "abs_diff": round(diff, 6),
        "abs_diff_ci_95": [round(x, 6) for x in ci_abs],
        "lift_pct": round(rel_lift, 4),
        "lift_ci_95_pct": [round(x, 2) for x in ci_rel],
        "welch_t_stat": round(float(t_stat), 4),
        "welch_p_value": float(p_val),
        "mann_whitney_p_value": float(mw_p),
        "control_any_night_pct": round(ctrl_conv * 100.0, 2),
        "treatment_any_night_pct": round(trt_conv * 100.0, 2),
        "conversion_p_value": round(p_conv, 4),
    }
