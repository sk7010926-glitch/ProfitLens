"""V2-A Shared DiagnosticInsightEngine: Profit Doctor (NF-03), Automated Insights (FU-03) & Anomalies (NF-06)."""

from __future__ import annotations

import math
from typing import Any
import uuid

import numpy as np
import pandas as pd

from app.api.schemas.analytics import FilterState
from app.services.analytics_service import DISCLAIMERS, apply_filters, compute_dashboard

DIAGNOSTIC_DISCLAIMERS: dict[str, str] = {
    **DISCLAIMERS,
    "diagnostic_scope": (
        "Findings summarize observed historical patterns and statistical outliers under active "
        "filters only. Statistical association does not establish causation, and no recovery outcome is guaranteed."
    ),
    "anomaly_policy": (
        "Statistical anomaly detection is strictly read-only (Modified Z-score |M_i| > 3.5 when MAD > 0, "
        "else IQR fences [Q1 - 1.5*IQR, Q3 + 1.5*IQR] with n >= 12); flagged records are never altered or deleted."
    ),
}

_MOD_Z_SCALE = 0.6745
_MIN_ANOMALY_SAMPLE = 12
_MOD_Z_THRESHOLD = 3.5


def _round2(value: float) -> float:
    return round(float(value), 2) if math.isfinite(value) else 0.0


def _fmt_usd(value: float) -> str:
    sign = "-" if value < 0 else ""
    return f"{sign}${abs(value):,.2f}"


def _run_line_outlier_detector(
    filtered: pd.DataFrame,
    *,
    detector_id: str,
    label: str,
    unit: str,
    vals: np.ndarray,
    pos_indices: np.ndarray,
    min_n: int = _MIN_ANOMALY_SAMPLE,
    z_thresh: float = _MOD_Z_THRESHOLD,
) -> dict[str, Any]:
    """Run read-only Modified Z-score (MAD > 0) or IQR fence fallback (MAD == 0) over 1D order-line values."""
    n = int(len(vals))
    if n < min_n:
        return {
            "detector_id": detector_id,
            "label": label,
            "unit": unit,
            "status": "insufficient_sample",
            "method": "none",
            "sample_count": n,
            "flagged_count": 0,
            "flagged_rate_pct": 0.0,
            "median": round(float(np.median(vals)), 4) if n > 0 else None,
            "mad": None,
            "q1": None,
            "q3": None,
            "iqr": None,
            "lower_bound": None,
            "upper_bound": None,
            "threshold_description": f"Skipped: sample count ({n}) is below minimum threshold (n >= {min_n}).",
            "examples": [],
        }

    median = float(np.median(vals))
    mad = float(np.median(np.abs(vals - median)))
    q1 = float(np.percentile(vals, 25))
    q3 = float(np.percentile(vals, 75))
    iqr = float(q3 - q1)

    if mad > 1e-12:
        method = "modified_z_score"
        scores = _MOD_Z_SCALE * (vals - median) / mad
        mask = np.abs(scores) > z_thresh
        span = (z_thresh * mad) / _MOD_Z_SCALE
        lower_bound = median - span
        upper_bound = median + span
        threshold_desc = (
            f"Modified Z-score |M_i| > {z_thresh:.1f} "
            f"(Median={median:.2f}{unit}, MAD={mad:.2f}{unit}; bounds [{lower_bound:.2f}, {upper_bound:.2f}]{unit})"
        )
    elif iqr > 1e-12:
        method = "iqr_fallback"
        lower_bound = q1 - 1.5 * iqr
        upper_bound = q3 + 1.5 * iqr
        scores = np.where(
            vals < lower_bound,
            (vals - lower_bound) / iqr,
            np.where(vals > upper_bound, (vals - upper_bound) / iqr, 0.0),
        )
        mask = (vals < lower_bound) | (vals > upper_bound)
        threshold_desc = (
            f"MAD == 0; IQR fence fallback [Q1 - 1.5*IQR, Q3 + 1.5*IQR] = "
            f"[{lower_bound:.2f}, {upper_bound:.2f}]{unit} (Q1={q1:.2f}, Q3={q3:.2f}, IQR={iqr:.2f})"
        )
    else:
        method = "iqr_zero_variance"
        scores = np.zeros(n, dtype=np.float64)
        mask = np.zeros(n, dtype=bool)
        lower_bound = median
        upper_bound = median
        threshold_desc = (
            f"MAD == 0 and IQR == 0 (nearly uniform distribution centered at {median:.2f}{unit}); "
            "0 statistical outliers flagged."
        )

    flagged_local = np.flatnonzero(mask)
    flagged_count = int(len(flagged_local))
    examples: list[dict[str, Any]] = []

    if flagged_count > 0:
        # Rank extreme outliers deterministically by absolute score then original position
        order = np.argsort(-np.abs(scores[flagged_local]), kind="mergesort")[:10]
        top_local = flagged_local[order]
        order_ids = filtered["Order ID"].to_numpy()
        order_dates = filtered["Order Date"].dt.strftime("%Y-%m-%d").to_numpy()
        prod_ids = filtered["Product ID"].to_numpy()
        prod_names = filtered["Product Name"].to_numpy()
        cats = filtered["Category"].to_numpy()
        subcats = filtered["Sub-Category"].to_numpy()

        for loc_i in top_local:
            df_pos = int(pos_indices[loc_i])
            val = float(vals[loc_i])
            sc = float(scores[loc_i])
            examples.append(
                {
                    "order_id": str(order_ids[df_pos]),
                    "order_date": str(order_dates[df_pos]),
                    "product_id": str(prod_ids[df_pos]),
                    "product_name": str(prod_names[df_pos]),
                    "category": str(cats[df_pos]),
                    "sub_category": str(subcats[df_pos]),
                    "observed_value": _round2(val),
                    "score": _round2(sc),
                    "direction": "high" if val >= median else "low",
                }
            )

    return {
        "detector_id": detector_id,
        "label": label,
        "unit": unit,
        "status": "flagged" if flagged_count > 0 else "clean",
        "method": method,
        "sample_count": n,
        "flagged_count": flagged_count,
        "flagged_rate_pct": _round2((flagged_count / n) * 100.0) if n > 0 else 0.0,
        "median": round(median, 4),
        "mad": round(mad, 4),
        "q1": round(q1, 4),
        "q3": round(q3, 4),
        "iqr": round(iqr, 4),
        "lower_bound": round(lower_bound, 4) if lower_bound is not None else None,
        "upper_bound": round(upper_bound, 4) if upper_bound is not None else None,
        "threshold_description": threshold_desc,
        "examples": examples,
    }


def _run_monthly_series_detector(
    trends: list[dict[str, Any]],
    *,
    detector_id: str,
    label: str,
    field_key: str,
    min_n: int = _MIN_ANOMALY_SAMPLE,
    z_thresh: float = _MOD_Z_THRESHOLD,
) -> dict[str, Any]:
    """Detect statistical spikes or drops in aggregated monthly Sales/Profit series."""
    n = len(trends)
    vals = np.array([float(pt[field_key]) for pt in trends], dtype=np.float64) if n > 0 else np.array([], dtype=np.float64)
    if n < min_n:
        return {
            "detector_id": detector_id,
            "label": label,
            "unit": "$",
            "status": "insufficient_sample",
            "method": "none",
            "sample_count": n,
            "flagged_count": 0,
            "flagged_rate_pct": 0.0,
            "median": round(float(np.median(vals)), 2) if n > 0 else None,
            "mad": None,
            "q1": None,
            "q3": None,
            "iqr": None,
            "lower_bound": None,
            "upper_bound": None,
            "threshold_description": f"Skipped: monthly period count ({n}) is below minimum threshold (n >= {min_n}).",
            "examples": [],
        }

    median = float(np.median(vals))
    mad = float(np.median(np.abs(vals - median)))
    q1 = float(np.percentile(vals, 25))
    q3 = float(np.percentile(vals, 75))
    iqr = float(q3 - q1)

    if mad > 1e-12:
        method = "modified_z_score"
        scores = _MOD_Z_SCALE * (vals - median) / mad
        mask = np.abs(scores) > z_thresh
        span = (z_thresh * mad) / _MOD_Z_SCALE
        lower_bound = median - span
        upper_bound = median + span
        threshold_desc = (
            f"Modified Z-score |M_i| > {z_thresh:.1f} across {n} months "
            f"(Median={_fmt_usd(median)}, MAD={_fmt_usd(mad)})"
        )
    elif iqr > 1e-12:
        method = "iqr_fallback"
        lower_bound = q1 - 1.5 * iqr
        upper_bound = q3 + 1.5 * iqr
        scores = np.where(
            vals < lower_bound,
            (vals - lower_bound) / iqr,
            np.where(vals > upper_bound, (vals - upper_bound) / iqr, 0.0),
        )
        mask = (vals < lower_bound) | (vals > upper_bound)
        threshold_desc = (
            f"MAD == 0; IQR fence [{_fmt_usd(lower_bound)}, {_fmt_usd(upper_bound)}] across {n} months"
        )
    else:
        method = "iqr_zero_variance"
        scores = np.zeros(n, dtype=np.float64)
        mask = np.zeros(n, dtype=bool)
        lower_bound = median
        upper_bound = median
        threshold_desc = f"Zero monthly IQR variance centered at {_fmt_usd(median)}."

    flagged_indices = np.flatnonzero(mask)
    flagged_count = int(len(flagged_indices))
    examples = [
        {
            "period": str(trends[int(i)]["period"]),
            "observed_value": _round2(float(vals[int(i)])),
            "score": _round2(float(scores[int(i)])),
            "direction": "high" if float(vals[int(i)]) >= median else "low",
        }
        for i in flagged_indices[:10]
    ]

    return {
        "detector_id": detector_id,
        "label": label,
        "unit": "$",
        "status": "flagged" if flagged_count > 0 else "clean",
        "method": method,
        "sample_count": n,
        "flagged_count": flagged_count,
        "flagged_rate_pct": _round2((flagged_count / n) * 100.0),
        "median": round(median, 2),
        "mad": round(mad, 2),
        "q1": round(q1, 2),
        "q3": round(q3, 2),
        "iqr": round(iqr, 2),
        "lower_bound": round(lower_bound, 2),
        "upper_bound": round(upper_bound, 2),
        "threshold_description": threshold_desc,
        "examples": examples,
    }


def _build_loss_diagnoses(
    dash: dict[str, Any],
    *,
    sales_arr: np.ndarray | None = None,
    profit_arr: np.ndarray | None = None,
    disc_ratio_arr: np.ndarray | None = None,
) -> list[dict[str, Any]]:
    """Generate NF-03 Profit Doctor diagnostic findings strictly from filtered dashboard aggregates."""
    findings: list[dict[str, Any]] = []
    kpis = dash["kpis"]
    row_count = int(dash["row_count"])
    total_sales = float(kpis["total_sales"])
    total_profit = float(kpis["total_order_line_profit"])
    margin_pct = kpis["profit_margin_pct"]
    total_loss = float(kpis["total_loss_amount"])
    loss_lines = int(kpis["loss_making_lines"])
    loss_line_rate = float(kpis["loss_making_line_rate_pct"] or 0.0)
    net_loss_orders = int(kpis["net_loss_making_orders"])
    net_loss_order_rate = float(kpis["net_loss_making_order_rate_pct"] or 0.0)

    # 1. Overall Order-Line Margin & Net Loss Burden
    if margin_pct is not None and margin_pct < 0.0:
        overall_sev = "critical"
    elif total_loss > 0.0 and (loss_line_rate >= 15.0 or net_loss_order_rate >= 15.0):
        overall_sev = "warning"
    else:
        overall_sev = "info"

    margin_label = f"{margin_pct:.2f}%" if margin_pct is not None else "N/A (Total Sales <= $0)"
    findings.append(
        {
            "id": "diag-overall-loss-burden",
            "kind": "loss_diagnosis",
            "severity": overall_sev,
            "title": (
                f"Net Negative Margin ({margin_label}) Across Active Slice"
                if overall_sev == "critical"
                else f"Observed Loss Exposure: {_fmt_usd(total_loss)} Across {loss_lines:,} Order Lines"
            ),
            "observation": (
                f"In the filtered slice ({row_count:,} order lines, {_fmt_usd(total_sales)} sales), "
                f"reported order-line profit totals {_fmt_usd(total_profit)} ({margin_label} margin). "
                f"{loss_lines:,} lines ({loss_line_rate:.2f}%) and {net_loss_orders:,} unique orders "
                f"({net_loss_order_rate:.2f}%) recorded negative profit totaling {_fmt_usd(total_loss)} in gross losses."
            ),
            "threshold_applied": "Critical if Profit Margin < 0%; Warning if Loss-Line/Order Rate >= 15%; else Info",
            "limitation": "Reflects order-line reported profit only (excludes COGS detail, overhead, and taxes).",
            "metrics": {
                "total_sales": total_sales,
                "total_order_line_profit": total_profit,
                "profit_margin_pct": margin_pct,
                "total_loss_amount": total_loss,
                "loss_making_lines": loss_lines,
                "net_loss_making_orders": net_loss_orders,
            },
        }
    )

    # 2. Sub-Category Bleeders
    subcats = sorted(
        dash.get("by_sub_category", []),
        key=lambda r: (float(r["profit"]), -float(r["loss_amount"])),
    )
    negative_subcats = [r for r in subcats if float(r["profit"]) < 0.0]
    if negative_subcats:
        worst = negative_subcats[0]
        top_names = ", ".join(
            f"{r['sub_category']} ({_fmt_usd(float(r['profit']))})"
            for r in negative_subcats[:3]
        )
        combined_neg_loss = round(sum(float(r["loss_amount"]) for r in negative_subcats), 2)
        findings.append(
            {
                "id": "diag-subcategory-bleeders",
                "kind": "loss_diagnosis",
                "severity": "critical",
                "title": f"{len(negative_subcats)} Net Loss-Making Sub-Category Group(s) Led by {worst['sub_category']}",
                "observation": (
                    f"Negative cumulative order-line profit is observed in {len(negative_subcats)} sub-category "
                    f"group(s): {top_names}. Together these sub-categories account for {_fmt_usd(combined_neg_loss)} "
                    f"of gross line losses; {worst['sub_category']} ({worst['category']}) shows "
                    f"{worst['profit_margin_pct']}% margin at {worst['avg_discount_pct']}% average discount."
                ),
                "threshold_applied": "Triggered when Sub-Category cumulative order-line profit < $0.00",
                "limitation": "Category mix, fulfillment cost, and supplier pricing are not modeled as causal factors.",
                "metrics": {
                    "negative_sub_category_count": len(negative_subcats),
                    "worst_sub_category": worst["sub_category"],
                    "worst_profit": worst["profit"],
                    "worst_margin_pct": worst["profit_margin_pct"],
                    "worst_avg_discount_pct": worst["avg_discount_pct"],
                    "combined_loss_amount": combined_neg_loss,
                },
            }
        )
    elif subcats:
        lowest = subcats[0]
        findings.append(
            {
                "id": "diag-subcategory-margin-watch",
                "kind": "loss_diagnosis",
                "severity": "warning" if float(lowest["loss_amount"]) > 0 else "info",
                "title": f"Lowest Sub-Category Profit Observed in {lowest['sub_category']}",
                "observation": (
                    f"No sub-category has net negative cumulative profit under current filters; the lowest profit "
                    f"sub-category is {lowest['sub_category']} ({_fmt_usd(float(lowest['profit']))}, "
                    f"{lowest['profit_margin_pct']}% margin, {_fmt_usd(float(lowest['loss_amount']))} gross line losses)."
                ),
                "threshold_applied": "All sub-categories >= $0.00 cumulative profit; surfaced lowest profit group",
                "limitation": "Positive sub-category totals may still contain individual loss-making SKUs.",
                "metrics": {
                    "lowest_sub_category": lowest["sub_category"],
                    "profit": lowest["profit"],
                    "loss_amount": lowest["loss_amount"],
                },
            }
        )

    # 3. High-Discount Tier Association (>20% vs <=20%) using unrounded sums when arrays are available
    tiers = dash.get("by_discount_tier", [])
    if tiers:
        if sales_arr is not None and profit_arr is not None and disc_ratio_arr is not None:
            hi_mask = disc_ratio_arr > (0.20 + 1e-6)
            lo_mask = ~hi_mask
            hi_lines = int(hi_mask.sum())
            hi_loss_lines = int((hi_mask & (profit_arr < 0.0)).sum())
            hi_profit = _round2(float(profit_arr[hi_mask].sum())) if hi_lines > 0 else 0.0
            hi_sales = _round2(float(sales_arr[hi_mask].sum())) if hi_lines > 0 else 0.0
            lo_lines = int(lo_mask.sum())
            lo_loss_lines = int((lo_mask & (profit_arr < 0.0)).sum())
            lo_profit = _round2(float(profit_arr[lo_mask].sum())) if lo_lines > 0 else 0.0
        else:
            high_tiers = [t for t in tiers if float(t["discount_min"]) > 0.20 + 1e-6]
            low_tiers = [t for t in tiers if float(t["discount_max"]) <= 0.20 + 1e-6]
            hi_lines = sum(int(t["line_count"]) for t in high_tiers)
            hi_loss_lines = sum(int(t["loss_line_count"]) for t in high_tiers)
            hi_profit = round(sum(float(t["profit"]) for t in high_tiers), 2)
            hi_sales = round(sum(float(t["sales"]) for t in high_tiers), 2)
            lo_lines = sum(int(t["line_count"]) for t in low_tiers)
            lo_loss_lines = sum(int(t["loss_line_count"]) for t in low_tiers)
            lo_profit = round(sum(float(t["profit"]) for t in low_tiers), 2)

        if hi_lines > 0:
            hi_loss_rate = _round2((hi_loss_lines / hi_lines) * 100.0)
            lo_loss_rate = _round2((lo_loss_lines / lo_lines) * 100.0) if lo_lines > 0 else 0.0
            sev = "critical" if hi_profit < 0 else ("warning" if hi_loss_rate >= 30.0 else "info")
            findings.append(
                {
                    "id": "diag-high-discount-association",
                    "kind": "loss_diagnosis",
                    "severity": sev,
                    "title": f"Orders Above 20% Discount Coincide With {_fmt_usd(hi_profit)} Profit ({hi_loss_rate:.1f}% Loss Rate)",
                    "observation": (
                        f"Across {hi_lines:,} lines discounted above 20%, cumulative profit is {_fmt_usd(hi_profit)} "
                        f"on {_fmt_usd(hi_sales)} sales with {hi_loss_rate:.2f}% loss-making lines, compared to "
                        f"{lo_loss_rate:.2f}% loss-making lines ({_fmt_usd(lo_profit)} profit) at <=20% discount. "
                        "This reflects historical association under active filters and does not prove causation."
                    ),
                    "threshold_applied": "Tier comparison > 20% vs <= 20% discount (Critical if >20% tier profit < $0)",
                    "limitation": "Confounding factors such as clearance inventory or product category may co-occur with higher discounts.",
                    "metrics": {
                        "gt_20_line_count": hi_lines,
                        "gt_20_loss_rate_pct": hi_loss_rate,
                        "gt_20_profit": hi_profit,
                        "lte_20_line_count": lo_lines,
                        "lte_20_loss_rate_pct": lo_loss_rate,
                        "lte_20_profit": lo_profit,
                    },
                }
            )

    # 4. Geographic Region / State Disparity
    states = sorted(dash.get("by_state", []), key=lambda r: (float(r["profit"]), -float(r["loss_amount"])))
    neg_states = [s for s in states if float(s["profit"]) < 0.0]
    if neg_states:
        worst_st = neg_states[0]
        top_st = ", ".join(f"{s['state']} ({_fmt_usd(float(s['profit']))})" for s in neg_states[:3])
        findings.append(
            {
                "id": "diag-geographic-loss-states",
                "kind": "loss_diagnosis",
                "severity": "warning",
                "title": f"{len(neg_states)} State(s) Show Net Negative Profit, Deepest in {worst_st['state']}",
                "observation": (
                    f"Net negative state-level profit is observed in {len(neg_states)} jurisdiction(s): {top_st}. "
                    f"{worst_st['state']} records {worst_st['profit_margin_pct']}% margin across "
                    f"{worst_st['line_count']:,} lines with {worst_st['avg_discount_pct']}% mean discount."
                ),
                "threshold_applied": "Triggered when State cumulative order-line profit < $0.00",
                "limitation": "Regional pricing, local promotions, and fulfillment distance are not separated.",
                "metrics": {
                    "negative_state_count": len(neg_states),
                    "worst_state": worst_st["state"],
                    "worst_state_profit": worst_st["profit"],
                    "worst_state_loss_amount": worst_st["loss_amount"],
                },
            }
        )

    # 5. Top Product Bleeder (composite (Product ID, Product Name))
    products = dash.get("by_product", [])
    neg_products = [p for p in products if float(p["total_profit"]) < 0.0]
    if neg_products:
        worst_prod = neg_products[0]
        collision_note = (
            " (Note: Product ID/Name metadata collision flagged; metrics use composite (Product ID, Product Name) key.)"
            if worst_prod.get("has_id_collision") or worst_prod.get("has_name_collision")
            else ""
        )
        findings.append(
            {
                "id": "diag-worst-product-group",
                "kind": "loss_diagnosis",
                "severity": "warning",
                "title": f"Deepest Product-Level Loss: {worst_prod['product_name']} ({_fmt_usd(float(worst_prod['total_profit']))})",
                "observation": (
                    f"Product {worst_prod['product_id']} ('{worst_prod['product_name']}' in "
                    f"{worst_prod['sub_category']}) records {_fmt_usd(float(worst_prod['total_profit']))} "
                    f"total profit on {_fmt_usd(float(worst_prod['total_sales']))} sales across "
                    f"{worst_prod['line_count']:,} lines ({worst_prod['avg_discount_pct']}% average discount)."
                    f"{collision_note}"
                ),
                "threshold_applied": "Lowest cumulative profit grouped by composite (Product ID, Product Name)",
                "limitation": "Inspect full paginated SKU rankings in Product & Loss Inspector for secondary items.",
                "metrics": {
                    "product_id": worst_prod["product_id"],
                    "product_name": worst_prod["product_name"],
                    "total_sales": worst_prod["total_sales"],
                    "total_profit": worst_prod["total_profit"],
                    "avg_discount_pct": worst_prod["avg_discount_pct"],
                    "has_collision": bool(worst_prod.get("has_id_collision") or worst_prod.get("has_name_collision")),
                },
            }
        )

    return findings


def _build_business_insights(dash: dict[str, Any]) -> list[dict[str, Any]]:
    """Generate FU-03 Automated Business Insights (observational revenue/loss drivers & trends)."""
    findings: list[dict[str, Any]] = []
    kpis = dash["kpis"]
    total_sales = float(kpis["total_sales"])
    total_profit = float(kpis["total_order_line_profit"])
    total_loss = float(kpis["total_loss_amount"])

    # 1. Leading Category & Segment Share
    cats = sorted(dash.get("by_category", []), key=lambda c: float(c["sales"]), reverse=True)
    segs = sorted(dash.get("by_segment", []), key=lambda s: float(s["sales"]), reverse=True)
    if cats and total_sales > 0.0:
        top_cat = cats[0]
        cat_sales_share = _round2((float(top_cat["sales"]) / total_sales) * 100.0)
        best_margin_cat = max(
            [c for c in cats if c.get("profit_margin_pct") is not None],
            key=lambda c: float(c["profit_margin_pct"]),
            default=top_cat,
        )
        seg_text = (
            f" Within customer segments, {segs[0]['segment']} accounts for "
            f"{_round2((float(segs[0]['sales']) / total_sales) * 100.0):.1f}% of filtered sales."
            if segs
            else ""
        )
        findings.append(
            {
                "id": "insight-category-segment-drivers",
                "kind": "driver_insight",
                "severity": "info",
                "title": f"Revenue Concentration Led by {top_cat['category']} ({cat_sales_share:.1f}% Share)",
                "observation": (
                    f"{top_cat['category']} generates {_fmt_usd(float(top_cat['sales']))} ({cat_sales_share:.2f}% of "
                    f"total sales) and {_fmt_usd(float(top_cat['profit']))} order-line profit. "
                    f"The highest observed category profit margin is in {best_margin_cat['category']} "
                    f"({best_margin_cat['profit_margin_pct']}%).{seg_text}"
                ),
                "threshold_applied": "Ranked by descending filtered Sales share (> 0 denominator)",
                "limitation": "Top revenue concentration does not imply equivalent net margin contribution.",
                "metrics": {
                    "top_sales_category": top_cat["category"],
                    "top_sales_share_pct": cat_sales_share,
                    "best_margin_category": best_margin_cat["category"],
                    "best_margin_pct": best_margin_cat["profit_margin_pct"],
                },
            }
        )

    # 2. Loss Pareto Concentration across Sub-Categories
    subcats_by_loss = sorted(
        dash.get("by_sub_category", []),
        key=lambda r: float(r["loss_amount"]),
        reverse=True,
    )
    if subcats_by_loss and total_loss > 0.0:
        top3 = [r for r in subcats_by_loss[:3] if float(r["loss_amount"]) > 0.0]
        top3_loss = round(sum(float(r["loss_amount"]) for r in top3), 2)
        top3_share = _round2((top3_loss / total_loss) * 100.0)
        names = ", ".join(f"{r['sub_category']} ({_fmt_usd(float(r['loss_amount']))})" for r in top3)
        findings.append(
            {
                "id": "insight-pareto-loss-concentration",
                "kind": "driver_insight",
                "severity": "warning" if top3_share >= 50.0 else "info",
                "title": f"Top {len(top3)} Sub-Category(ies) Concentrate {top3_share:.1f}% of Gross Line Losses",
                "observation": (
                    f"Gross order-line losses totaling {_fmt_usd(total_loss)} are concentrated in {names}, "
                    f"accounting for {top3_share:.2f}% ({_fmt_usd(top3_loss)}) of total filtered loss exposure."
                ),
                "threshold_applied": "Top-3 Sub-Categories by gross loss_amount share (Warning if >= 50%)",
                "limitation": "Gross line losses sum negative lines before netting profitable transactions.",
                "metrics": {
                    "top3_loss_amount": top3_loss,
                    "top3_loss_share_pct": top3_share,
                    "total_loss_amount": total_loss,
                },
            }
        )

    # 3. Period-over-Period Monthly Shift & Peak/Trough
    trends = dash.get("trends", [])
    if len(trends) >= 2:
        latest = trends[-1]
        prior = trends[-2]
        sales_delta = round(float(latest["sales"]) - float(prior["sales"]), 2)
        profit_delta = round(float(latest["profit"]) - float(prior["profit"]), 2)
        peak_pt = max(trends, key=lambda t: float(t["sales"]))
        trough_pt = min(trends, key=lambda t: float(t["profit"]))
        findings.append(
            {
                "id": "insight-period-over-period-shift",
                "kind": "driver_insight",
                "severity": "info",
                "title": f"Latest Month ({latest['period']}) Shifted {_fmt_usd(sales_delta)} Sales vs {prior['period']}",
                "observation": (
                    f"Between {prior['period']} and {latest['period']}, monthly sales changed by {_fmt_usd(sales_delta)} "
                    f"(to {_fmt_usd(float(latest['sales']))}) while order-line profit changed by {_fmt_usd(profit_delta)} "
                    f"(to {_fmt_usd(float(latest['profit']))}). Across {len(trends)} active months, peak sales "
                    f"occurred in {peak_pt['period']} ({_fmt_usd(float(peak_pt['sales']))}) and lowest monthly profit "
                    f"occurred in {trough_pt['period']} ({_fmt_usd(float(trough_pt['profit']))})."
                ),
                "threshold_applied": "Consecutive final monthly buckets within active date range",
                "limitation": "Partial trailing months or filter slices may accentuate period-to-period swings.",
                "metrics": {
                    "latest_period": latest["period"],
                    "prior_period": prior["period"],
                    "sales_delta": sales_delta,
                    "profit_delta": profit_delta,
                    "peak_sales_period": peak_pt["period"],
                    "trough_profit_period": trough_pt["period"],
                },
            }
        )

    # 4. Non-Positive / Break-Even / Negative Total Sales Guard Observation
    if dash.get("contains_non_positive_rows") or kpis["profit_margin_pct"] is None:
        findings.append(
            {
                "id": "insight-non-positive-guard",
                "kind": "driver_insight",
                "severity": "warning",
                "title": "Non-Positive Sales or Undefined Margin Guard Active",
                "observation": (
                    f"Active filtered slice includes non-positive Sales/Quantity rows or non-positive total sales "
                    f"({_fmt_usd(total_sales)}, order-line profit {_fmt_usd(total_profit)}). Profit margin percentage "
                    "is intentionally guarded as N/A whenever Total Sales <= $0."
                ),
                "threshold_applied": "Triggered when contains_non_positive_rows is True or Total Sales <= $0.00",
                "limitation": "No synthetic imputation is applied to credit/return entries.",
                "metrics": {
                    "total_sales": total_sales,
                    "total_profit": total_profit,
                    "break_even_lines": int(kpis["break_even_lines"]),
                },
            }
        )

    return findings


def _build_anomaly_findings(detectors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build ObservationFinding items (kind='anomaly') summarizing NF-06 statistical detectors."""
    findings: list[dict[str, Any]] = []
    flagged_total = sum(int(d["flagged_count"]) for d in detectors)

    for d in detectors:
        if d["flagged_count"] > 0:
            top = d["examples"][0]
            ref_label = top.get("order_id") or top.get("period") or "N/A"
            findings.append(
                {
                    "id": f"anomaly-{d['detector_id']}",
                    "kind": "anomaly",
                    "severity": "warning" if d["flagged_rate_pct"] < 10.0 else "critical",
                    "title": f"{d['flagged_count']:,} Statistical Outlier(s) Flagged in {d['label']}",
                    "observation": (
                        f"Using {d['method'].replace('_', ' ')}, {d['flagged_count']:,} of {d['sample_count']:,} "
                        f"observations ({d['flagged_rate_pct']:.2f}%) fell outside statistical bounds. Most extreme "
                        f"observation: {ref_label} at {top['observed_value']}{d['unit']} ({top['direction']})."
                    ),
                    "threshold_applied": d["threshold_description"],
                    "limitation": "Read-only statistical flag; no transactions or aggregates were modified or excluded.",
                    "metrics": {
                        "detector_id": d["detector_id"],
                        "method": d["method"],
                        "sample_count": d["sample_count"],
                        "flagged_count": d["flagged_count"],
                        "flagged_rate_pct": d["flagged_rate_pct"],
                        "median": d["median"],
                        "mad": d["mad"],
                        "iqr": d["iqr"],
                    },
                }
            )

    if not findings:
        skipped = sum(1 for d in detectors if d["status"] == "insufficient_sample")
        findings.append(
            {
                "id": "anomaly-none-or-insufficient",
                "kind": "anomaly",
                "severity": "info",
                "title": (
                    "No Statistical Outliers Detected Above MAD / IQR Thresholds"
                    if skipped < len(detectors)
                    else "Insufficient Observations for Statistical Outlier Checks"
                ),
                "observation": (
                    f"Evaluated {len(detectors)} dimensions read-only ({flagged_total} flagged; "
                    f"{skipped} skipped due to sample size < {_MIN_ANOMALY_SAMPLE})."
                ),
                "threshold_applied": f"Modified Z-score |M_i| > {_MOD_Z_THRESHOLD} (MAD > 0) else IQR fence with n >= {_MIN_ANOMALY_SAMPLE}",
                "limitation": "Small filtered slices (< 12 lines or < 12 months) are skipped to prevent noisy false positives.",
                "metrics": {
                    "detectors_checked": len(detectors),
                    "detectors_skipped_small_n": skipped,
                    "flagged_total": flagged_total,
                },
            }
        )

    return findings


def compute_diagnostic_insights(
    df: pd.DataFrame,
    *,
    dataset_id: uuid.UUID,
    filters: FilterState,
) -> dict[str, Any]:
    """Run unified V2-A DiagnosticInsightEngine over pinned DataFrame under active FilterState."""
    filtered = apply_filters(df, filters)
    dash = compute_dashboard(
        df,
        dataset_id=dataset_id,
        filters=filters,
        trend_granularity="monthly",
    )

    row_count = int(dash["row_count"])
    if row_count == 0:
        return {
            "dataset_id": dataset_id,
            "filter_echo": dash["filter_echo"],
            "row_count": 0,
            "contains_non_positive_rows": False,
            "kpis": dash["kpis"],
            "summary_counts": {
                "total_findings": 0,
                "loss_diagnosis": 0,
                "driver_insight": 0,
                "anomaly": 0,
                "critical": 0,
                "warning": 0,
                "info": 0,
            },
            "findings": [],
            "anomaly_detectors": [],
            "disclaimers": DIAGNOSTIC_DISCLAIMERS,
        }

    # Vectorized 1D statistical series extraction (no DataFrame copy)
    sales_arr = filtered["Sales"].to_numpy(dtype=np.float64, copy=False)
    profit_arr = filtered["Profit"].to_numpy(dtype=np.float64, copy=False)
    disc_ratio_arr = filtered["Discount"].to_numpy(dtype=np.float64, copy=False)
    disc_pct_arr = disc_ratio_arr * 100.0
    lead_arr = filtered["shipping_lead_time_days"].to_numpy(dtype=np.float64, copy=False)

    pos_sales_mask = (sales_arr > 0.0) & np.isfinite(profit_arr) & np.isfinite(sales_arr)
    pos_sales_idx = np.flatnonzero(pos_sales_mask)
    line_margins_pct = (profit_arr[pos_sales_idx] / sales_arr[pos_sales_idx]) * 100.0

    finite_disc_idx = np.flatnonzero(np.isfinite(disc_pct_arr))
    finite_lead_idx = np.flatnonzero(np.isfinite(lead_arr))

    detectors = [
        _run_line_outlier_detector(
            filtered,
            detector_id="order_line_profit_margin_pct",
            label="Order-Line Profit Margin (%)",
            unit="%",
            vals=line_margins_pct,
            pos_indices=pos_sales_idx,
        ),
        _run_line_outlier_detector(
            filtered,
            detector_id="order_line_discount_pct",
            label="Order-Line Discount (%)",
            unit="%",
            vals=disc_pct_arr[finite_disc_idx],
            pos_indices=finite_disc_idx,
        ),
        _run_line_outlier_detector(
            filtered,
            detector_id="shipping_lead_time_days",
            label="Shipping Lead Time (Days)",
            unit="d",
            vals=lead_arr[finite_lead_idx],
            pos_indices=finite_lead_idx,
        ),
        _run_monthly_series_detector(
            dash.get("trends", []),
            detector_id="monthly_sales",
            label="Monthly Sales Series ($)",
            field_key="sales",
        ),
        _run_monthly_series_detector(
            dash.get("trends", []),
            detector_id="monthly_profit",
            label="Monthly Order-Line Profit Series ($)",
            field_key="profit",
        ),
    ]

    findings = (
        _build_loss_diagnoses(
            dash,
            sales_arr=sales_arr,
            profit_arr=profit_arr,
            disc_ratio_arr=disc_ratio_arr,
        )
        + _build_business_insights(dash)
        + _build_anomaly_findings(detectors)
    )

    summary_counts = {
        "total_findings": len(findings),
        "loss_diagnosis": sum(1 for f in findings if f["kind"] == "loss_diagnosis"),
        "driver_insight": sum(1 for f in findings if f["kind"] == "driver_insight"),
        "anomaly": sum(1 for f in findings if f["kind"] == "anomaly"),
        "critical": sum(1 for f in findings if f["severity"] == "critical"),
        "warning": sum(1 for f in findings if f["severity"] == "warning"),
        "info": sum(1 for f in findings if f["severity"] == "info"),
    }

    return {
        "dataset_id": dataset_id,
        "filter_echo": dash["filter_echo"],
        "row_count": row_count,
        "contains_non_positive_rows": dash["contains_non_positive_rows"],
        "kpis": dash["kpis"],
        "summary_counts": summary_counts,
        "findings": findings,
        "anomaly_detectors": detectors,
        "disclaimers": DIAGNOSTIC_DISCLAIMERS,
    }
