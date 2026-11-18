# Nimbotics website

Next.js 16 (App Router) and Tailwind 4. Next.js 16 differs from older versions: read
`node_modules/next/dist/docs/` before using an API you have not used here (see [AGENTS.md](AGENTS.md)).

From the repo root, `make dev` starts this site on http://localhost:3000 with the backend on :8000. On its own:

```bash
npm run dev     # dev server
npm run build   # production build
npm run lint    # eslint
npm test        # unit tests in lib/**/*.test.mts (node --test)
npx playwright test                                   # e2e/ (prefer `make e2e` from the root)
npx playwright test -c playwright.split.config.ts     # e2e-split/: library site + real engine
```

## Settings (read at build time)

| Variable | Default | What it does |
|---|---|---|
| `NEXT_PUBLIC_API_BASE` | `http://localhost:8000` | the site's own backend (full or library mode) |
| `NEXT_PUBLIC_ENGINE_BASE` | `http://localhost:17860` | where the Lab looks for a local engine when the site does not simulate |
| `NEXT_PUBLIC_ENGINE_INSTALLER` | unset | set to `published` only once an engine release exists; until then /engine shows the source steps |

## Where things are

- `app/`: routes (Library, Lab, Blog, How it works, /engine, /present, sign-in, robots, skills, history).
- `components/`: UI by feature (`lab/`, `library/`, `run/`, `transfer/`, `hood/`, `how/`, …), shared bits in `ui.tsx`.
- `lib/`: API client (`api.ts`), backend/engine selection (`backend.tsx`, `engineReach.ts`), types, formatters.
- `scripts/`: `screenshots.mjs` (refreshes `assets/screenshots/`) and `og-image.mjs`.
