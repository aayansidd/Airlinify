# Slides

Put the final 10-slide deck here as `Airlinify_slides.pptx` (and optionally a PDF export).

Check it before submitting:

```cmd
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe scripts\check_slides.py
```

The checker confirms exactly 10 slides, text of at least 24 pt, links and registration numbers on slide 1 only, and no leftover placeholders. Every number on the slides must come from [docs/NUMBERS.md](../NUMBERS.md).
