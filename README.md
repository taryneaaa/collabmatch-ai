# CollabMatch AI

A two-sided swipe marketplace that matches college event organizers with local businesses willing to sponsor, donate or partner. The Gemini API drafts a personalized sponsorship request each time a student swipes right.

## Run it

```
uv sync
uv run streamlit run app.py
```

To turn on AI drafting, get a free key at https://aistudio.google.com/apikey and set it before running:

- Mac/Linux: `export GEMINI_API_KEY="your-key"`
- Windows PowerShell: `$env:GEMINI_API_KEY="your-key"`

Without a key the app still works and uses a fill-in template instead.

## Tests

```
uv run pytest
```

## Layout

| Path | What it does |
| --- | --- |
| `app.py` | Streamlit UI: student, business and matches screens |
| `collabmatch/matching.py` | Rule-based ranking and the mutual-match rule |
| `collabmatch/ai.py` | Prompt builder and Gemini call, with a template fallback |
| `collabmatch/store.py` | SQLite storage for events, swipes, requests, chat |
| `data/businesses.json` | Seed list of 10 sample local businesses |
| `tests/` | pytest tests for ranking, matching and the AI handler |
