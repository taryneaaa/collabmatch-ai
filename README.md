<img src="static/img/logo.svg" alt="CollabMatch" height="56">

A two-sided swipe app that matches college event organizers with local businesses willing to sponsor, donate or partner. Students swipe on businesses ranked by fit; a right swipe opens an AI-written pitch (Gemini) that the student edits and sends. Businesses swipe on events. A chat opens only when both sides swipe right.

## Run it

```
uv sync
uv run python app.py
```

Open **http://localhost:5000**.

To turn on AI-written pitches, get a free key at https://aistudio.google.com/apikey and set it before running:

- Windows PowerShell: `$env:GEMINI_API_KEY="your-key"`
- Mac/Linux: `export GEMINI_API_KEY="your-key"`

Without a key the app still works and uses a fill-in template, and it says so on screen. To use a different model, set `GEMINI_MODEL` (default `gemini-3.5-flash`).

**Demoing both sides:** each browser window keeps one sign-in. Use a normal window for the student and a private/incognito window for the business.

## Tests

```
uv run pytest
```

## Layout

| Path | What it does |
| --- | --- |
| `app.py` | Flask routes: pages, sign-in, and the JSON API the swipe deck calls |
| `collabmatch/matching.py` | Rule-based ranking score and the mutual-match rule |
| `collabmatch/ai.py` | Prompt builder and Gemini call, with a template fallback |
| `collabmatch/store.py` | SQLite storage for events, swipes, pitches, chat and confirmations |
| `data/businesses.json` | 58 fictional local businesses |
| `templates/` | HTML pages (Jinja) |
| `static/css/app.css` | Electric Indigo theme |
| `static/js/app.js` | Drag-to-swipe deck, AI pitch sheet, match screen, chat |
| `static/img/` | Logo, logo for dark backgrounds, favicon |
| `tests/` | pytest tests for ranking, the AI handler and the API |

## Brand

| Color | Hex | Used for |
| --- | --- | --- |
| Indigo | `#1E1B4B` | Text, dark screens |
| Violet | `#7C5CFF` | Buttons, swipe right, links |
| Lilac | `#EDE9FF` | Backgrounds, chips |
| Hot pink | `#FF4F9A` | Highlights, matches |

Fonts: Outfit (headings) and Inter (text), both from Google Fonts.
