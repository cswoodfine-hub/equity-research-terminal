# claude/project-thread-abag4y: the Ask tab on one screen, each figure traced to its read

For `CLAUDE.md`, with the notes on the desk tools. Label: facts. No value moves: no file under `data/`
and no valuation module changes, so all 76 companies are valued by the same code on the same inputs
before and after. The design as built is `docs/design/ask-tab.md`.

- **`backend/ask_board.py`: the opening questions.** `GET /ask/board?ticker=` makes about a dozen desk tool
  reads side by side and returns nine questions, each with a figure and the data for a small picture, and
  how much can be read on the company. It calls no model and writes nothing. A read that does not answer
  loses its question and `complete` is false, so the page asks again and does not keep that board.
- **`backend/ask_answer.py`: figures traced by code.** Each amount, percentage and date in an answer is
  looked for in the leaves of the reads it was made from, at the precision it is written to. It says which
  read and which row, or that no read holds it. A bare small whole number or a bare year is left as a word.
  A match says the figure is in the read, not that the sentence around it is right.
- **`POST /ask` takes `page` and `card`.** With `page: "ask"` a reply also carries `view` (the answer laid
  out, its figures traced) and `exhibit` (its picture). With a `card` too, that question's reads are made
  before the model is asked and handed over with it, which saves a round; not to Groq, whose hosted model
  takes too little text. The Trading and Strategy boxes send neither and get the reply they always got.
- **`frontend/ask_page.py` and `components/askboard/`.** One frame, in one Streamlit fragment. The board is
  fetched when the tab can first be seen, not with the page, because Streamlit 1.50 draws every tab on
  every load. The conversation is still kept under `ask_turns_{ticker}`, shared with the Trading tab.
- **With no key** the questions, figures, pictures and reads all still show, and the page says that only
  the words are missing.
- **The earlier box stands behind it:** `ER_ASK_BOARD=0`.
- `ask_board.drug_name` is `universe_board_view.drug_name` again, because the back end cannot import the
  frontend; a test holds the two together.
- **Not tested here:** an answer written by a real model on this page. The cloud has no key, so the answers
  in the tests and the pictures were scripted. Ask two or three questions on the Mac before relying on it.
