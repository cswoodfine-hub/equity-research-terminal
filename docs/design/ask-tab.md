# Ask tab, as built

The Ask tab, 29 Dec 2026 (`frontend/components/askboard`). The user asked for the original's structure and colours, more informative and better looking, on one screen. They looked at a quieter version, kept the first, and asked for the box itself to be easier to find.

## The opening screen

The box is at the top, as wide as the questions below it, outlined in green, and reads "Ask anything about AstraZeneca, or the whole book". The "/" key puts the cursor in it from anywhere on the page. Typing offers the opening questions that match.

Under it are nine questions. Seven are about the company and two about the whole book. Each shows its figure and a small picture of the read behind it, so the screen informs before anything is asked. Which seven depends on the company: a company with no product on sale is asked about cash and its next readouts, one with sales about exclusivity and the readouts that move it most.

On the right is what can be read on the company, how old it is, and what is missing.

## An answer

Three columns.

| Column | Holds |
|---|---|
| Left | what has been asked, and what to ask next |
| Middle | the answer in one sentence, a picture, the reasons, and what the reads did not hold |
| Right | each read the answer was made from, and the answer's figures taken from it |

- Every figure in the answer is looked for in the reads. One that is found is underlined and leads to its read. One that is not is amber, on its own list, with the advice to check it.
- The what-if picture has a slider for the odds. It saves nothing.
- The answer can be copied with its question and reads, or started as a thesis.

## Rules

- The page computes nothing. A figure on a card, in a picture or in an answer is one a desk tool returned.
- The code draws the picture and traces the figures. The model writes the words and nothing else.
- With no model key the questions, figures, pictures and reads are all there. The words are missing and the page says why.
- The reader's own holdings are listed as kept from the model unless `CHAT_ALLOW_PORTFOLIO=1`.
- One screen from 980px wide, with no page scroll at 1280 by 720 and above. A long answer scrolls inside its own panel. Narrower than 980px the panels stack.
- `ER_ASK_BOARD=0` draws the earlier box, which still stands on the Strategy page and beside the Trading board.
