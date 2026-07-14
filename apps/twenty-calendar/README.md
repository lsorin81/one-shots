# Twenty Calendar

A public countdown calendar built around a rolling cycle of **20 appointments**. The
header always shows how many slots are left before the cycle resets, anyone can add or
edit an appointment (no sign‑in), and each one can be synced to Google Calendar in a
click.

## Key behavior

- **Rolling 20‑slot cycle.** Appointments are numbered by position — `1/20`, `2/20`, …
  up to `20/20`. Add the 21st and numbering starts fresh at `1/20` for a new cycle.
- **Live countdown header.** A progress ring and a big "N left" counter track how many
  of the current cycle's 20 slots remain, plus the label the next appointment will get.
- **Auto‑named appointments.** You type a name like `gym appointment`; it's stored and
  displayed with its slot prefix, e.g. `14/20 gym appointment`.
- **Google Calendar sync.** Each appointment's **Sync** button opens a pre‑filled
  Google Calendar event using the standard `render?action=TEMPLATE` URL — no API keys
  or extra dependencies.
- **Open to edit.** Anyone can add, edit, and delete appointments. The board persists
  to the browser's local storage (a shared backend would be the production swap‑in).
- **Cycle‑complete moment.** Filling all 20 slots shows a "cycle complete" banner before
  the next appointment rolls the counter back to `1/20`.

Accessible and responsive throughout: labeled inputs, live regions for the countdown,
visible focus states, and reduced‑motion support.

## Run locally

```bash
npm install
npm run dev
```

Then open [http://localhost:3000](http://localhost:3000).

Other scripts: `npm run build` (production build), `npm run start` (serve the build),
`npm run lint`.

## Structure

- `src/app/page.tsx` — the full interactive board (client component).
- `src/app/lib/twenty.ts` — pure cycle logic and the Google Calendar URL builder.
- `src/app/layout.tsx`, `src/app/globals.css` — document shell, fonts, and theme.
