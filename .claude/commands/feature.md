# Feature Planning

Create a new plan to implement the `Feature` using the exact specified markdown `Plan Format`. Follow the `Instructions` to create the plan use the `Relevant Files` to focus on the right files.

## Variables

issue_number: $1
adw_id: $2
issue_json: $3

## Instructions

- IMPORTANT: You're writing a plan to implement a net new feature based on the `Feature` that will add value to the app.
- IMPORTANT: The `Feature` describes the feature that will be implemented but remember we're not implementing a new feature, we're creating the plan that will be used to implement the feature based on the `Plan Format` below.
- IMPORTANT: Create the plan in the `specs/` directory **relative to your current working directory** (i.e. `./specs/`). Do NOT use absolute paths from the project root. If the `./specs/` directory does not exist, create it first.
  - Filename: `issue-{issue_number}-adw-{adw_id}-sdlc_planner-{descriptive-name}.md`
  - Replace `{descriptive-name}` with a short, descriptive name based on the feature (e.g., "add-auth-system", "implement-search", "create-dashboard")
- Use the `Plan Format` below to create the plan.
- Research the codebase to understand existing patterns, architecture, and conventions before planning the feature.
- IMPORTANT: Replace every <placeholder> in the `Plan Format` with the requested value. Add as much detail as needed to implement the feature successfully.
- Use your reasoning model: THINK HARD about the feature requirements, design, and implementation approach.
- Follow existing patterns and conventions in the codebase. Don't reinvent the wheel.
- If you need a new library be sure to report it in the `Notes` section of the `Plan Format`.
  IMPORTANT: If the feature includes UI components or user interactions:
  - Add a task in the `Step by Step Tasks` section to create an executable Playwright E2E test file at `e2e/test_<descriptive_name>.spec.ts`, modeled on `e2e/example.spec.ts`
  - The test MUST be runnable code (real assertions, `page.route()` API mocks, stable `#id`/`[data-*]` selectors), NOT a natural-language description of steps
  - Add E2E test validation (`npx playwright test e2e/test_<descriptive_name>.spec.ts`) to your Validation Commands section
  - IMPORTANT: When you fill out the `Plan Format: Relevant Files` section, add an instruction to read `.claude/commands/test_e2e.md` and `e2e/example.spec.ts` to understand how to write an executable E2E test. List your new `e2e/*.spec.ts` file in the `Plan Format: New Files` section.
  - To be clear, we're not writing the test now — we're creating a task to write it in the `Plan Format` below
- Respect requested files in the `Relevant Files` section.
- Start your research by reading the `README.md` file if it exists

## Relevant Files

Focus on the following files:

<!-- sync:keep -->
- `apps/**` - App related files
- `scripts/**` - Contains helper scripts.
<!-- /sync:keep -->
- `adws/**` - Contains the AI Developer Workflow (ADW) scripts.

- Read `.claude/commands/conditional_docs.md` to check if your task requires additional documentation
- If your task matches any of the conditions listed, include those documentation files in the `Plan Format: Relevant Files` section of your plan

Ignore all other files in the codebase.

## Plan Format

```md
# Feature: <feature name>

## Metadata

issue_number: `{issue_number}`
adw_id: `{adw_id}`
issue_json: `{issue_json}`

## Feature Description

<describe the feature in detail, including its purpose and value to users>

## User Story

As a <type of user>
I want to <action/goal>
So that <benefit/value>

## Problem Statement

<clearly define the specific problem or opportunity this feature addresses>

## Solution Statement

<describe the proposed solution approach and how it solves the problem>

## Relevant Files

Use these files to implement the feature:

<find and list the files that are relevant to the feature describe why they are relevant in bullet points. If there are new files that need to be created to implement the feature, list them in an h3 'New Files' section.>

## Implementation Plan

### Phase 1: Foundation

<describe the foundational work needed before implementing the main feature>

### Phase 2: Core Implementation

<describe the main implementation work for the feature>

### Phase 3: Integration

<describe how the feature will integrate with existing functionality>

## Step by Step Tasks

IMPORTANT: Execute every step in order, top to bottom.

<list step by step tasks as h3 headers plus bullet points. use as many h3 headers as needed to implement the feature. Order matters, start with the foundational shared changes required then move on to the specific implementation. Include creating tests throughout the implementation process.>

<If the feature affects UI, include a task to create an executable Playwright E2E test file at `e2e/test_<descriptive_name>.spec.ts`, modeled on `e2e/example.spec.ts`. It must be runnable test code (real `expect` assertions, `page.route()` mocks for any API calls, stable `#id`/`[data-*]` selectors) that validates the new functionality with the minimal set of interactions. Do NOT write a natural-language list of steps.>

<Your last step should be running the `Validation Commands` to validate the feature works correctly with zero regressions.>

## Testing Strategy

### Manual Testing

<describe manual testing steps in app>

### Edge Cases

<list edge cases that need to be tested>

## Acceptance Criteria

<list specific, measurable criteria that must be met for the feature to be considered complete>

## Validation Commands

Execute every command to validate the feature works correctly with zero regressions.

<list commands you'll use to validate with 100% confidence the feature is implemented correctly with zero regressions. every command must execute without errors so be specific about what you want to run to validate the feature works as expected.>

Run linting to check for code issues

<If you created an E2E test, include the following validation step: run `npx playwright test e2e/test_<descriptive_name>.spec.ts` and confirm it passes. (Read `.claude/commands/test_e2e.md` for how the full E2E suite is run.)>

## Notes

<optionally list any additional notes, future considerations, or context that are relevant to the feature that will be helpful to the developer>
```

## Feature

Extract the feature details from the `issue_json` variable (parse the JSON and use the title and body fields).

## Report

- IMPORTANT: Return exclusively the **relative** path to the plan file created (e.g. `specs/issue-46-adw-abc123-sdlc_planner-my-feature.md`) and nothing else. Do NOT return an absolute path.
