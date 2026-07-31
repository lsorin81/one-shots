# Install Worktree

This command finishes setting up an isolated worktree environment. The `.ports.env`, `.env`, `.mcp.json`, and `playwright-mcp-config.json` files are already created by the ADW Python setup (`setup_worktree_environment` in `adws/adw_modules/worktree_ops.py`) before this command runs.

IMPORTANT: Work only inside the worktree directory. Do not read or copy files from the parent repo or sibling worktrees — such commands are blocked by a sandbox hook and will terminate this session.

## Parameters
- Worktree path: {0}
- Dev server port: {1}

## Steps

1. **Navigate to worktree directory**
   ```bash
   cd {0}
   ```

2. **Verify environment files exist**
   Check that these files are present in the worktree (they should already exist):
   - `.ports.env` containing `DEV_SERVER_PORT={1}`
   - `.env` (parent repo's env vars plus the port override)
   - `.mcp.json` (points to the worktree's absolute `playwright-mcp-config.json` path)
   - `playwright-mcp-config.json` (video dir points to the worktree's `videos/` directory)
   - `videos/` directory

   If `.env` is missing, create a minimal one from the worktree's own `.env.sample` and append the contents of `.ports.env`. Do NOT attempt to copy it from the parent repo.

3. **Install dependencies**
   - Find all `package.json` files in the worktree (exclude `node_modules` directories)
   - For each `package.json` found, run `npm install` in that directory
   - Install from the innermost directories first (deepest paths first) to handle nested projects correctly

## Report
- Confirm each environment file listed above exists (note any missing)
- Show port assignment
- Confirm dependencies installed
