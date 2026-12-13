# Archived Phase 6 and 6.5 results

These files are kept for history only. They come from an earlier archive (7 scrape days) and an earlier fare model. They report a fixed 1.05x price multiplier winning at about PKR 4.9M, which no longer holds. Do not quote them. Current results are in ../seat_factor_variation.md and ../../models/v2/varied_seat_factor_policy*.json.

EXAMINER_REPORT_2026-12-13.md is the internal pre-hardening audit of commit 20c1a60. It describes problems that later commits fixed, so its grades and findings are superseded.

check_price_curve.py is the Phase 6 script that produced seat_factor_curve.md. It is archived with its output and is not part of the current workflow.

demo_walkthrough.md is the Phase 7 demo script. It quotes the superseded LightGBM result (PKR 2,150) and the old claim that seat factor led every comparison. It is replaced by docs/DEMO_SCRIPT.md.

q_learning_training_curve_pre_fix.png was drawn before the policy study stopped reading the local audit database. The current curve is reports/figures/q_learning_training_curve.png.
