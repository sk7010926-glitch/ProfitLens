"""Unified filtering, Section 11 KPI formulas, analytics breakdowns, and inspector (Phase 6)."""

import math
from typing import Any
import uuid

import numpy as np
import pandas as pd

from app.api.schemas.analytics import FilterState, InspectorRequest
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


def compute_kpis(filtered: pd.DataFrame) -> dict[str, Any]:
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

    raw_sales = float(filtered["Sales"].sum())
    raw_profit = float(filtered["Profit"].sum())
    loss_mask = filtered["Profit"] < 0.0
    break_even_lines = int((filtered["Profit"] == 0.0).sum())
    loss_making_lines = int(loss_mask.sum())
    total_loss_amount = _safe_round(abs(float(filtered.loc[loss_mask, "Profit"].sum())))

    unique_orders = int(filtered["Order ID"].nunique())
    units_sold = int(filtered["Quantity"].sum())

    orders_with_any_loss = (
        int(filtered.loc[loss_mask, "Order ID"].nunique()) if loss_making_lines > 0 else 0
    )
    order_profit_sums = filtered.groupby("Order ID", observed=True, sort=False)["Profit"].sum()
    net_loss_orders = int((order_profit_sums < 0.0).sum())

    return {
        "total_sales": _safe_round(raw_sales),
        "total_order_line_profit": _safe_round(raw_profit),
        "profit_margin_pct": _safe_margin_pct(raw_profit, raw_sales),
        "total_loss_amount": total_loss_amount,
        "unique_orders": unique_orders,
        "units_sold": units_sold,
        "aov": _safe_round(raw_sales / unique_orders) if unique_orders > 0 else None,
        "simple_mean_discount_pct": _safe_round(float(filtered["Discount"].mean()) * 100.0),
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
    include_unique_orders: bool = False,
    include_lead_time: bool = False,
) -> list[dict[str, Any]]:
    if filtered.empty:
        return []

    cols_needed = list(dict.fromkeys([*group_cols, "Sales", "Profit", "Discount"]))
    if include_unique_orders and "Order ID" not in cols_needed:
        cols_needed.append("Order ID")
    if include_lead_time and "shipping_lead_time_days" not in cols_needed:
        cols_needed.append("shipping_lead_time_days")

    work = filtered[cols_needed].copy()
    work["_loss_amt"] = np.where(work["Profit"] < 0.0, -work["Profit"], 0.0)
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


def _build_trends(filtered: pd.DataFrame, *, granularity: str) -> list[dict[str, Any]]:
    if filtered.empty:
        return []

    fmt = "%Y-%m" if granularity == "monthly" else "%Y"
    periods = filtered["Order Date"].dt.strftime(fmt)
    work = pd.DataFrame(
        {
            "period": periods,
            "Sales": filtered["Sales"],
            "Profit": filtered["Profit"],
            "Order ID": filtered["Order ID"],
        }
    )
    grouped = (
        work.groupby("period", observed=True, sort=True)
        .agg(
            sales=("Sales", "sum"),
            profit=("Profit", "sum"),
            orders=("Order ID", "nunique"),
            line_count=("Profit", "size"),
        )
        .reset_index()
    )
    items: list[dict[str, Any]] = []
    for row in grouped.itertuples(index=False):
        raw_sales = float(row.sales)
        raw_profit = float(row.profit)
        items.append(
            {
                "period": str(row.period),
                "sales": _safe_round(raw_sales),
                "profit": _safe_round(raw_profit),
                "profit_margin_pct": _safe_margin_pct(raw_profit, raw_sales),
                "orders": int(row.orders),
                "line_count": int(row.line_count),
            }
        )
    return items


def _build_discount_tiers(filtered: pd.DataFrame) -> list[dict[str, Any]]:
    if filtered.empty:
        return []

    rounded_disc = filtered["Discount"].round(4)
    distinct_count = int(rounded_disc.nunique())
    is_loss = (filtered["Profit"] < 0.0).astype("int64")

    if distinct_count <= 25:
        work = pd.DataFrame(
            {
                "tier_val": rounded_disc,
                "Sales": filtered["Sales"],
                "Profit": filtered["Profit"],
                "is_loss_flag": is_loss,
            }
        )
        grouped = (
            work.groupby("tier_val", sort=True)
            .agg(
                sales=("Sales", "sum"),
                profit=("Profit", "sum"),
                loss_line_count=("is_loss_flag", "sum"),
                line_count=("Profit", "size"),
            )
            .reset_index()
        )
        items: list[dict[str, Any]] = []
        for row in grouped.itertuples(index=False):
            d_val = float(row.tier_val)
            pct = d_val * 100.0
            label = f"{int(round(pct))}%" if abs(pct - round(pct)) < 1e-6 else f"{pct:.2f}%"
            line_cnt = int(row.line_count)
            loss_cnt = int(row.loss_line_count)
            raw_sales = float(row.sales)
            raw_profit = float(row.profit)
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


def _build_product_groups_df(filtered: pd.DataFrame) -> pd.DataFrame:
    """Group strictly by composite (Product ID, Product Name) per DC-06."""
    if filtered.empty:
        return pd.DataFrame()

    work = pd.DataFrame(
        {
            "Product ID": filtered["Product ID"],
            "Product Name": filtered["Product Name"],
            "Category": filtered["Category"],
            "Sub-Category": filtered["Sub-Category"],
            "Sales": filtered["Sales"],
            "Quantity": filtered["Quantity"],
            "Discount": filtered["Discount"],
            "Profit": filtered["Profit"],
            "_is_loss": (filtered["Profit"] < 0.0).astype("int64"),
            "_pid_col": filtered["has_product_id_collision"].astype("bool"),
            "_pname_col": filtered["has_product_name_collision"].astype("bool"),
        }
    )
    grouped = (
        work.groupby(["Product ID", "Product Name"], observed=True, sort=False)
        .agg(
            category=("Category", "first"),
            sub_category=("Sub-Category", "first"),
            has_id_collision=("_pid_col", "any"),
            has_name_collision=("_pname_col", "any"),
            line_count=("Profit", "size"),
            units_sold=("Quantity", "sum"),
            total_sales=("Sales", "sum"),
            total_profit=("Profit", "sum"),
            avg_discount=("Discount", "mean"),
            loss_line_count=("_is_loss", "sum"),
        )
        .reset_index()
        .rename(columns={"Product ID": "product_id", "Product Name": "product_name"})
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
    kpis = compute_kpis(filtered)

    prod_df = _build_product_groups_df(filtered)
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
        "trends": _build_trends(filtered, granularity=trend_granularity),
        "by_category": _build_dimension_breakdown(
            filtered,
            group_cols=["Category"],
            output_keys={"Category": "category"},
        ),
        "by_sub_category": _build_dimension_breakdown(
            filtered,
            group_cols=["Category", "Sub-Category"],
            output_keys={"Category": "category", "Sub-Category": "sub_category"},
        ),
        "by_region": _build_dimension_breakdown(
            filtered,
            group_cols=["Region"],
            output_keys={"Region": "region"},
        ),
        "by_state": _build_dimension_breakdown(
            filtered,
            group_cols=["State"],
            output_keys={"State": "state"},
        ),
        "by_segment": _build_dimension_breakdown(
            filtered,
            group_cols=["Segment"],
            output_keys={"Segment": "segment"},
            include_unique_orders=True,
        ),
        "by_ship_mode": _build_dimension_breakdown(
            filtered,
            group_cols=["Ship Mode"],
            output_keys={"Ship Mode": "ship_mode"},
            include_lead_time=True,
        ),
        "by_discount_tier": _build_discount_tiers(filtered),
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
