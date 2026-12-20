📡 Settlement Drift & SLA Risk Radar ✨🛡️

🚀 Automated Settlement Auditing, Breach Streak Detection & Escalation Alerts

📌 What Is This Project? 💡

Settlement Drift & SLA Risk Radar is an interactive data analytics and operations-audit web application built with Python and Streamlit. Powered by the custom audit_settlements engine, it reviews merchant settlement and SLA records to isolate invalid entries, measure revenue leakage (drift_loss), group consecutive delay breaches into streaks, and highlight sudden escalations before they turn into major financial damage.

🎯 What Does This Project Do? 🛠️

1. 🧹 Data Quarantine & Hygiene: Automatically catches invalid or corrupted records (invoice_amt <= 0, expected_days <= 0, or actual_days < 0) and separates them from main reporting so bad rows never distort totals or ratios.
2. 💸 Rule-Based Drift Loss Calculation: Evaluates financial exposure across CHARGEBACK, REVERSED, HELD, and delayed SETTLED settlements with safe fallback handling.
3. 🔥 Consecutive Breach Streaks (Gaps & Islands): Orders merchant transactions safely in date sequence and groups back-to-back SLA breaches (streak_len >= 2) so recurring failures stand out clearly.
4. 📈 Velocity Jump & Escalation Verdicts: Compares each streak against the previous one using jump_ratio and dispute counts to assign clear verdicts:
   1. 🚨 CRITICAL_ACCEL — Drift loss jumped above the previous streak and dispute_count >= 2
   2. ⚠️ WATCH_SPIKE — Drift loss jumped compared to the previous streak
   3. ✅ FIRST_OR_IMPROVED — First qualifying streak or no upward acceleration
5. 🎛️ Interactive Dashboard Experience: Features 4 top KPI cards, sidebar filters (hub_city, verdict), 3 focused tabs (Escalations & Alerts, All Merchant Streaks, Quarantined Data), and a CSV export button for audited results.

🔍 How the Audit Flow Works Internally ⚙️

1. Validation Layer: Checks record types, numeric safety, and quarantine thresholds before scoring begins.
2. Loss & Breach Layer: Computes drift_loss, flags SLA breaches, and marks dispute-backed transactions.
3. Streak & Comparison Layer: Builds merchant-level breach islands, calculates prev_loss and jump_ratio, and surfaces high-priority escalations.
4. Presentation Layer: Turns those verdicts into clear metrics, charts, filterable tables, and downloadable reports.

🌟 Why Is This Project Useful? 🚀

1. ⚡ Replaces slow, manual row-by-row spreadsheet reviews with repeatable automated audit logic.
2. 🧠 Connects data cleaning, streak tracking, and risk escalation inside one clean web interface.
3. 📥 Supports both built-in sample data and custom CSV uploads for instant testing.
4. 🛡️ Protects decision-makers from zero-division traps, unsorted same-day transactions, and silent leakage.

👥 Who Is This Project For? 💼

1. 🏦 Fintech & Payment Operations Teams: Detect chargeback waves, held-fund exposure, and repeat settlement delays early.
2. 🚚 Logistics & Hub Managers: Track SLA breaches and merchant consistency across multiple cities.
3. 📊 Data Analysts & Self-Taught Builders: Showcase end-to-end analytical thinking from raw records to an interactive dashboard.

🔗 GitHub Repository:https://github.com/techrabiya/settlement-drift-risk-radar

🌐 Live App Link:https://settlement-drift-risk-radar-f8vtkoetp2pwch55t5enrh.streamlit.app/

👩‍💻 Creator:
  Rabiya — Self-taught data analytics & Python builder turning raw operational data into sharp, actionable decisions. ✨📊🚀
