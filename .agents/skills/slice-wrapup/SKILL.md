---
name: slice-wrapup
description: >-
  Orchestrate the Spec Kit slice wrapup workflow (converge -> context cleanup)
  with automatic Git and GitHub hygiene (convergence issue sync, conventional commits,
  branch push, issue linking, and promoting the Draft PR to Ready for Review) after
  /speckit-implement completes. Use when verifying a completed vertical slice, checking
  for remaining gaps, cleaning agent/workspace context, and finalizing the PR.
compatibility: "Requires spec-kit project structure with .specify/ directory, installed git/github/agent-context extensions, and gh CLI (or GitHub MCP)"
metadata:
  author: "moc-study-db"
  workflow: "converge -> context-cleanup -> github-hygiene"
---

# Slice Wrapup (`converge → context cleanup → GitHub hygiene`)

Post-implementation verification and wrapup for a vertical slice. Runs convergence against the slice artifacts, automatically syncs any gap tasks to GitHub and halts for `/speckit-implement` if work remains, and—once converged—performs agent/workspace context cleanup and automatically finalizes Git & GitHub hygiene (commit, push, issue linking, and promoting the PR to Ready for Review).

## User Input

```text
$ARGUMENTS
```

You **MUST** consider `$ARGUMENTS` (e.g., `--local-only` / `--no-github` to skip remote GitHub steps, or extra verification notes) before proceeding.

## Operating Constraints

- **Never modify application code during convergence.** Gap remediation is strictly the job of `/speckit-implement` (left untouched).
- **Do NOT run final context cleanup or mark the PR ready while unbuilt work remains.** If `speckit-converge` appends tasks (`tasks_appended`), sync them to GitHub and hand back to `/speckit-implement`.
- **Never delete permanent Spec Kit artifacts** (`specs/<NNN>-<short-name>/*`, `.specify/memory/constitution.md`, or committed source/docs). Context cleanup targets only stale agent context pointers, temporary scratch files, and conversation hygiene.
- **GitHub hygiene runs automatically** (commit, push, issue sync/linking, PR update, and `gh pr ready`) whenever `speckit-git-remote` confirms a `github.com` remote—unless the user explicitly passes `--no-github` or `--local-only`.
- **Never auto-merge to `main` or delete branches** unless explicitly instructed by the user. Promoting the PR to Ready for Review is the final human review gate.
- **GitHub tool resolution**: Use GitHub MCP tools if connected; otherwise use the authenticated `gh` CLI while preserving `speckit-github-taskstoissues` deduplication (`\bT\d{3,}\b`) and canonical title (`T###: <description>`) rules.

---

## Stage 0 — Pre-Flight & Git/GitHub State Check (`speckit-git-validate`, `speckit-git-remote`)

1. **Validate feature branch (`speckit-git-validate`)**:
   - Follow `.agents/skills/speckit-git-validate/SKILL.md` to verify we are on the active slice's feature branch (`<BRANCH_NAME>`) and its matching `specs/<NNN>-*` directory exists.
2. **Verify prerequisites**:
   - Run `.specify/scripts/powershell/check-prerequisites.ps1 -Json -RequireSpec -RequireTasks -IncludeTasks` from repo root.
   - Abort with a clear message if `spec.md`, `plan.md`, or `tasks.md` is missing.
3. **Detect GitHub remote & existing PR (`speckit-git-remote`)**:
   - Follow `.agents/skills/speckit-git-remote/SKILL.md` (`git config --get remote.origin.url`).
   - If `origin` points to `github.com`, check for an existing PR for `<BRANCH_NAME>` (`gh pr view --json number,url,isDraft,state`) and open issues labeled `slice-<NNN>`.

---

## Stage 1 — Convergence Check (`speckit-converge` + Automatic Gap Hygiene)

1. **Run convergence (`speckit-converge`)**:
   - Follow `.agents/skills/speckit-converge/SKILL.md` in full:
     - Assess the current codebase against `spec.md`, `plan.md`, `tasks.md`, and `.specify/memory/constitution.md`.
     - Classify any gaps (`missing`, `partial`, `contradicts`, `unrequested`) with severity (`CRITICAL` / `HIGH` / `MEDIUM` / `LOW`).
     - Output the **Convergence Findings** table and summary metrics.
     - Execute `after_converge` extension hooks if configured in `.specify/extensions.yml`.
2. **Branch on outcome**:
   - **Outcome A — `tasks_appended` (actionable findings remain)**:
     - Confirm the new `## Phase N: Convergence` tasks were appended to `tasks.md` without modifying existing tasks or application code.
     - **Automatic gap GitHub hygiene** (when `origin` is `github.com` and not `--local-only`):
       - Commit `tasks.md` (`chore(spec): append convergence tasks for <NNN>-<short-name>`) and push `<BRANCH_NAME>`.
       - Ensure labels `slice-<NNN>` and `convergence` exist, then run `.agents/skills/speckit-github-taskstoissues/SKILL.md` (via GitHub MCP or `gh` CLI) to create deduplicated issues for the newly appended `T###` convergence tasks.
       - If a Draft PR exists for `<BRANCH_NAME>`, post a concise comment (`gh pr comment`) noting the convergence phase number and count of remaining tasks.
     - **STOP wrapup here.** Instruct the user to run **`/speckit-implement`** to complete the appended convergence tasks, then re-run **`/slice-wrapup`**.
   - **Outcome B — `converged` (zero actionable findings, `tasks.md` byte-for-byte unchanged)**:
     - Report `"✅ Converged — the implementation satisfies the spec, plan, and tasks."`
     - Proceed directly to Stage 2 (Context Cleanup).

---

## Stage 2 — Context Cleanup (`speckit-agent-context-update` & Workspace Hygiene)

1. **Refresh managed agent context (`speckit-agent-context-update`)**:
   - Follow `.agents/skills/speckit-agent-context-update/SKILL.md` and run:
     `.specify/extensions/agent-context/scripts/powershell/update-agent-context.ps1`
   - Inspect `AGENTS.md` (and any files listed in `.specify/extensions/agent-context/agent-context-config.yml`):
     - Verify the `<!-- SPECKIT START --> ... <!-- SPECKIT END -->` block is clean and accurate.
     - Prune any stale, slice-local scratch notes, resolved TODOs, or superseded reminders outside the managed block (preserve permanent project conventions).
2. **Workspace hygiene audit**:
   - Run `git status --short` to inspect untracked, temporary, or stray files (e.g., temporary commit message files, debug logs, ad-hoc test artifacts, `.tmp` files).
   - Remove obvious temporary scratch files only after listing them; never remove `specs/` artifacts or slice deliverables.
   - Verify `.specify/feature.json` accurately reflects the completed slice.
3. **Conversation context hygiene**:
   - In the final report, recommend running `/compact` (or starting a fresh conversation) before kicking off the next slice.

---

## Stage 3 — Automatic GitHub Hygiene & PR Readiness (`speckit-git-validate`, `speckit-git-commit`, `speckit-git-remote`, `gh`)

Run these steps automatically (skip remote GitHub actions gracefully if no `github.com` remote is configured, `gh` is unauthenticated, or `--local-only` / `--no-github` was specified):

1. **Final branch check (`speckit-git-validate`)**:
   - Confirm branch naming matches the slice and check `git status --short`.
2. **Automatic wrapup commit (`speckit-git-commit`)**:
   - If context cleanup or final verification produced changes (e.g., updated `AGENTS.md` or checked-off `tasks.md`), stage and commit with a Conventional Commit message (e.g., `chore(context): wrap up <NNN>-<short-name>`).
3. **Push branch & check base sync**:
   - Run `git push -u origin <BRANCH_NAME>`.
   - Run `git fetch origin main` and check whether `<BRANCH_NAME>` is behind `origin/main` (report clearly if a rebase/merge from `main` is recommended before merging the PR).
4. **Automatic GitHub issue hygiene**:
   - Confirm `origin` is `github.com` via `speckit-git-remote`.
   - Fetch open issues for this slice (`gh issue list --label "slice-<NNN>" --state open --limit 500 --json number,title`).
   - Match each completed `- [x] T###` task in `tasks.md` to its GitHub issue `#<num>` and collect a `Closes #<num>` list so GitHub automatically closes them upon PR merge.
   - Flag any open `slice-<NNN>` issue that does not map to a completed task (so nothing falls through the cracks).
5. **Promote Draft PR to Ready for Review (or create PR)**:
   - Update the PR description (`gh pr edit`)—or create a new PR targeting `main` (`gh pr create --base main --head <BRANCH_NAME>`) if none exists—with:
     - Slice summary & links to `specs/<NNN>-<short-name>/spec.md`, `plan.md`, `tasks.md`
     - Convergence verdict (`✅ Converged` with counts checked)
     - Verification / test gate summary
     - `Closes #<num>` lines for all completed slice task issues
   - If the PR is currently a Draft, promote it to Ready for Review via `gh pr ready`.
   - **Do NOT merge the PR automatically**; present the ready PR URL for human review and merge.

---

## Completion Report

Present a concise wrapup summary containing:
- **Convergence Verdict**: `✅ Converged` (with counts checked) or `⚠ Tasks Appended` (with count & phase number, halting before cleanup)
- **Context Cleanup**: `AGENTS.md` refresh status, temporary files cleaned (or none found), working tree status
- **GitHub Hygiene**:
  - Branch & push status (`origin/<BRANCH_NAME>`) + sync status vs `origin/main`
  - Wrapup commit hash (if any)
  - Issues synced / linked with `Closes #...` (and any unmapped open slice issues flagged)
  - PR URL & state (`Ready for Review` when converged, or `Draft` with convergence comment when `tasks_appended`)
- **Next Steps**:
  - If `tasks_appended`: Run **`/speckit-implement`**, then re-run **`/slice-wrapup`**.
  - If `converged`: Review & merge the PR on GitHub, run `/compact` (or open a fresh chat), then run **`/slice-kickoff`** for the next slice in `docs/06-slice-roadmap.md`.

## Done When

- [ ] Branch, prerequisites, and GitHub remote validated (`speckit-git-validate`, `speckit-git-remote`, `check-prerequisites.ps1`)
- [ ] Convergence run completed (`speckit-converge`)
- [ ] If `tasks_appended`: `tasks.md` committed & pushed, new convergence tasks synced via `speckit-github-taskstoissues`, Draft PR commented, and user handed back to `/speckit-implement`
- [ ] If `converged`: `AGENTS.md` refreshed (`speckit-agent-context-update`), workspace hygiene audited, wrapup committed & pushed, completed issues linked with `Closes #...`, PR promoted to Ready for Review (`gh pr ready`), and `/compact` + next slice recommended
