"""Unified filtering, Section 11 KPI formulas, analytics breakdowns, and inspector (Phase 6)."""

import math
from typing import Any
import uuid

import numpy as np
import pandas as pd

from app.api.schemas.analytics import FilterState, InspectorRequest, MatrixRequest
from app.core.exceptions import ValidationAppError

DISCLAIMERS: dict[str, str] = {
    "profit_scope": (
        "All profit values reflect order-line profit from transaction records, "
        "not company-wide accounting Net P&L (excludes COGS breakdown, fixed OpEx, "
        "marketing, payroll, and taxes)."
    ),
    "discount_causality": (
        "Discount-tier comparisons show observed historical association only; "
        "correlation does not prove causation."
    ),
}

INSPECTOR_SORT_COLUMNS: dict[str, dict[str, str]] = {
    "loss_lines": {
        "order_date": "Order Date",
        "order_id": "Order ID",
        "product_id": "Product ID",
        "product_name": "Product Name",
        "category": "Category",
        "region": "Region",
        "state": "State",
        "sales": "Sales",
        "profit": "Profit",
        "discount": "Discount",
        "quantity": "Quantity",
    },
    "net_loss_orders": {
        "order_date": "order_date",
        "order_id": "order_id",
        "line_count": "line_count",
        "total_sales": "total_sales",
        "total_profit": "total_profit",
        "profit_margin_pct": "profit_margin_pct",
        "avg_discount_pct": "avg_discount_pct",
    },
    "product_groups": {
        "product_id": "product_id",
        "product_name": "product_name",
        "line_count": "line_count",
        "units_sold": "units_sold",
        "total_sales": "total_sales",
        "total_profit": "total_profit",
        "profit_margin_pct": "profit_margin_pct",
        "avg_discount_pct": "avg_discount_pct",
    },
}


def _safe_margin_pct(profit: float, sales: float) -> float | None:
    """Guard against zero/non-positive sales denominators (ERR-03)."""
    if sales <= 0.0 or not math.isfinite(sales) or not math.isfinite(profit):
        return None
    return round((profit / sales) * 100.0, 2)


def _safe_round(value: float, digits: int = 2) -> float:
    if not math.isfinite(value):
        return 0.0
    return round(float(value), digits)


def apply_filters(df: pd.DataFrame, filters: FilterState) -> pd.DataFrame:
    """Apply identical unified FilterState pipeline across dashboard, inspector, and exports."""
    if (
        filters.duplicate_mode == "include"
        and filters.date_from is None
        and filters.date_to is None
        and not filters.regions
        and not filters.states
        and not filters.categories
        and not filters.sub_categories
        and not filters.segments
        and not filters.ship_modes
        and filters.discount_min <= 0.0
        and filters.discount_max >= 1.0
        and filters.profit_sign == "all"
    ):
        return df

    mask = pd.Series(True, index=df.index)

    if filters.duplicate_mode == "exclude":
        mask = mask & (~df["is_exact_business_duplicate"])

    if filters.date_from is not None:
        mask = mask & (df["Order Date"] >= pd.Timestamp(filters.date_from))
    if filters.date_to is not None:
        mask = mask & (df["Order Date"] <= pd.Timestamp(filters.date_to))

    if filters.regions:
        mask = mask & df["Region"].isin(filters.regions)
    if filters.states:
        mask = mask & df["State"].isin(filters.states)
    if filters.categories:
        mask = mask & df["Category"].isin(filters.categories)
    if filters.sub_categories:
        mask = mask & df["Sub-Category"].isin(filters.sub_categories)
    if filters.segments:
        mask = mask & df["Segment"].isin(filters.segments)
    if filters.ship_modes:
        mask = mask & df["Ship Mode"].isin(filters.ship_modes)

    if filters.discount_min > 0.0:
        mask = mask & (df["Discount"] >= filters.discount_min)
    if filters.discount_max < 1.0:
        mask = mask & (df["Discount"] <= filters.discount_max)

    if filters.profit_sign == "profitable":
        mask = mask & (df["Profit"] > 0.0)
    elif filters.profit_sign == "break_even":
        mask = mask & (df["Profit"] == 0.0)
    elif filters.profit_sign == "loss_making":
        mask = mask & (df["Profit"] < 0.0)

    return df.loc[mask]


def compute_kpis(
    filtered: pd.DataFrame,
    *,
    sales_arr: np.ndarray | None = None,
    profit_arr: np.ndarray | None = None,
    disc_arr: np.ndarray | None = None,
    loss_arr: np.ndarray | None = None,
    order_codes: np.ndarray | None = None,
    unique_orders_count: int | None = None,
) -> dict[str, Any]:
    """Compute all Section 11 KPIs with explicit zero/non-positive denominator guards."""
    row_count = int(len(filtered))
    if row_count == 0:
        return {
            "total_sales": 0.0,
            "total_order_line_profit": 0.0,
            "profit_margin_pct": None,
            "total_loss_amount": 0.0,
            "unique_orders": 0,
            "units_sold": 0,
            "aov": None,
            "simple_mean_discount_pct": None,
            "break_even_lines": 0,
            "loss_making_lines": 0,
            "loss_making_line_rate_pct": None,
            "orders_with_any_loss_line": 0,
            "orders_with_any_loss_rate_pct": None,
            "net_loss_making_orders": 0,
            "net_loss_making_order_rate_pct": None,
        }

    s_vals = sales_arr if sales_arr is not None else filtered["Sales"].to_numpy(dtype=np.float64, copy=False)
    p_vals = profit_arr if profit_arr is not None else filtered["Profit"].to_numpy(dtype=np.float64, copy=False)
    d_vals = disc_arr if disc_arr is not None else filtered["Discount"].to_numpy(dtype=np.float64, copy=False)
    l_vals = loss_arr if loss_arr is not None else np.where(p_vals < 0.0, -p_vals, 0.0)

    raw_sales = float(s_vals.sum())
    raw_profit = float(p_vals.sum())
    loss_mask = p_vals < 0.0
    break_even_lines = int((p_vals == 0.0).sum())
    loss_making_lines = int(loss_mask.sum())
    total_loss_amount = _safe_round(float(l_vals.sum()))

    if order_codes is None or unique_orders_count is None:
        o_codes, o_uniques = pd.factorize(filtered["Order ID"], sort=False)
        unique_orders = int(len(o_uniques))
    else:
        o_codes = order_codes
        unique_orders = unique_orders_count

    units_sold = int(filtered["Quantity"].to_numpy(copy=False).sum())
    orders_with_any_loss = int(np.unique(o_codes[loss_mask]).size) if loss_making_lines > 0 else 0
    order_profit_sums = np.bincount(o_codes, weights=p_vals, minlength=unique_orders)
    net_loss_orders = int((order_profit_sums < 0.0).sum())

    return {
        "total_sales": _safe_round(raw_sales),
        "total_order_line_profit": _safe_round(raw_profit),
        "profit_margin_pct": _safe_margin_pct(raw_profit, raw_sales),
        "total_loss_amount": total_loss_amount,
        "unique_orders": unique_orders,
        "units_sold": units_sold,
        "aov": _safe_round(raw_sales / unique_orders) if unique_orders > 0 else None,
        "simple_mean_discount_pct": _safe_round(float(d_vals.mean()) * 100.0),
        "break_even_lines": break_even_lines,
        "loss_making_lines": loss_making_lines,
        "loss_making_line_rate_pct": _safe_round((loss_making_lines / row_count) * 100.0),
        "orders_with_any_loss_line": orders_with_any_loss,
        "orders_with_any_loss_rate_pct": (
            _safe_round((orders_with_any_loss / unique_orders) * 100.0)
            if unique_orders > 0
            else None
        ),
        "net_loss_making_orders": net_loss_orders,
        "net_loss_making_order_rate_pct": (
            _safe_round((net_loss_orders / unique_orders) * 100.0)
            if unique_orders > 0
            else None
        ),
    }


def _build_dimension_breakdown(
    filtered: pd.DataFrame,
    *,
    group_cols: list[str],
    output_keys: dict[str, str],
    loss_amt_series: pd.Series | None = None,
    sales_arr: np.ndarray | None = None,
    profit_arr: np.ndarray | None = None,
    disc_arr: np.ndarray | None = None,
    loss_arr: np.ndarray | None = None,
    include_unique_orders: bool = False,
    include_lead_time: bool = False,
) -> list[dict[str, Any]]:
    if filtered.empty:
        return []

    s_vals = sales_arr if sales_arr is not None else filtered["Sales"].to_numpy(dtype=np.float64, copy=False)
    p_vals = profit_arr if profit_arr is not None else filtered["Profit"].to_numpy(dtype=np.float64, copy=False)
    d_vals = disc_arr if disc_arr is not None else filtered["Discount"].to_numpy(dtype=np.float64, copy=False)
    l_vals = loss_arr if loss_arr is not None else np.where(p_vals < 0.0, -p_vals, 0.0)

    # Vectorized C bincount fast-path for 1 or 2 categorical dimensions
    if len(group_cols) == 1 and isinstance(filtered[group_cols[0]].dtype, pd.CategoricalDtype):
        col = group_cols[0]
        codes = filtered[col].cat.codes.to_numpy(copy=False)
        cats = filtered[col].cat.categories
        n_cats = len(cats)
        if n_cats > 0 and (codes >= 0).all():
            line_counts = np.bincount(codes, minlength=n_cats)
            sales_sums = np.bincount(codes, weights=s_vals, minlength=n_cats)
            profit_sums = np.bincount(codes, weights=p_vals, minlength=n_cats)
            loss_sums = np.bincount(codes, weights=l_vals, minlength=n_cats)
            disc_sums = np.bincount(codes, weights=d_vals, minlength=n_cats)

            unique_map: dict[Any, int] | None = None
            if include_unique_orders:
                unique_map = (
                    filtered.groupby(col, observed=True, sort=False)["Order ID"]
                    .nunique()
                    .to_dict()
                )

            lead_sums = lead_cnts = None
            if include_lead_time:
                lead_arr = filtered["shipping_lead_time_days"].to_numpy(dtype=np.float64, copy=False)
                lead_mask = np.isfinite(lead_arr)
                lead_sums = np.bincount(codes[lead_mask], weights=lead_arr[lead_mask], minlength=n_cats)
                lead_cnts = np.bincount(codes[lead_mask], minlength=n_cats)

            out_key = output_keys[col]
            items: list[dict[str, Any]] = []
            for idx in np.flatnonzero(line_counts > 0):
                cnt = int(line_counts[idx])
                raw_sales = float(sales_sums[idx])
                raw_profit = float(profit_sums[idx])
                cat_val = cats[int(idx)]
                item: dict[str, Any] = {
                    out_key: str(cat_val),
                    "sales": _safe_round(raw_sales),
                    "profit": _safe_round(raw_profit),
                    "profit_margin_pct": _safe_margin_pct(raw_profit, raw_sales),
                    "loss_amount": _safe_round(float(loss_sums[idx])),
                    "avg_discount_pct": _safe_round((float(disc_sums[idx]) / cnt) * 100.0),
                    "line_count": cnt,
                }
                if include_unique_orders and unique_map is not None:
                    item["unique_orders"] = int(unique_map.get(cat_val, 0))
                if include_lead_time and lead_sums is not None and lead_cnts is not None:
                    l_cnt = int(lead_cnts[idx])
                    item["avg_lead_time_days"] = (
                        _safe_round(float(lead_sums[idx]) / l_cnt) if l_cnt > 0 else None
                    )
                items.append(item)
            items.sort(key=lambda r: (-r["profit"], -r["sales"]))
            return items

    if (
        len(group_cols) == 2
        and not include_unique_orders
        and not include_lead_time
        and isinstance(filtered[group_cols[0]].dtype, pd.CategoricalDtype)
        and isinstance(filtered[group_cols[1]].dtype, pd.CategoricalDtype)
    ):
        col0, col1 = group_cols
        cats0 = filtered[col0].cat.categories
        cats1 = filtered[col1].cat.categories
        n0, n1 = len(cats0), len(cats1)
        if n0 > 0 and n1 > 0 and (n0 * n1) <= 50_000:
            c0 = filtered[col0].cat.codes.to_numpy(copy=False)
            c1 = filtered[col1].cat.codes.to_numpy(copy=False)
            if (c0 >= 0).all() and (c1 >= 0).all():
                combo = c0.astype(np.int64) * n1 + c1.astype(np.int64)
                n_combo = n0 * n1
                line_counts = np.bincount(combo, minlength=n_combo)
                sales_sums = np.bincount(combo, weights=s_vals, minlength=n_combo)
                profit_sums = np.bincount(combo, weights=p_vals, minlength=n_combo)
                loss_sums = np.bincount(combo, weights=l_vals, minlength=n_combo)
                disc_sums = np.bincount(combo, weights=d_vals, minlength=n_combo)
                k0, k1 = output_keys[col0], output_keys[col1]
                items = []
                for idx in np.flatnonzero(line_counts > 0):
                    cnt = int(line_counts[idx])
                    raw_sales = float(sales_sums[idx])
                    raw_profit = float(profit_sums[idx])
                    i0, i1 = divmod(int(idx), n1)
                    items.append(
                        {
                            k0: str(cats0[i0]),
                            k1: str(cats1[i1]),
                            "sales": _safe_round(raw_sales),
                            "profit": _safe_round(raw_profit),
                            "profit_margin_pct": _safe_margin_pct(raw_profit, raw_sales),
                            "loss_amount": _safe_round(float(loss_sums[idx])),
                            "avg_discount_pct": _safe_round((float(disc_sums[idx]) / cnt) * 100.0),
                            "line_count": cnt,
                        }
                    )
                items.sort(key=lambda r: (-r["profit"], -r["sales"]))
                return items

    cols_needed = list(dict.fromkeys([*group_cols, "Sales", "Profit", "Discount"]))
    if include_unique_orders and "Order ID" not in cols_needed:
        cols_needed.append("Order ID")
    if include_lead_time and "shipping_lead_time_days" not in cols_needed:
        cols_needed.append("shipping_lead_time_days")

    data_cols = {col: filtered[col] for col in cols_needed}
    data_cols["_loss_amt"] = (
        loss_amt_series
        if loss_amt_series is not None
        else pd.Series(
            np.where(filtered["Profit"] < 0.0, -filtered["Profit"], 0.0),
            index=filtered.index,
        )
    )
    work = pd.DataFrame(data_cols, copy=False)
    grouped = work.groupby(group_cols, observed=True, sort=False)

    agg_spec: dict[str, tuple[str, str]] = {
        "sales": ("Sales", "sum"),
        "profit": ("Profit", "sum"),
        "loss_amount": ("_loss_amt", "sum"),
        "avg_discount": ("Discount", "mean"),
        "line_count": ("Profit", "size"),
    }
    if include_unique_orders:
        agg_spec["unique_orders"] = ("Order ID", "nunique")
    if include_lead_time:
        agg_spec["avg_lead_time_days"] = ("shipping_lead_time_days", "mean")

    agg_df = grouped.agg(**agg_spec).reset_index()
    agg_df = agg_df.sort_values(by=["profit", "sales"], ascending=[False, False])

    items: list[dict[str, Any]] = []
    for row_dict in agg_df.to_dict(orient="records"):
        raw_sales = float(row_dict["sales"])
        raw_profit = float(row_dict["profit"])
        item: dict[str, Any] = {
            output_keys[col]: str(row_dict[col]) for col in group_cols
        }
        item.update(
            {
                "sales": _safe_round(raw_sales),
                "profit": _safe_round(raw_profit),
                "profit_margin_pct": _safe_margin_pct(raw_profit, raw_sales),
                "loss_amount": _safe_round(float(row_dict["loss_amount"])),
                "avg_discount_pct": _safe_round(float(row_dict["avg_discount"]) * 100.0),
                "line_count": int(row_dict["line_count"]),
            }
        )
        if include_unique_orders:
            item["unique_orders"] = int(row_dict["unique_orders"])
        if include_lead_time:
            lead = row_dict["avg_lead_time_days"]
            item["avg_lead_time_days"] = (
                _safe_round(float(lead)) if pd.notna(lead) and math.isfinite(float(lead)) else None
            )
        items.append(item)
    return items


def _build_trends(
    filtered: pd.DataFrame,
    *,
    granularity: str,
    sales_arr: np.ndarray | None = None,
    profit_arr: np.ndarray | None = None,
    order_codes: np.ndarray | None = None,
) -> list[dict[str, Any]]:
    if filtered.empty:
        return []

    s_vals = sales_arr if sales_arr is not None else filtered["Sales"].to_numpy(dtype=np.float64, copy=False)
    p_vals = profit_arr if profit_arr is not None else filtered["Profit"].to_numpy(dtype=np.float64, copy=False)
    o_codes = order_codes if order_codes is not None else pd.factorize(filtered["Order ID"], sort=False)[0]

    order_dt = filtered["Order Date"].dt
    if granularity == "monthly":
        keys = (
            order_dt.year.to_numpy(dtype=np.int32, copy=False) * 100
            + order_dt.month.to_numpy(dtype=np.int32, copy=False)
        )
    else:
        keys = order_dt.year.to_numpy(dtype=np.int32, copy=False)

    p_codes, p_uniques = pd.factorize(keys, sort=True)
    n_p = len(p_uniques)
    line_counts = np.bincount(p_codes, minlength=n_p)
    sales_sums = np.bincount(p_codes, weights=s_vals, minlength=n_p)
    profit_sums = np.bincount(p_codes, weights=p_vals, minlength=n_p)

    pair_keys = (p_codes.astype(np.int64) << 32) | o_codes.astype(np.int64)
    uniq_pairs = np.unique(pair_keys)
    order_counts = np.bincount(uniq_pairs >> 32, minlength=n_p)

    items: list[dict[str, Any]] = []
    for idx, key_val in enumerate(p_uniques):
        kv = int(key_val)
        period_str = (
            f"{kv // 100:04d}-{kv % 100:02d}"
            if granularity == "monthly"
            else f"{kv:04d}"
        )
        raw_sales = float(sales_sums[idx])
        raw_profit = float(profit_sums[idx])
        items.append(
            {
                "period": period_str,
                "sales": _safe_round(raw_sales),
                "profit": _safe_round(raw_profit),
                "profit_margin_pct": _safe_margin_pct(raw_profit, raw_sales),
                "orders": int(order_counts[idx]),
                "line_count": int(line_counts[idx]),
            }
        )
    return items


def _build_discount_tiers(
    filtered: pd.DataFrame,
    *,
    sales_arr: np.ndarray | None = None,
    profit_arr: np.ndarray | None = None,
    disc_arr: np.ndarray | None = None,
) -> list[dict[str, Any]]:
    if filtered.empty:
        return []

    s_vals = sales_arr if sales_arr is not None else filtered["Sales"].to_numpy(dtype=np.float64, copy=False)
    p_vals = profit_arr if profit_arr is not None else filtered["Profit"].to_numpy(dtype=np.float64, copy=False)
    d_vals = disc_arr if disc_arr is not None else filtered["Discount"].to_numpy(dtype=np.float64, copy=False)

    rounded_disc = np.round(d_vals, 4)
    d_codes, d_uniques = pd.factorize(rounded_disc, sort=True)
    distinct_count = len(d_uniques)
    is_loss = (p_vals < 0.0).astype(np.float64)

    if distinct_count <= 25:
        line_counts = np.bincount(d_codes, minlength=distinct_count)
        sales_sums = np.bincount(d_codes, weights=s_vals, minlength=distinct_count)
        profit_sums = np.bincount(d_codes, weights=p_vals, minlength=distinct_count)
        loss_sums = np.bincount(d_codes, weights=is_loss, minlength=distinct_count)

        items: list[dict[str, Any]] = []
        for idx, raw_d in enumerate(d_uniques):
            d_val = float(raw_d)
            pct = d_val * 100.0
            label = f"{int(round(pct))}%" if abs(pct - round(pct)) < 1e-6 else f"{pct:.2f}%"
            line_cnt = int(line_counts[idx])
            loss_cnt = int(loss_sums[idx])
            raw_sales = float(sales_sums[idx])
            raw_profit = float(profit_sums[idx])
            items.append(
                {
                    "tier_label": label,
                    "discount_min": d_val,
                    "discount_max": d_val,
                    "sales": _safe_round(raw_sales),
                    "profit": _safe_round(raw_profit),
                    "profit_margin_pct": _safe_margin_pct(raw_profit, raw_sales),
                    "loss_line_count": loss_cnt,
                    "line_count": line_cnt,
                    "loss_line_rate_pct": (
                        _safe_round((loss_cnt / line_cnt) * 100.0) if line_cnt > 0 else None
                    ),
                }
            )
        return items

    # Decile fallback for continuous custom discount distributions (>25 discrete rates)
    buckets = [
        ("0%", 0.0, 0.0),
        (">0-10%", 0.000001, 0.10),
        (">10-20%", 0.100001, 0.20),
        (">20-30%", 0.200001, 0.30),
        (">30-40%", 0.300001, 0.40),
        (">40-50%", 0.400001, 0.50),
        (">50-60%", 0.500001, 0.60),
        (">60-70%", 0.600001, 0.70),
        (">70-80%", 0.700001, 0.80),
        (">80-100%", 0.800001, 1.00),
    ]
    items = []
    for label, d_min, d_max in buckets:
        sub = filtered.loc[(filtered["Discount"] >= d_min) & (filtered["Discount"] <= d_max)]
        if sub.empty:
            continue
        raw_sales = float(sub["Sales"].sum())
        raw_profit = float(sub["Profit"].sum())
        line_cnt = int(len(sub))
        loss_cnt = int((sub["Profit"] < 0.0).sum())
        items.append(
            {
                "tier_label": label,
                "discount_min": 0.0 if label == "0%" else round(d_min, 2),
                "discount_max": d_max,
                "sales": _safe_round(raw_sales),
                "profit": _safe_round(raw_profit),
                "profit_margin_pct": _safe_margin_pct(raw_profit, raw_sales),
                "loss_line_count": loss_cnt,
                "line_count": line_cnt,
                "loss_line_rate_pct": _safe_round((loss_cnt / line_cnt) * 100.0),
            }
        )
    return items


def _build_product_groups_df(
    filtered: pd.DataFrame,
    *,
    sales_arr: np.ndarray | None = None,
    profit_arr: np.ndarray | None = None,
    disc_arr: np.ndarray | None = None,
) -> pd.DataFrame:
    """Group strictly by composite (Product ID, Product Name) per DC-06."""
    if filtered.empty:
        return pd.DataFrame()

    pids = filtered["Product ID"].to_numpy()
    pnames = filtered["Product Name"].to_numpy()
    pair_index = pd.MultiIndex.from_arrays([pids, pnames])
    codes, uniques = pd.factorize(pair_index, sort=False)
    n_grp = len(uniques)
    _, first_idx = np.unique(codes, return_index=True)

    s_vals = sales_arr if sales_arr is not None else filtered["Sales"].to_numpy(dtype=np.float64, copy=False)
    p_vals = profit_arr if profit_arr is not None else filtered["Profit"].to_numpy(dtype=np.float64, copy=False)
    d_vals = disc_arr if disc_arr is not None else filtered["Discount"].to_numpy(dtype=np.float64, copy=False)
    q_vals = filtered["Quantity"].to_numpy(dtype=np.float64, copy=False)
    loss_vals = (p_vals < 0.0).astype(np.float64)
    pid_col_vals = filtered["has_product_id_collision"].to_numpy(dtype=np.float64, copy=False)
    pname_col_vals = filtered["has_product_name_collision"].to_numpy(dtype=np.float64, copy=False)

    line_counts = np.bincount(codes, minlength=n_grp)
    units_sold = np.bincount(codes, weights=q_vals, minlength=n_grp).astype(np.int64)
    total_sales = np.bincount(codes, weights=s_vals, minlength=n_grp)
    total_profit = np.bincount(codes, weights=p_vals, minlength=n_grp)
    disc_sums = np.bincount(codes, weights=d_vals, minlength=n_grp)
    loss_counts = np.bincount(codes, weights=loss_vals, minlength=n_grp).astype(np.int64)
    has_id_col = np.bincount(codes, weights=pid_col_vals, minlength=n_grp) > 0
    has_name_col = np.bincount(codes, weights=pname_col_vals, minlength=n_grp) > 0

    cat_vals = filtered["Category"].to_numpy()[first_idx]
    subcat_vals = filtered["Sub-Category"].to_numpy()[first_idx]
    prod_ids = [pair[0] for pair in uniques]
    prod_names = [pair[1] for pair in uniques]
    avg_disc = np.divide(disc_sums, line_counts, out=np.zeros(n_grp), where=line_counts > 0)

    grouped = pd.DataFrame(
        {
            "product_id": prod_ids,
            "product_name": prod_names,
            "category": cat_vals,
            "sub_category": subcat_vals,
            "has_id_collision": has_id_col,
            "has_name_collision": has_name_col,
            "line_count": line_counts,
            "units_sold": units_sold,
            "total_sales": total_sales,
            "total_profit": total_profit,
            "avg_discount": avg_disc,
            "loss_line_count": loss_counts,
        }
    )
    grouped["avg_discount_pct"] = (grouped["avg_discount"] * 100.0).round(2)
    grouped["profit_margin_pct"] = np.where(
        grouped["total_sales"] > 0.0,
        (grouped["total_profit"] / grouped["total_sales"]) * 100.0,
        np.nan,
    )
    return grouped


def compute_dashboard(
    df: pd.DataFrame,
    *,
    dataset_id: uuid.UUID,
    filters: FilterState,
    trend_granularity: str = "monthly",
) -> dict[str, Any]:
    """Build synchronized atomic dashboard analytics snapshot from active FilterState."""
    filtered = apply_filters(df, filters)
    row_count = int(len(filtered))
    contains_non_positive = (
        bool(filtered["is_non_positive_sale_or_qty"].any()) if row_count > 0 else False
    )

    if row_count > 0:
        sales_arr = filtered["Sales"].to_numpy(dtype=np.float64, copy=False)
        profit_arr = filtered["Profit"].to_numpy(dtype=np.float64, copy=False)
        disc_arr = filtered["Discount"].to_numpy(dtype=np.float64, copy=False)
        loss_arr = np.where(profit_arr < 0.0, -profit_arr, 0.0)
        order_codes, o_uniques = pd.factorize(filtered["Order ID"], sort=False)
        unique_orders_count = int(len(o_uniques))
        loss_amt_series = pd.Series(loss_arr, index=filtered.index)
    else:
        sales_arr = profit_arr = disc_arr = loss_arr = order_codes = None
        unique_orders_count = 0
        loss_amt_series = None

    kpis = compute_kpis(
        filtered,
        sales_arr=sales_arr,
        profit_arr=profit_arr,
        disc_arr=disc_arr,
        loss_arr=loss_arr,
        order_codes=order_codes,
        unique_orders_count=unique_orders_count,
    )

    prod_df = _build_product_groups_df(
        filtered,
        sales_arr=sales_arr,
        profit_arr=profit_arr,
        disc_arr=disc_arr,
    )
    by_product: list[dict[str, Any]] = []
    if not prod_df.empty:
        # Surface worst loss-making and top products cleanly; full table lives in /inspector
        ranked_prod = prod_df.sort_values(by=["total_profit", "total_sales"], ascending=[True, False]).head(20)
        for row in ranked_prod.itertuples(index=False):
            by_product.append(
                {
                    "product_id": str(row.product_id),
                    "product_name": str(row.product_name),
                    "category": str(row.category),
                    "sub_category": str(row.sub_category),
                    "has_id_collision": bool(row.has_id_collision),
                    "has_name_collision": bool(row.has_name_collision),
                    "line_count": int(row.line_count),
                    "units_sold": int(row.units_sold),
                    "total_sales": _safe_round(float(row.total_sales)),
                    "total_profit": _safe_round(float(row.total_profit)),
                    "profit_margin_pct": _safe_margin_pct(float(row.total_profit), float(row.total_sales)),
                    "avg_discount_pct": _safe_round(float(row.avg_discount_pct)),
                    "loss_line_count": int(row.loss_line_count),
                }
            )

    return {
        "dataset_id": dataset_id,
        "filter_echo": filters.model_dump(mode="json"),
        "row_count": row_count,
        "contains_non_positive_rows": contains_non_positive,
        "kpis": kpis,
        "trends": _build_trends(
            filtered,
            granularity=trend_granularity,
            sales_arr=sales_arr,
            profit_arr=profit_arr,
            order_codes=order_codes,
        ),
        "by_category": _build_dimension_breakdown(
            filtered,
            group_cols=["Category"],
            output_keys={"Category": "category"},
            loss_amt_series=loss_amt_series,
            sales_arr=sales_arr,
            profit_arr=profit_arr,
            disc_arr=disc_arr,
            loss_arr=loss_arr,
        ),
        "by_sub_category": _build_dimension_breakdown(
            filtered,
            group_cols=["Category", "Sub-Category"],
            output_keys={"Category": "category", "Sub-Category": "sub_category"},
            loss_amt_series=loss_amt_series,
            sales_arr=sales_arr,
            profit_arr=profit_arr,
            disc_arr=disc_arr,
            loss_arr=loss_arr,
        ),
        "by_region": _build_dimension_breakdown(
            filtered,
            group_cols=["Region"],
            output_keys={"Region": "region"},
            loss_amt_series=loss_amt_series,
            sales_arr=sales_arr,
            profit_arr=profit_arr,
            disc_arr=disc_arr,
            loss_arr=loss_arr,
        ),
        "by_state": _build_dimension_breakdown(
            filtered,
            group_cols=["State"],
            output_keys={"State": "state"},
            loss_amt_series=loss_amt_series,
            sales_arr=sales_arr,
            profit_arr=profit_arr,
            disc_arr=disc_arr,
            loss_arr=loss_arr,
        ),
        "by_segment": _build_dimension_breakdown(
            filtered,
            group_cols=["Segment"],
            output_keys={"Segment": "segment"},
            loss_amt_series=loss_amt_series,
            sales_arr=sales_arr,
            profit_arr=profit_arr,
            disc_arr=disc_arr,
            loss_arr=loss_arr,
            include_unique_orders=True,
        ),
        "by_ship_mode": _build_dimension_breakdown(
            filtered,
            group_cols=["Ship Mode"],
            output_keys={"Ship Mode": "ship_mode"},
            loss_amt_series=loss_amt_series,
            sales_arr=sales_arr,
            profit_arr=profit_arr,
            disc_arr=disc_arr,
            loss_arr=loss_arr,
            include_lead_time=True,
        ),
        "by_discount_tier": _build_discount_tiers(
            filtered,
            sales_arr=sales_arr,
            profit_arr=profit_arr,
            disc_arr=disc_arr,
        ),
        "by_product": by_product,
        "disclaimers": DISCLAIMERS,
    }


def compute_inspector(df: pd.DataFrame, *, req: InspectorRequest) -> dict[str, Any]:
    """Compute server-paginated, allowlisted-sorted inspector table matching FilterState."""
    allowed_sorts = INSPECTOR_SORT_COLUMNS[req.view]
    default_sort_map = {
        "loss_lines": "profit",
        "net_loss_orders": "total_profit",
        "product_groups": "total_profit",
    }
    sort_key = req.sort_by or default_sort_map[req.view]
    if sort_key not in allowed_sorts:
        raise ValidationAppError(
            code="VALIDATION_FAILED",
            message=f"Unsupported sort_by '{sort_key}' for view '{req.view}'.",
        )
    ascending = req.sort_dir == "asc"

    filtered = apply_filters(df, req.filters)
    search_q = req.search.strip().lower()

    if req.view == "loss_lines":
        view_df = filtered.loc[filtered["Profit"] < 0.0]
        if search_q:
            text_mask = (
                view_df["Order ID"].astype(str).str.lower().str.contains(search_q, regex=False)
                | view_df["Product ID"].astype(str).str.lower().str.contains(search_q, regex=False)
                | view_df["Product Name"].astype(str).str.lower().str.contains(search_q, regex=False)
                | view_df["Category"].astype(str).str.lower().str.contains(search_q, regex=False)
                | view_df["Sub-Category"].astype(str).str.lower().str.contains(search_q, regex=False)
                | view_df["State"].astype(str).str.lower().str.contains(search_q, regex=False)
                | view_df["City"].astype(str).str.lower().str.contains(search_q, regex=False)
            )
            view_df = view_df.loc[text_mask]

        sort_col = allowed_sorts[sort_key]
        view_df = view_df.sort_values(
            by=[sort_col, "_row_seq"], ascending=[ascending, True]
        )
        total_items = int(len(view_df))
        total_pages = math.ceil(total_items / req.page_size) if total_items > 0 else 0
        offset = (req.page - 1) * req.page_size
        page_df = view_df.iloc[offset : offset + req.page_size]

        items = []
        for idx in range(len(page_df)):
            r = page_df.iloc[idx]
            lead = r["shipping_lead_time_days"]
            items.append(
                {
                    "row_seq": int(r["_row_seq"]),
                    "row_id": str(r["Row ID"]),
                    "order_id": str(r["Order ID"]),
                    "order_date": r["Order Date"].strftime("%Y-%m-%d"),
                    "ship_date": (
                        r["Ship Date"].strftime("%Y-%m-%d")
                        if pd.notna(r["Ship Date"])
                        else None
                    ),
                    "shipping_lead_time_days": (
                        int(round(float(lead))) if pd.notna(lead) else None
                    ),
                    "region": str(r["Region"]),
                    "state": str(r["State"]),
                    "segment": str(r["Segment"]),
                    "product_id": str(r["Product ID"]),
                    "product_name": str(r["Product Name"]),
                    "category": str(r["Category"]),
                    "sub_category": str(r["Sub-Category"]),
                    "sales": _safe_round(float(r["Sales"])),
                    "quantity": int(r["Quantity"]),
                    "discount_pct": _safe_round(float(r["Discount"]) * 100.0),
                    "profit": _safe_round(float(r["Profit"])),
                    "is_exact_business_duplicate": bool(r["is_exact_business_duplicate"]),
                    "is_split_order_line": bool(r["is_split_order_line"]),
                }
            )
        return {
            "view": req.view,
            "page": req.page,
            "page_size": req.page_size,
            "total_items": total_items,
            "total_pages": total_pages,
            "items": items,
        }

    if req.view == "net_loss_orders":
        if filtered.empty:
            return {
                "view": req.view,
                "page": req.page,
                "page_size": req.page_size,
                "total_items": 0,
                "total_pages": 0,
                "items": [],
            }
        work = filtered.assign(_is_loss=(filtered["Profit"] < 0.0).astype("int64"))
        grouped = (
            work.groupby("Order ID", observed=True, sort=False)
            .agg(
                order_date=("Order Date", "min"),
                region=("Region", "first"),
                state=("State", "first"),
                segment=("Segment", "first"),
                line_count=("Profit", "size"),
                loss_line_count=("_is_loss", "sum"),
                units_sold=("Quantity", "sum"),
                total_sales=("Sales", "sum"),
                total_profit=("Profit", "sum"),
                avg_discount=("Discount", "mean"),
            )
            .reset_index()
            .rename(columns={"Order ID": "order_id"})
        )
        grouped = grouped.loc[grouped["total_profit"] < 0.0].copy()
        if search_q and not grouped.empty:
            s_mask = (
                grouped["order_id"].astype(str).str.lower().str.contains(search_q, regex=False)
                | grouped["region"].astype(str).str.lower().str.contains(search_q, regex=False)
                | grouped["state"].astype(str).str.lower().str.contains(search_q, regex=False)
                | grouped["segment"].astype(str).str.lower().str.contains(search_q, regex=False)
            )
            grouped = grouped.loc[s_mask]

        grouped["avg_discount_pct"] = (grouped["avg_discount"] * 100.0).round(2)
        grouped["profit_margin_pct"] = np.where(
            grouped["total_sales"] > 0.0,
            (grouped["total_profit"] / grouped["total_sales"]) * 100.0,
            np.nan,
        )
        sort_col = allowed_sorts[sort_key]
        if not grouped.empty:
            grouped = grouped.sort_values(
                by=[sort_col, "order_id"],
                ascending=[ascending, True],
                na_position="last",
            )
        total_items = int(len(grouped))
        total_pages = math.ceil(total_items / req.page_size) if total_items > 0 else 0
        offset = (req.page - 1) * req.page_size
        page_df = grouped.iloc[offset : offset + req.page_size]

        items = [
            {
                "order_id": str(r.order_id),
                "order_date": r.order_date.strftime("%Y-%m-%d"),
                "region": str(r.region),
                "state": str(r.state),
                "segment": str(r.segment),
                "line_count": int(r.line_count),
                "loss_line_count": int(r.loss_line_count),
                "units_sold": int(r.units_sold),
                "total_sales": _safe_round(float(r.total_sales)),
                "total_profit": _safe_round(float(r.total_profit)),
                "profit_margin_pct": _safe_margin_pct(float(r.total_profit), float(r.total_sales)),
                "avg_discount_pct": _safe_round(float(r.avg_discount_pct)),
            }
            for r in page_df.itertuples(index=False)
        ]
        return {
            "view": req.view,
            "page": req.page,
            "page_size": req.page_size,
            "total_items": total_items,
            "total_pages": total_pages,
            "items": items,
        }

    # product_groups (grouped strictly by (Product ID, Product Name))
    prod_df = _build_product_groups_df(filtered)
    if search_q and not prod_df.empty:
        s_mask = (
            prod_df["product_id"].astype(str).str.lower().str.contains(search_q, regex=False)
            | prod_df["product_name"].astype(str).str.lower().str.contains(search_q, regex=False)
            | prod_df["category"].astype(str).str.lower().str.contains(search_q, regex=False)
            | prod_df["sub_category"].astype(str).str.lower().str.contains(search_q, regex=False)
        )
        prod_df = prod_df.loc[s_mask]

    if not prod_df.empty:
        sort_col = allowed_sorts[sort_key]
        prod_df = prod_df.sort_values(
            by=[sort_col, "product_id", "product_name"],
            ascending=[ascending, True, True],
            na_position="last",
        )
    total_items = int(len(prod_df))
    total_pages = math.ceil(total_items / req.page_size) if total_items > 0 else 0
    offset = (req.page - 1) * req.page_size
    page_df = prod_df.iloc[offset : offset + req.page_size]

    items = [
        {
            "product_id": str(r.product_id),
            "product_name": str(r.product_name),
            "category": str(r.category),
            "sub_category": str(r.sub_category),
            "has_id_collision": bool(r.has_id_collision),
            "has_name_collision": bool(r.has_name_collision),
            "line_count": int(r.line_count),
            "units_sold": int(r.units_sold),
            "total_sales": _safe_round(float(r.total_sales)),
            "total_profit": _safe_round(float(r.total_profit)),
            "profit_margin_pct": _safe_margin_pct(float(r.total_profit), float(r.total_sales)),
            "avg_discount_pct": _safe_round(float(r.avg_discount_pct)),
            "loss_line_count": int(r.loss_line_count),
        }
        for r in page_df.itertuples(index=False)
    ]
    return {
        "view": req.view,
        "page": req.page,
        "page_size": req.page_size,
        "total_items": total_items,
        "total_pages": total_pages,
        "items": items,
    }


def compute_profitability_matrix(
    df: pd.DataFrame,
    *,
    dataset_id: uuid.UUID,
    req: MatrixRequest,
) -> dict[str, Any]:
    """Compute Sales x Margin quadrant matrix and 2D Category x Region grid (NF-12)."""
    filtered = apply_filters(df, req.filters)
    margin_thresh = float(req.margin_threshold_pct)

    if filtered.empty:
        return {
            "dataset_id": dataset_id,
            "row_count": 0,
            "total_product_groups": 0,
            "returned_points": 0,
            "total_sales": 0.0,
            "total_profit": 0.0,
            "thresholds": {
                "sales": _safe_round(req.sales_threshold if req.sales_threshold is not None else 0.0),
                "margin_pct": _safe_round(margin_thresh),
                "sales_mode": "custom" if req.sales_threshold is not None else "median",
            },
            "quadrant_counts": {"stars": 0, "bleeders": 0, "niche": 0, "drag": 0},
            "quadrant_totals": {
                q: {"product_count": 0, "total_sales": 0.0, "total_profit": 0.0}
                for q in ("stars", "bleeders", "niche", "drag")
            },
            "points": [],
            "matrix_2d": [],
            "disclaimers": DISCLAIMERS,
        }

    sales_arr = filtered["Sales"].to_numpy(dtype=np.float64, copy=False)
    profit_arr = filtered["Profit"].to_numpy(dtype=np.float64, copy=False)
    disc_arr = filtered["Discount"].to_numpy(dtype=np.float64, copy=False)
    prod_df = _build_product_groups_df(
        filtered,
        sales_arr=sales_arr,
        profit_arr=profit_arr,
        disc_arr=disc_arr,
    )

    sales_thresh = (
        float(req.sales_threshold)
        if req.sales_threshold is not None
        else float(prod_df["total_sales"].median())
    )

    quadrant_counts = {"stars": 0, "bleeders": 0, "niche": 0, "drag": 0}
    raw_totals = {
        q: {"sales": 0.0, "profit": 0.0} for q in ("stars", "bleeders", "niche", "drag")
    }
    all_points: list[dict[str, Any]] = []

    for row in prod_df.itertuples(index=False):
        r_sales = float(row.total_sales)
        r_profit = float(row.total_profit)
        margin_val = _safe_margin_pct(r_profit, r_sales)
        high_sales = r_sales >= sales_thresh
        high_margin = margin_val is not None and margin_val >= margin_thresh
        if high_sales and high_margin:
            quad = "stars"
        elif high_sales and not high_margin:
            quad = "bleeders"
        elif not high_sales and high_margin:
            quad = "niche"
        else:
            quad = "drag"

        quadrant_counts[quad] += 1
        raw_totals[quad]["sales"] += r_sales
        raw_totals[quad]["profit"] += r_profit

        all_points.append(
            {
                "product_id": str(row.product_id),
                "product_name": str(row.product_name),
                "category": str(row.category),
                "sub_category": str(row.sub_category),
                "quadrant": quad,
                "has_id_collision": bool(row.has_id_collision),
                "has_name_collision": bool(row.has_name_collision),
                "line_count": int(row.line_count),
                "units_sold": int(row.units_sold),
                "total_sales": _safe_round(r_sales),
                "total_profit": _safe_round(r_profit),
                "profit_margin_pct": margin_val,
                "avg_discount_pct": _safe_round(float(row.avg_discount_pct)),
                "_rank_weight": abs(r_profit) + r_sales,
            }
        )

    all_points.sort(key=lambda item: (-item["_rank_weight"], item["product_id"]))
    bounded_points = all_points[: req.limit]
    for item in bounded_points:
        item.pop("_rank_weight", None)

    quadrant_totals = {
        q: {
            "product_count": quadrant_counts[q],
            "total_sales": _safe_round(raw_totals[q]["sales"]),
            "total_profit": _safe_round(raw_totals[q]["profit"]),
        }
        for q in ("stars", "bleeders", "niche", "drag")
    }

    matrix_2d = _build_dimension_breakdown(
        filtered,
        group_cols=["Category", "Region"],
        output_keys={"Category": "category", "Region": "region"},
        sales_arr=sales_arr,
        profit_arr=profit_arr,
        disc_arr=disc_arr,
    )

    return {
        "dataset_id": dataset_id,
        "row_count": int(len(filtered)),
        "total_product_groups": len(all_points),
        "returned_points": len(bounded_points),
        "total_sales": _safe_round(float(sales_arr.sum())),
        "total_profit": _safe_round(float(profit_arr.sum())),
        "thresholds": {
            "sales": _safe_round(sales_thresh),
            "margin_pct": _safe_round(margin_thresh),
            "sales_mode": "custom" if req.sales_threshold is not None else "median",
        },
        "quadrant_counts": quadrant_counts,
        "quadrant_totals": quadrant_totals,
        "points": bounded_points,
        "matrix_2d": matrix_2d,
        "disclaimers": DISCLAIMERS,
    }
