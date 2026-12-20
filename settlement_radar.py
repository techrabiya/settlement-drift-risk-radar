from __future__ import annotations

import io
from collections import defaultdict
from datetime import date
from typing import Any

import pandas as pd
import streamlit as st

try:
    from settlement_risk_engine import audit_settlements
except ImportError:
    def _to_float(value: Any, default: float = 0.0) -> float:
        if value is None or isinstance(value, bool) or pd.isna(value):
            return default
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    def _parse_date_key(txn_date: Any) -> tuple[int, str]:
        if isinstance(txn_date, date):
            return (0, txn_date.isoformat())
        if isinstance(txn_date, str) and txn_date.strip():
            return (0, txn_date.strip())
        return (1, "")

    def _is_quarantined(rec: dict[str, Any]) -> bool:
        invoice_amt = _to_float(rec.get("invoice_amt"), default=-1.0)
        expected_days = _to_float(rec.get("expected_days"), default=-1.0)
        actual_days = _to_float(rec.get("actual_days"), default=-1.0)
        return invoice_amt <= 0 or expected_days <= 0 or actual_days < 0

    def _compute_drift_loss(rec: dict[str, Any]) -> float:
        status = str(rec.get("status") or "").strip().upper()
        invoice_amt = _to_float(rec.get("invoice_amt"))
        expected_days = _to_float(rec.get("expected_days"))
        actual_days = _to_float(rec.get("actual_days"))
        raw_cb = rec.get("chargeback_amt")

        if status in {"CHARGEBACK", "REVERSED"}:
            if raw_cb is None or (isinstance(raw_cb, float) and pd.isna(raw_cb)):
                return round(invoice_amt, 2)
            cb_amt = _to_float(raw_cb)
            return round(invoice_amt if cb_amt == 0.0 else cb_amt, 2)

        if status == "HELD":
            return round(invoice_amt * 0.15, 2)

        if status == "SETTLED" and actual_days > expected_days:
            return round(invoice_amt * 0.04 * (actual_days - expected_days), 2)

        return 0.0

    def audit_settlements(records: list[dict[str, Any]] | None) -> dict[str, Any]:
        if not records:
            return {
                "valid_count": 0,
                "quarantined_count": 0,
                "quarantined": [],
                "total_drift_loss": 0.0,
                "merchant_streaks": {},
                "escalations": [],
            }

        quarantined: list[dict[str, Any]] = []
        valid_records: list[dict[str, Any]] = []
        total_drift_loss = 0.0

        for idx, rec in enumerate(records):
            if not isinstance(rec, dict) or _is_quarantined(rec):
                quarantined.append({"index": idx, "reason": "invalid_values", "record": rec})
                continue

            loss = _compute_drift_loss(rec)
            total_drift_loss = round(total_drift_loss + loss, 2)

            enriched = dict(rec)
            enriched["_orig_index"] = idx
            enriched["drift_loss"] = loss
            enriched["is_breach"] = _to_float(rec.get("actual_days")) > _to_float(rec.get("expected_days"))
            enriched["is_dispute"] = str(rec.get("dispute") or "").strip().upper() == "YES"
            valid_records.append(enriched)

        by_merchant: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for rec in valid_records:
            merchant_id = str(rec.get("merchant_id") or "UNKNOWN")
            by_merchant[merchant_id].append(rec)

        merchant_streaks: dict[str, list[dict[str, Any]]] = {}
        escalations: list[dict[str, Any]] = []

        for merchant_id, m_records in by_merchant.items():
            ordered = sorted(
                m_records,
                key=lambda r: (_parse_date_key(r.get("txn_date")), r["_orig_index"]),
            )

            streaks: list[list[dict[str, Any]]] = []
            current_island: list[dict[str, Any]] = []
            for rec in ordered:
                if rec["is_breach"]:
                    current_island.append(rec)
                else:
                    if current_island:
                        streaks.append(current_island)
                        current_island = []
            if current_island:
                streaks.append(current_island)

            qualifying_streaks = [s for s in streaks if len(s) >= 2]
            streak_summaries: list[dict[str, Any]] = []
            prev_loss: float | None = None

            for s_idx, island in enumerate(qualifying_streaks, start=1):
                streak_loss = round(sum(item["drift_loss"] for item in island), 2)
                dispute_count = sum(1 for item in island if item["is_dispute"])
                hub_cities = sorted(
                    {str(item.get("hub_city") or "UNKNOWN") for item in island if item.get("hub_city")}
                )
                primary_hub = hub_cities[0] if hub_cities else "UNKNOWN"

                jump_ratio = (
                    round(streak_loss / prev_loss, 2)
                    if (prev_loss is not None and prev_loss > 0)
                    else None
                )

                if prev_loss is not None and streak_loss > prev_loss:
                    verdict = "CRITICAL_ACCEL" if dispute_count >= 2 else "WATCH_SPIKE"
                else:
                    verdict = "FIRST_OR_IMPROVED"

                summary = {
                    "merchant_id": merchant_id,
                    "hub_city": primary_hub,
                    "streak_number": s_idx,
                    "streak_len": len(island),
                    "start_date": island[0].get("txn_date"),
                    "end_date": island[-1].get("txn_date"),
                    "streak_loss": streak_loss,
                    "prev_loss": prev_loss,
                    "jump_ratio": jump_ratio,
                    "dispute_count": dispute_count,
                    "verdict": verdict,
                }
                streak_summaries.append(summary)
                if verdict in {"CRITICAL_ACCEL", "WATCH_SPIKE"}:
                    escalations.append(summary)
                prev_loss = streak_loss

            merchant_streaks[merchant_id] = streak_summaries

        return {
            "valid_count": len(valid_records),
            "quarantined_count": len(quarantined),
            "quarantined": quarantined,
            "total_drift_loss": total_drift_loss,
            "merchant_streaks": merchant_streaks,
            "escalations": escalations,
        }


SAMPLE_RECORDS: list[dict[str, Any]] = [
    {"txn_id": "TX1", "merchant_id": "M_MUM_1", "hub_city": "Mumbai", "txn_date": "2026-12-01", "expected_days": 2, "actual_days": 4, "invoice_amt": 10000, "chargeback_amt": None, "status": "CHARGEBACK", "dispute": "YES"},
    {"txn_id": "TX2", "merchant_id": "M_MUM_1", "hub_city": "Mumbai", "txn_date": "2026-12-02", "expected_days": 2, "actual_days": 5, "invoice_amt": 12000, "chargeback_amt": None, "status": "REVERSED", "dispute": "YES"},
    {"txn_id": "TX3", "merchant_id": "M_MUM_1", "hub_city": "Mumbai", "txn_date": "2026-12-05", "expected_days": 2, "actual_days": 2, "invoice_amt": 8000, "chargeback_amt": 0, "status": "SETTLED", "dispute": "NO"},
    {"txn_id": "TX4", "merchant_id": "M_MUM_1", "hub_city": "Mumbai", "txn_date": "2026-12-08", "expected_days": 2, "actual_days": 6, "invoice_amt": 25000, "chargeback_amt": None, "status": "CHARGEBACK", "dispute": "YES"},
    {"txn_id": "TX5", "merchant_id": "M_MUM_1", "hub_city": "Mumbai", "txn_date": "2026-12-09", "expected_days": 2, "actual_days": 7, "invoice_amt": 30000, "chargeback_amt": None, "status": "HELD", "dispute": "YES"},
    {"txn_id": "TX6", "merchant_id": "M_PUN_2", "hub_city": "Pune", "txn_date": "2026-12-03", "expected_days": 3, "actual_days": 5, "invoice_amt": 15000, "chargeback_amt": None, "status": "SETTLED", "dispute": "NO"},
    {"txn_id": "TX7", "merchant_id": "M_PUN_2", "hub_city": "Pune", "txn_date": "2026-12-04", "expected_days": 3, "actual_days": 6, "invoice_amt": 18000, "chargeback_amt": None, "status": "HELD", "dispute": "YES"},
    {"txn_id": "TX8", "merchant_id": "M_DEL_3", "hub_city": "Delhi", "txn_date": "2026-12-02", "expected_days": 2, "actual_days": 4, "invoice_amt": 9000, "chargeback_amt": None, "status": "SETTLED", "dispute": "NO"},
    {"txn_id": "TX9", "merchant_id": "M_DEL_3", "hub_city": "Delhi", "txn_date": "2026-12-03", "expected_days": 2, "actual_days": 3, "invoice_amt": 7000, "chargeback_amt": None, "status": "SETTLED", "dispute": "NO"},
    {"txn_id": "Q1", "merchant_id": "M_BAD", "hub_city": "Mumbai", "txn_date": "2026-12-01", "expected_days": 0, "actual_days": 2, "invoice_amt": -500, "chargeback_amt": None, "status": "SETTLED", "dispute": "NO"},
]


def _normalize_records_from_df(df: pd.DataFrame) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for raw in df.to_dict(orient="records"):
        cleaned = {k: (None if pd.isna(v) else v) for k, v in raw.items()}
        records.append(cleaned)
    return records


def _attach_hub_city(streaks: list[dict[str, Any]], source_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    hub_map: dict[str, str] = {}
    for r in source_records:
        m_id = str(r.get("merchant_id") or "")
        if m_id and m_id not in hub_map and r.get("hub_city"):
            hub_map[m_id] = str(r["hub_city"])

    enriched: list[dict[str, Any]] = []
    for s in streaks:
        item = dict(s)
        item.setdefault("hub_city", hub_map.get(str(item.get("merchant_id") or ""), "UNKNOWN"))
        enriched.append(item)
    return enriched


def main() -> None:
    st.set_page_config(
        page_title="Settlement Drift & SLA Risk Radar",
        page_icon="📡",
        layout="wide",
    )

    st.title("Settlement Drift & SLA Risk Radar")
    st.caption("Multi-Hub Settlement Audit, Breach Streaks & Escalation Console")

    st.sidebar.header("Data Input")
    uploaded_file = st.sidebar.file_uploader("Upload Settlement CSV", type=["csv"])

    if uploaded_file is not None:
        raw_df = pd.read_csv(uploaded_file)
        records = _normalize_records_from_df(raw_df)
        st.sidebar.success(f"Uploaded: {uploaded_file.name}")
    else:
        records = SAMPLE_RECORDS
        st.sidebar.info("No CSV uploaded — using built-in sample data.")

    audit_result = audit_settlements(records)

    all_streaks: list[dict[str, Any]] = []
    for m_streaks in audit_result.get("merchant_streaks", {}).values():
        all_streaks.extend(m_streaks)
    all_streaks = _attach_hub_city(all_streaks, records)
    streaks_df = pd.DataFrame(all_streaks)

    st.sidebar.header("Interactive Filters")
    available_hubs = sorted(streaks_df["hub_city"].dropna().unique().tolist()) if not streaks_df.empty else []
    selected_hubs = st.sidebar.multiselect(
        "Hub City",
        options=available_hubs,
        default=available_hubs,
    )

    verdict_options = ["CRITICAL_ACCEL", "WATCH_SPIKE", "FIRST_OR_IMPROVED"]
    selected_verdicts = st.sidebar.multiselect(
        "Verdict",
        options=verdict_options,
        default=verdict_options,
    )

    if not streaks_df.empty:
        filtered_df = streaks_df.copy()
        if selected_hubs:
            filtered_df = filtered_df[filtered_df["hub_city"].isin(selected_hubs)]
        if selected_verdicts:
            filtered_df = filtered_df[filtered_df["verdict"].isin(selected_verdicts)]
    else:
        filtered_df = pd.DataFrame(
            columns=[
                "merchant_id", "hub_city", "streak_number", "streak_len",
                "start_date", "end_date", "streak_loss", "prev_loss",
                "jump_ratio", "dispute_count", "verdict",
            ]
        )

    escalations = audit_result.get("escalations", [])
    kpi1, kpi2, kpi3, kpi4 = st.columns(4)
    kpi1.metric("Valid Transactions", audit_result.get("valid_count", 0))
    kpi2.metric("Quarantined Records", audit_result.get("quarantined_count", 0))
    kpi3.metric("Total Drift Loss", f"{audit_result.get('total_drift_loss', 0.0):,.2f}")
    kpi4.metric("Active Escalations", len(escalations))

    st.divider()

    tab1, tab2, tab3 = st.tabs([
        "Escalations & Alerts",
        "All Merchant Streaks",
        "Quarantined Data",
    ])

    with tab1:
        st.subheader("Escalations & Alerts (CRITICAL_ACCEL & WATCH_SPIKE)")
        if filtered_df.empty:
            esc_df = pd.DataFrame()
        else:
            esc_df = filtered_df[filtered_df["verdict"].isin(["CRITICAL_ACCEL", "WATCH_SPIKE"])].copy()

        if esc_df.empty:
            st.info("No escalations match the current filters.")
        else:
            st.dataframe(esc_df, use_container_width=True, hide_index=True)

            chart_df = esc_df.dropna(subset=["jump_ratio"]).copy()
            if not chart_df.empty:
                chart_df["label"] = chart_df["merchant_id"].astype(str) + " #" + chart_df["streak_number"].astype(str)
                st.bar_chart(chart_df.set_index("label")["jump_ratio"])
            else:
                st.caption("No numeric jump_ratio values available for charting yet.")

    with tab2:
        st.subheader("All Merchant Streaks")
        if filtered_df.empty:
            st.info("No streaks match the current filters.")
        else:
            cols = [
                c for c in [
                    "merchant_id", "hub_city", "streak_number", "streak_len",
                    "start_date", "end_date", "streak_loss", "prev_loss",
                    "jump_ratio", "dispute_count", "verdict",
                ] if c in filtered_df.columns
            ]
            st.dataframe(filtered_df[cols], use_container_width=True, hide_index=True)

    with tab3:
        st.subheader("Quarantined Data (Invalid Values)")
        quarantined_raw = audit_result.get("quarantined", [])
        if not quarantined_raw:
            st.info("No quarantined records found.")
        else:
            q_rows = []
            for item in quarantined_raw:
                rec = item.get("record", {}) if isinstance(item, dict) else {}
                row = {"index": item.get("index"), "reason": item.get("reason")}
                if isinstance(rec, dict):
                    row.update(rec)
                q_rows.append(row)
            st.dataframe(pd.DataFrame(q_rows), use_container_width=True, hide_index=True)

    st.divider()
    report_df = filtered_df if not filtered_df.empty else pd.DataFrame(all_streaks)
    csv_buf = io.StringIO()
    report_df.to_csv(csv_buf, index=False)

    st.download_button(
        label="Download Audit Report (CSV)",
        data=csv_buf.getvalue().encode("utf-8"),
        file_name="settlement_audit_report.csv",
        mime="text/csv",
    )


if __name__ == "__main__":
    main()
