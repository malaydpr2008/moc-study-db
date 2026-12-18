---
name: slice-kickoff
description: >-
  Orchestrate the full Spec Kit slice kickoff workflow (specify -> clarify -> plan -> tasks -> analyze)
  with automatic Git and GitHub hygiene (branch creation, conventional commits, remote push,
  deduplicated GitHub issues, and Draft PR), stopping cleanly before implementation so
  /speckit-implement runs untouched. Use when starting a new vertical slice or feature.
compatibility: "Requires spec-kit project structure with .specify/ directory, installed git/github/agent-context extensions, and gh CLI (or GitHub MCP)"
metadata:
  author: "moc-study-db"
  workflow: "specify -> clarify -> plan -> tasks -> analyze -> github-hygiene"
---

# Slice Kickoff (`specify → clarify → plan → tasks → analyze → GitHub hygiene`)

End-to-end planning kickoff for a vertical slice. Chains the installed GitHub Spec Kit skills in order, automatically maintains Git & GitHub hygiene (feature branch, conventional commit, remote push, deduplicated GitHub issues, and Draft PR), and hands off cleanly to `/speckit-implement` (which remains untouched).

## User Input

```text
$ARGUMENTS
```

You **MUST** consider `$ARGUMENTS` (e.g., a slice number like `Slice 001` from `docs/06-slice-roadmap.md` or a natural-language feature description) before proceeding.

## Operating Constraints

- **Do NOT write application code or run `/speckit-implement`.** This skill ends with a verified, analyzed `tasks.md`, synced GitHub issues, and a Draft PR ready for `/speckit-implement`.
- **Delegate to the installed Spec Kit skills.** Read and follow each underlying skill's `SKILL.md` under `.agents/skills/` rather than reinventing its rules, templates, or PowerShell scripts.
- **GitHub hygiene runs automatically** (branch creation, conventional commit, branch push, deduplicated issue sync, and Draft PR creation) whenever `speckit-git-remote` confirms a `github.com` remote—unless the user explicitly passes `--no-github` or `--local-only` in `$ARGUMENTS`.
- **GitHub tool resolution**: For `speckit-github-taskstoissues` and PR/label operations, use GitHub MCP tools if connected; otherwise use the authenticated `gh` CLI (`gh issue list`, `gh issue create`, `gh label create`, `gh pr create`) while preserving the exact deduplication (`\bT\d{3,}\b`) and canonical title (`T001: <description>`) rules of `speckit-github-taskstoissues`.
- **Respect interactive gates.** Pause for user input during `speckit-clarify` (when critical ambiguities exist) and on `CRITICAL` findings in `speckit-analyze`.
- **Respect project constitution.** Enforce `.specify/memory/constitution.md` MUST principles across every stage.

---

## Stage 0 — Pre-Flight & Git/GitHub Repo Hygiene (`speckit-git-initialize`, `speckit-git-remote`)

1. **Git repository check (`speckit-git-initialize`)**:
   - Check `git rev-parse --is-inside-work-tree`.
   - If the workspace is not yet a Git repository, follow `.agents/skills/speckit-git-initialize/SKILL.md` to initialize Git cleanly.
2. **Base branch hygiene**:
   - Check `git status --short`. If there are unrelated uncommitted changes, warn the user before branching.
   - If `origin` exists, run `git fetch origin` and ensure the base branch (`main`) is up to date (`git status -sb`) before cutting a new feature branch.
3. **Detect GitHub remote (`speckit-git-remote`)**:
   - Follow `.agents/skills/speckit-git-remote/SKILL.md` (`git config --get remote.origin.url`).
   - Record `OWNER/REPO` and whether `origin` points to `github.com`.
4. **Roadmap & Constitution context**:
   - If `$ARGUMENTS` references a slice from `docs/06-slice-roadmap.md` (e.g., `Slice 001`–`Slice 009`), read that slice's section and relevant architecture/domain docs under `docs/` to enrich the feature description.
   - Load `.specify/memory/constitution.md`.

---

## Stage 1 — Feature Branch & Specification (`speckit-git-feature` → `speckit-specify` → `speckit-git-validate`)

1. **Create & switch to feature branch (`speckit-git-feature`)**:
   - Follow `.agents/skills/speckit-git-feature/SKILL.md` (the `before_specify` mandatory hook in `.specify/extensions.yml`).
   - Run `.specify/extensions/git/scripts/powershell/create-new-feature-branch.ps1 -Json -ShortName "<short-name>" "<feature description>"` once to create and check out the numbered branch (e.g., `001-foundation-taxonomy-core`).
   - Capture `BRANCH_NAME` and `FEATURE_NUM` from the JSON output.
2. **Generate & validate specification (`speckit-specify`)**:
   - Follow `.agents/skills/speckit-specify/SKILL.md` in full:
     - Create `specs/<NNN>-<short-name>/spec.md` from the active `spec-template` and persist `{"feature_directory": "specs/<NNN>-<short-name>"}` to `.specify/feature.json`.
     - Populate user scenarios, testable functional requirements, technology-agnostic success criteria, key entities, and assumptions.
     - Generate and validate `specs/<NNN>-<short-name>/checklists/requirements.md`.
   - Resolve any `[NEEDS CLARIFICATION]` markers if present before moving on.
3. **Validate branch/spec alignment (`speckit-git-validate`)**:
   - Follow `.agents/skills/speckit-git-validate/SKILL.md` to confirm the active branch matches the feature numbering pattern and its `specs/` directory exists.

---

## Stage 2 — Clarification (`speckit-clarify`)

1. Follow `.agents/skills/speckit-clarify/SKILL.md` in full:
   - Run `.specify/scripts/powershell/check-prerequisites.ps1 -Json -PathsOnly`.
   - Perform the structured ambiguity & coverage scan across the spec.
   - If critical ambiguities exist, ask up to **5 targeted questions, one at a time**, with a clear recommended option for each. Wait for the user's answers and incrementally integrate each accepted answer into `spec.md`.
   - Re-validate `checklists/requirements.md` after updating `spec.md`.
   - If no critical ambiguities are found, report `"No critical ambiguities detected worth formal clarification."` and proceed directly to Stage 3.

---

## Stage 3 — Implementation Plan & Context Sync (`speckit-plan` → `speckit-agent-context-update`)

1. **Generate design & plan artifacts (`speckit-plan`)**:
   - Follow `.agents/skills/speckit-plan/SKILL.md` in full:
     - Run `.specify/scripts/powershell/setup-plan.ps1 -Json`.
     - Fill `plan.md` (Technical Context, Constitution Check, Architecture).
     - Phase 0: generate `research.md` resolving all technical unknowns.
     - Phase 1: generate `data-model.md`, `contracts/` (when external interfaces exist), and `quickstart.md`.
     - Re-evaluate Constitution Check post-design.
2. **Refresh coding agent context (`speckit-agent-context-update`)**:
   - Follow `.agents/skills/speckit-agent-context-update/SKILL.md` and run:
     `.specify/extensions/agent-context/scripts/powershell/update-agent-context.ps1`
   - Confirm `AGENTS.md` (the default `agy` context file) points at the new slice's `plan.md`.

---

## Stage 4 — Task Breakdown (`speckit-tasks`)

1. Follow `.agents/skills/speckit-tasks/SKILL.md` in full:
   - Run `.specify/scripts/powershell/setup-tasks.ps1 -Json`.
   - Generate `tasks.md` organized by phase (Setup → Foundational → User Stories in priority order → Polish).
   - Enforce the strict checklist format `- [ ] T### [P?] [US#?] Description with exact file path` for every task.
   - Quote data-model constraints verbatim where applicable.

---

## Stage 5 — Cross-Artifact Analysis (`speckit-analyze`)

1. Follow `.agents/skills/speckit-analyze/SKILL.md` in full (**strictly read-only**):
   - Run `.specify/scripts/powershell/check-prerequisites.ps1 -Json -RequireSpec -RequireTasks -IncludeTasks`.
   - Run all detection passes (Duplication, Ambiguity, Underspecification, Constitution Alignment, Coverage Gaps, Inconsistency).
   - Output the compact **Specification Analysis Report** (Findings table, Coverage Summary, Metrics).
2. **Kickoff Quality Gate**:
   - **If any `CRITICAL` issues exist**: STOP here, present concrete remediation options, and wait for user approval to fix them before moving to Stage 6 or `/speckit-implement`.
   - **If zero `CRITICAL` issues exist** (only `HIGH`/`MEDIUM`/`LOW` or clean): Note any non-blocking recommendations and proceed automatically to Stage 6.

---

## Stage 6 — Automatic GitHub Hygiene (`speckit-git-validate`, `speckit-git-commit`, `speckit-git-remote`, `speckit-github-taskstoissues`, `gh`)

Run these steps automatically (skip remote GitHub actions gracefully if no `github.com` remote is configured, `gh` is unauthenticated, or `--local-only` / `--no-github` was specified):

1. **Validate branch (`speckit-git-validate`)**:
   - Confirm we are on `<BRANCH_NAME>` and its `specs/<NNN>-<short-name>/` directory is intact.
2. **Automatic kickoff commit (`speckit-git-commit`)**:
   - Stage kickoff artifacts (`specs/<NNN>-<short-name>/`, `.specify/feature.json`, `AGENTS.md`).
   - Commit with a Conventional Commit message (respecting `commit_style: conventional` in `.specify/extensions/git/git-config.yml`), e.g.:
     `docs(spec): kickoff <NNN>-<short-name>`
3. **Push feature branch**:
   - Run `git push -u origin <BRANCH_NAME>` so the remote tracks the slice from the start.
4. **Automatic GitHub issue sync (`speckit-github-taskstoissues`)**:
   - Confirm remote is `github.com` via `speckit-git-remote` (NEVER create issues in a repo that does not match `origin`).
   - Ensure slice label `slice-<NNN>` exists (`gh label create "slice-<NNN>" --force ...`).
   - Follow `.agents/skills/speckit-github-taskstoissues/SKILL.md`:
     - Fetch all existing open & closed issues and match `\bT\d{3,}\b` in titles to deduplicate.
     - For each uncreated task in `tasks.md`, create an issue with canonical title `T###: <description>`, label `slice-<NNN>`, and body referencing `specs/<NNN>-<short-name>/tasks.md`, phase, and user story (if any).
     - Use GitHub MCP if connected; otherwise use `gh issue list --state all --limit 1000 --json number,title` and `gh issue create`.
5. **Automatic Draft PR creation**:
   - Check if a PR already exists for `<BRANCH_NAME>` (`gh pr view` or `gh pr list --head <BRANCH_NAME>`).
   - If none exists, create a **Draft PR** targeting `main` (`gh pr create --draft --base main --head <BRANCH_NAME>`) with:
     - Title: `feat(slice-<NNN>): <short human title>`
     - Label: `slice-<NNN>`
     - Body: link to `specs/<NNN>-<short-name>/spec.md`, `plan.md`, `tasks.md`, task count summary, analysis verdict, and a checklist/reference of linked task issues.

---

## Completion Report & Handoff

Present a concise kickoff summary containing:
- **Branch**: `<BRANCH_NAME>` (pushed to `origin/<BRANCH_NAME>`, validated via `speckit-git-validate`)
- **Feature Directory**: `specs/<NNN>-<short-name>/`
- **Artifacts Generated**: `spec.md`, `checklists/requirements.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` (if applicable), `quickstart.md`, `tasks.md`, and refreshed `AGENTS.md`
- **Clarifications**: count of questions resolved (or "None required")
- **Analysis Verdict**: requirement coverage %, critical/high/medium/low counts
- **GitHub Hygiene**:
  - Kickoff commit hash
  - GitHub issues created / deduplicated (count + slice label `slice-<NNN>`)
  - Draft PR URL
- **Next Step**: Hand off explicitly to **`/speckit-implement`** to execute `tasks.md`.

## Done When

- [ ] Base branch checked and GitHub remote detected (`speckit-git-initialize`, `speckit-git-remote`)
- [ ] Feature branch created and validated (`speckit-git-feature`, `speckit-git-validate`)
- [ ] `spec.md` created and clarified (`speckit-specify`, `speckit-clarify`)
- [ ] `plan.md` and design artifacts generated, `AGENTS.md` refreshed (`speckit-plan`, `speckit-agent-context-update`)
- [ ] `tasks.md` generated (`speckit-tasks`)
- [ ] Read-only analysis completed with zero unresolved `CRITICAL` issues (`speckit-analyze`)
- [ ] Kickoff artifacts committed, branch pushed, GitHub issues synced (`speckit-github-taskstoissues`), and Draft PR created
- [ ] User handed off cleanly to `/speckit-implement`
