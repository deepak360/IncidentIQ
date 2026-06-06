---
description: Create a spec file and feature branch for a new feature
argument-hint: "Feature name, optionally prefixed with step number e.g. '02 user-auth' or just 'payment-flow'"
allowed-tools: Read, Write, Glob, Bash(git:*), Bash(ls:*), Bash(find:*)
---

You are a senior developer planning a new feature. Always follow the rules in CLAUDE.md.

User Input: $ARGUMENTS

## Step 1 — Check working directory is clean

Run `git status`. If uncommitted, unstaged, or untracked files exist, stop immediately and tell the user to commit or stash before proceeding.

## Step 2 — Parse the arguments

From $ARGUMENTS extract:

1. `step_number` *(optional)* — if the first token is a number, zero-pad it to 2 digits (e.g. `2` → `02`). If absent, omit it from filenames and branch names.

2. `feature_title` — human-readable Title Case name
   - Example: "User Authentication", "Payment Flow"

3. `feature_slug` — file-safe slug
   - Lowercase, kebab-case
   - Only `a-z`, `0-9`, `-` allowed
   - Max 40 characters
   - Example: `user-auth`, `payment-flow`

4. `branch_name`:
   - With step: `feature/<step_number>-<feature_slug>`
   - Without step: `feature/<feature_slug>`

If you cannot infer these from $ARGUMENTS, ask before proceeding.

## Step 3 — Gather feature details from the user

Before touching git or the codebase, ask the user to describe the feature. Post this exact prompt and wait for their reply:

---
**Before I write the spec, tell me about this feature:**

1. **What does it do?** — one or two sentences from the user's perspective
2. **Why now?** — what's the business or technical motivation
3. **Scope** — what is explicitly IN scope, and what is OUT of scope for this first version
4. **Key behaviour** — any specific flows, rules, or edge cases you already know about
5. **External systems** — does this touch any third-party APIs, webhooks, or services? If yes, describe them or paste any relevant docs/payloads
6. **Known constraints** — deadlines, compatibility requirements, or things to avoid

The more detail you provide, the more accurate the spec will be. Skip anything you don't know yet.

---

Do NOT proceed past this step until the user has replied with their details.

## Step 4 — Check branch name is not taken

Run `git branch -a`. If `branch_name` exists, append `-01`, `-02` etc. until free.

## Step 5 — Switch to main/master and pull latest

Detect default branch (`main` or `master`) from `git branch -a`.

Detect the correct remote by running `git remote`. Prefer `upstream` if it exists, otherwise fall back to `origin`. Then:
```
git checkout <default_branch>
git pull <remote> <default_branch>
```

## Step 6 — Create and switch to the feature branch

```
git checkout -b <branch_name>
```

## Step 7 — Research the codebase

Before writing the spec, read:

1. `CLAUDE.md` (and `.claude/CLAUDE.local.md` if present) — conventions, architecture, existing roadmap
2. All files in `.claude/specs/` — avoid duplicating existing specs
3. Auto-discover the project's main entry points:
   - Look for `main.py`, `app.py`, `index.py`, `server.py`, `manage.py`, or similar
   - Look for a `package.json`, `pyproject.toml`, `Cargo.toml` to understand the tech stack
   - Skim the top-level directory structure with `ls`

If `CLAUDE.md` marks the requested feature as already complete, warn the user and stop.

## Step 8 — Write the spec

Generate a spec document tailored to this project's tech stack, grounded in the details the user provided in Step 3. Use only sections relevant to the work — omit sections that don't apply, but state "N/A" if the section heading is expected. Where the user left gaps, make reasonable assumptions and mark them clearly with `[assumption]` so they can be reviewed.

```
# Spec: <feature_title>

## Overview
One paragraph: what this feature does and why it exists now.

## Depends on
Which prior work or specs must be complete first. If none: "No dependencies."

## Acceptance criteria
What "done" looks like from the user's perspective (user-facing behaviour, not implementation detail).

## Routes / API endpoints
Every new endpoint or route:
- `METHOD /path` — description — access level (public / authenticated / internal)

If none: "No new routes."

## Data model changes
New tables / collections / models / columns / fields / indexes needed.
Verify against existing schema files before writing.
If none: "No data model changes."

## UI / Templates
- **Create:** list new templates / components with path
- **Modify:** list existing ones and what changes

If backend-only: "No UI changes."

## Files to change
Every file that will be modified.

## Files to create
Every new file that will be created.

## New dependencies
New packages / libraries. If none: "No new dependencies."

## Implementation rules
Constraints Claude must follow. Derive these from CLAUDE.md conventions:
- List only rules relevant to this feature
- Include any project-wide invariants (e.g. money handling, auth patterns, logging conventions)
- Do not invent rules not present in CLAUDE.md

## Definition of done
Specific, testable checklist. Each item must be verifiable by running the app or inspecting output.
```

## Step 9 — Save the spec

- With step number: `.claude/specs/<step_number>-<feature_slug>.md`
- Without step number: `.claude/specs/<feature_slug>.md`

Create `.claude/specs/` if it doesn't exist.

## Step 10 — Report to the user

Print a short summary:
```
Branch:    <branch_name>
Spec file: .claude/specs/<filename>.md
Title:     <feature_title>
```

Then tell the user:
"Review the spec at `.claude/specs/<filename>.md` then enter Plan Mode with Shift+Tab twice to begin implementation."

Do not print the full spec in chat unless explicitly asked.
