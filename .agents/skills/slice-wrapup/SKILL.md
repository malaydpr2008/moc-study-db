---
name: slice-wrapup
description: >-
  Orchestrate the Spec Kit slice wrapup workflow (converge -> context cleanup)
  with integrated Git and GitHub Spec Kit skills after /speckit-implement completes.
  Use when verifying a completed vertical slice, checking for remaining gaps,
  cleaning agent/workspace context, and preparing the branch for review or PR.
compatibility: "Requires spec-kit project structure with .specify/ directory and installed git, github, and agent-context extensions"
metadata:
  author: "moc-study-db"
  workflow: "converge -> context-cleanup"
---

# Slice Wrapup (`converge → context cleanup`)

Post-implementation verification and wrapup for a vertical slice. Runs convergence against the slice artifacts, halts for `/speckit-implement` if gaps remain, and—once converged—performs agent/workspace context cleanup and Git/GitHub wrapup.

## User Input

```text
$ARGUMENTS
```

You **MUST** consider `$ARGUMENTS` (e.g., whether to open a PR, sync convergence tasks to GitHub issues, or skip optional GitHub steps) before proceeding.

## Operating Constraints

- **Never modify application code during convergence.** Gap remediation is strictly the job of `/speckit-implement` (left untouched).
- **Do NOT run final context cleanup or open a PR while unbuilt work remains.** If `speckit-converge` appends tasks (`tasks_appended`), stop after syncing/reporting them and hand back to `/speckit-implement`.
- **Never delete permanent Spec Kit artifacts** (`specs/<NNN>-<short-name>/*`, `.specify/memory/constitution.md`, or committed source/docs). Context cleanup targets only stale agent context pointers, temporary scratch files, and conversation hygiene.
- **Ask before remote GitHub mutations** (pushing branches, creating PRs, or closing GitHub issues) unless explicitly requested in `$ARGUMENTS`.

---

## Stage 0 — Pre-Flight & Branch Validation (`speckit-git-validate`, `speckit-git-remote`)

1. **Validate feature branch (`speckit-git-validate`)**:
   - Follow `.agents/skills/speckit-git-validate/SKILL.md` to verify we are on the active slice's feature branch and its matching `specs/<NNN>-*` directory exists.
2. **Verify prerequisites**:
   - Run `.specify/scripts/powershell/check-prerequisites.ps1 -Json -RequireSpec -RequireTasks -IncludeTasks` from repo root.
   - Abort with a clear message if `spec.md`, `plan.md`, or `tasks.md` is missing.
3. **Detect GitHub remote (`speckit-git-remote`)**:
   - Follow `.agents/skills/speckit-git-remote/SKILL.md` (`git config --get remote.origin.url`) so later stages know whether GitHub integration is available.

---

## Stage 1 — Convergence Check (`speckit-converge`)

1. **Run convergence (`speckit-converge`)**:
   - Follow `.agents/skills/speckit-converge/SKILL.md` in full:
     - Assess the current codebase against `spec.md`, `plan.md`, `tasks.md`, and `.specify/memory/constitution.md`.
     - Classify any gaps (`missing`, `partial`, `contradicts`, `unrequested`) with severity (`CRITICAL` / `HIGH` / `MEDIUM` / `LOW`).
     - Output the **Convergence Findings** table and summary metrics.
     - Execute `after_converge` extension hooks if configured in `.specify/extensions.yml`.
2. **Branch on outcome**:
   - **Outcome A — `tasks_appended` (actionable findings remain)**:
     - Confirm the new `## Phase N: Convergence` tasks were appended to `tasks.md` without modifying existing tasks or application code.
     - If `speckit-git-remote` detected a GitHub repository, offer (or run if requested) `.agents/skills/speckit-github-taskstoissues/SKILL.md` to create GitHub issues for the newly appended `T###` convergence tasks (existing task IDs are automatically deduplicated).
     - **STOP wrapup here.** Instruct the user to run **`/speckit-implement`** to complete the appended convergence tasks, then re-run **`/slice-wrapup`**.
   - **Outcome B — `converged` (zero actionable findings, `tasks.md` byte-for-byte unchanged)**:
     - Report `"✅ Converged — the implementation satisfies the spec, plan, and tasks."`
     - Proceed to Stage 2 (Context Cleanup).

---

## Stage 2 — Context Cleanup (`speckit-agent-context-update` & Workspace Hygiene)

1. **Refresh managed agent context (`speckit-agent-context-update`)**:
   - Follow `.agents/skills/speckit-agent-context-update/SKILL.md` and run:
     `.specify/extensions/agent-context/scripts/powershell/update-agent-context.ps1`
   - Inspect `AGENTS.md` (and any files listed in `.specify/extensions/agent-context/agent-context-config.yml`):
     - Verify the `<!-- SPECKIT START --> ... <!-- SPECKIT END -->` block is clean and accurate.
     - Flag or prune any stale, slice-local scratch notes, resolved TODOs, or superseded reminders outside the managed block (preserve permanent project conventions).
2. **Workspace hygiene audit**:
   - Run `git status --short` to inspect untracked, temporary, or stray files (e.g., temporary commit message files, debug logs, ad-hoc test artifacts, `.tmp` files).
   - List any temporary/scratch files found and remove them only after confirming they are not part of the slice deliverables or `specs/`.
   - Verify `.specify/feature.json` accurately reflects the completed slice (note that the next `/slice-kickoff` will overwrite it with the next slice directory).
3. **Conversation context hygiene**:
   - In the final report, recommend running `/compact` (or starting a fresh conversation) before kicking off the next slice so stale implementation details do not pollute the next slice's context window.

---

## Stage 3 — Git & GitHub Wrapup (`speckit-git-validate`, `speckit-git-commit`, `speckit-git-remote`)

1. **Final branch check (`speckit-git-validate`)**:
   - Confirm branch naming and working tree status are clean.
2. **Commit wrapup changes (`speckit-git-commit`)**:
   - If context cleanup produced changes (e.g., updated `AGENTS.md`), follow `.agents/skills/speckit-git-commit/SKILL.md` if auto-commit is enabled, or offer to stage and commit them with a clear conventional message (e.g., `chore(context): wrap up <NNN>-<short-name>`).
3. **GitHub PR & issue wrapup (only when `speckit-git-remote` confirmed a `github.com` remote)**:
   - Check if `gh` CLI is authenticated (`gh auth status`) or GitHub MCP is available.
   - Ask the user for confirmation before performing any remote action, then offer to:
     - Push the feature branch (`git push -u origin <BRANCH_NAME>`).
     - Open a Pull Request (`gh pr create`) summarizing the slice's `spec.md`, convergence verdict, test/gate results, and `Closes #<issue>` references for completed `T###` tasks.
   - If no GitHub remote is configured, skip gracefully and confirm the local branch is ready to merge.

---

## Completion Report

Present a concise wrapup summary containing:
- **Convergence Verdict**: `✅ Converged` (with counts checked) or `⚠ Tasks Appended` (with count & phase number, halting before cleanup)
- **Context Cleanup**: `AGENTS.md` refresh status, temporary files cleaned (or none found), working tree status
- **Git & GitHub Status**: branch name, commit status, GitHub remote / PR / issue status
- **Next Steps**:
  - If `tasks_appended`: Run **`/speckit-implement`**, then re-run **`/slice-wrapup`**.
  - If `converged`: Recommend `/compact` (or a fresh chat), then **`/slice-kickoff`** for the next slice in `docs/06-slice-roadmap.md`.

## Done When

- [ ] Branch and prerequisites validated (`speckit-git-validate`, `check-prerequisites.ps1`)
- [ ] Convergence run completed (`speckit-converge`)
- [ ] If `tasks_appended`: optional GitHub issue sync offered (`speckit-github-taskstoissues`) and user handed back to `/speckit-implement`
- [ ] If `converged`: `AGENTS.md` refreshed (`speckit-agent-context-update`), workspace hygiene audited, commit/PR wrapup handled (`speckit-git-commit`, `speckit-git-remote`), and `/compact` + next slice recommended
