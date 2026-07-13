# Scaffold a One-Shot App

Customize the newly created Next.js app at `$1` to match the product request in `$2`.

## Requirements

- Treat `$2` as JSON containing the issue title and body; use both as the product brief.
- Edit files only inside the absolute app directory `$1`.
- Replace the default landing page by updating `src/app/page.tsx`, `src/app/layout.tsx`, and `src/app/globals.css`.
- Build a polished, responsive, accessible interface that clearly implements the brief.
- Use only the app's existing TypeScript, React, Next.js, and Tailwind capabilities.
- Do not add dependencies, start a dev server, run a build, or make any git commits.
- Update the package name in `package.json` to match the app directory name.
- Replace `README.md` with a concise description, key behavior, and local run instructions.
- Preserve a valid Next.js App Router structure and avoid editing generated lockfile dependency data.

When finished, return one short paragraph summarizing the customization.
