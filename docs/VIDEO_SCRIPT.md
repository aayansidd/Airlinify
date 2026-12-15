# Video: demo outline and recording checklist

The slides and the video are made outside this repository. This page covers only the parts of the recording that use the code. Every number comes from [NUMBERS.md](NUMBERS.md).

## Demo outline (2 to 3 minutes of the video)

| Time | On screen | Shows |
| --- | --- | --- |
| 0:00 to 1:40 | Dashboard in demo mode (`scripts\start_demo.bat`), following [DEMO_SCRIPT.md](DEMO_SCRIPT.md) up to Decision history | **Success:** flight A at −4.00% (behind pace, above the rival median), then Accept A, Edit B, Reject C, and Decision history |
| 1:40 to 2:00 | Dashboard: Override with 50000 on flight B | **Unsuccessful case in the UI:** the guardrail message "Enter a price from PKR 20,942 to PKR 44,875"; Save is disabled |
| 2:00 to 2:40 | Terminal, large font: `.venv\Scripts\python.exe scripts\demo_terminal.py` | **Code and terminal visible:** a 200 for flight A, a **422** blocked edit above the ceiling, and a **404** for a date with no data (2027-03-01) |
| 2:40 to 3:00 | Editor showing `seat_factor_price` in `src/pricing/recommend/seat_factor.py` | The rule that produced the −4.00% (see [PRICING_RULE.md](PRICING_RULE.md)) |

Speakers: `[SPEAKER FOR EACH ROW: to be decided by the team]`.

## Recording checklist

- [ ] Run `scripts\reset_demo.bat` (or `scripts\start_demo.bat`) before every take. Do not use **Update actual load** on flights A, B or C.
- [ ] Open **Model & Data** once before recording; the first load takes about 6 s.
- [ ] Record at **1080p**. Use a browser zoom and terminal font readable at 1080p (terminal at least 18 pt).
- [ ] **Every member speaks.**
- [ ] No copyrighted music.
- [ ] Title: `AI Project: Airlinify | 554151, 570014, 555585`.
- [ ] Description, first line: the GitHub link https://github.com/aayansidd/Airlinify.
- [ ] Set visibility to **Public**, then open the link in a private window to confirm it plays.
- [ ] Do not edit or re-upload after the deadline.
