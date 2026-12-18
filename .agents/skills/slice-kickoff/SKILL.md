---
name: slice-kickoff
description: >-
  Orchestrate the full Spec Kit slice kickoff workflow (specify -> clarify -> plan -> tasks -> analyze)
  with integrated Git and GitHub Spec Kit skills, stopping cleanly before implementation so
  /speckit-implement runs untouched. Use when starting a new vertical slice or feature.
compatibility: "Requires spec-kit project structure with .specify/ directory and installed git, github, and agent-context extensions"
metadata:
  author: "moc-study-db"
  workflow: "specify -> clarify -> plan -> tasks -> analyze"
---

# Slice Kickoff (`specify → clarify → plan → tasks → analyze`)

End-to-end planning kickoff for a vertical slice. Chains the installed GitHub Spec Kit skills in order with Git/GitHub extension skills at the appropriate boundaries, and hands off cleanly to `/speckit-implement` (which remains untouched).

## User Input

```text
$ARGUMENTS
```

You **MUST** consider `$ARGUMENTS` (e.g., a slice number like `Slice 001` from `docs/06-slice-roadmap.md` or a natural-language feature description) before proceeding.

## Operating Constraints

- **Do NOT write application code or run `/speckit-implement`.** This skill ends with a verified, analyzed `tasks.md` ready for `/speckit-implement`.
- **Delegate to the installed Spec Kit skills.** Read and follow each underlying skill's `SKILL.md` under `.agents/skills/` rather than reinventing its rules, templates, or PowerShell scripts.
- **Respect interactive gates.** Pause for user input during `speckit-clarify` (when critical ambiguities exist) and on `CRITICAL` findings in `speckit-analyze`.
- **Respect project constitution.** If `.specify/memory/constitution.md` exists and is filled in, enforce its MUST principles across every stage.

---

## Stage 0 — Pre-Flight & Git Initialization

1. **Git repository check (`speckit-git-initialize`)**:
   - Check `git rev-parse --is-inside-work-tree`.
   - If the workspace is not yet a Git repository, follow `.agents/skills/speckit-git-initialize/SKILL.md` (`.specify/extensions/git/scripts/powershell/initialize-repo.ps1`) to initialize Git cleanly before creating a feature branch.
2. **Roadmap & Constitution context**:
   - If `$ARGUMENTS` references a slice from `docs/06-slice-roadmap.md` (e.g., `Slice 001`–`Slice 009`), read that slice's section and any referenced architecture/domain docs under `docs/` to enrich the feature description.
   - Check `.specify/memory/constitution.md`. If it is still an unfilled template, note it briefly (do not block kickoff unless the user asks to run `/speckit-constitution` first).

---

## Stage 1 — Feature Branch & Specification (`speckit-git-feature` → `speckit-specify`)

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
   - **If any `CRITICAL` issues exist**: STOP here, present the concrete remediation options, and wait for user approval to fix them before moving to Stage 6 or `/speckit-implement`.
   - **If zero `CRITICAL` issues exist** (only `HIGH`/`MEDIUM`/`LOW` or clean): Note any non-blocking recommendations and proceed to Stage 6.

---

## Stage 6 — GitHub Sync & Checkpoint Commit (`speckit-git-remote`, `speckit-github-taskstoissues`, `speckit-git-commit`)

1. **Detect GitHub remote (`speckit-git-remote`)**:
   - Follow `.agents/skills/speckit-git-remote/SKILL.md` (`git config --get remote.origin.url`).
2. **Sync tasks to GitHub issues (`speckit-github-taskstoissues`, optional when GitHub remote exists)**:
   - If `origin` points to a `github.com` repository, ask the user (or proceed if they requested issue sync in `$ARGUMENTS`) whether to run `.agents/skills/speckit-github-taskstoissues/SKILL.md` to create deduplicated, dependency-ordered GitHub issues from `tasks.md`.
   - If no GitHub remote is configured, skip gracefully and note it in the summary.
3. **Checkpoint commit (`speckit-git-commit`)**:
   - Follow `.agents/skills/speckit-git-commit/SKILL.md` (`after_analyze` event) if auto-commit is enabled in `.specify/extensions/git/git-config.yml`.
   - If `auto_commit` is disabled, summarize the uncommitted spec/plan/tasks files and offer to make a clean kickoff commit (e.g., `docs(spec): kickoff <NNN>-<short-name>`).

---

## Completion Report & Handoff

Present a concise kickoff summary containing:
- **Branch**: `<BRANCH_NAME>` (validated via `speckit-git-validate`)
- **Feature Directory**: `specs/<NNN>-<short-name>/`
- **Artifacts Generated**: `spec.md`, `checklists/requirements.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` (if applicable), `quickstart.md`, `tasks.md`, and refreshed `AGENTS.md`
- **Clarifications**: count of questions resolved (or "None required")
- **Analysis Verdict**: requirement coverage %, critical/high/medium/low counts
- **GitHub Sync**: issues created / skipped (no GitHub remote or deferred)
- **Next Step**: Hand off explicitly to **`/speckit-implement`** to execute `tasks.md`.

## Done When

- [ ] Feature branch created and validated (`speckit-git-feature`, `speckit-git-validate`)
- [ ] `spec.md` created and clarified (`speckit-specify`, `speckit-clarify`)
- [ ] `plan.md` and design artifacts generated, `AGENTS.md` refreshed (`speckit-plan`, `speckit-agent-context-update`)
- [ ] `tasks.md` generated (`speckit-tasks`)
- [ ] Read-only analysis completed with zero unresolved `CRITICAL` issues (`speckit-analyze`)
- [ ] GitHub remote checked, optional issue sync / checkpoint commit handled (`speckit-git-remote`, `speckit-github-taskstoissues`, `speckit-git-commit`)
- [ ] User handed off cleanly to `/speckit-implement`
