---
name: build-validated-diagrams
description: Create or revise technical diagrams, architecture maps, process flows, MLOps pipelines, and code-generated visuals (SVG, Mermaid, PlantUML, Graphviz, or draw.io) using a canonical constraint ledger, at most three approval gates, controlled regeneration, and rendered-output QA. Use when a diagram has multiple components or connections, iterative visual feedback, strict layout or style requirements, or must be delivered without repeated pixel-level micromanagement.
---

# Build validated diagrams

Produce diagrams from a durable specification instead of relying on chat memory or accumulating
coordinate patches. Keep the workflow tool-agnostic and use the diagram format and renderer that
fit the user's environment.

## Non-negotiable rules

- Treat the constraint ledger as the source of truth. Read it before every edit, handoff, or regeneration.
- Separate user requirements, source facts, and agent assumptions. Never invent a component, label, or relationship without marking it as an assumption or proposal.
- Assign one owner to the canonical ledger and artifact. Other agents may research or review, but must not edit those canonical versions concurrently.
- Ask only at an approval gate or an exact stop condition. Resolve cosmetic choices with consistent defaults and record them as assumptions.
- Never report completion from source or syntax inspection alone. Inspect the rendered artifact at its target size.
- Preserve every non-superseded frozen constraint across edits and regenerations.

Use [references/constraint-ledger.md](references/constraint-ledger.md) to initialize or reconstruct the ledger. Use [references/review-packets.md](references/review-packets.md) for approvals and final delivery.

## Select an operating mode

- **Guided** (default): pause at the three gates below. Do not request approval between gates.
- **Autonomous**: when the user asks to proceed autonomously, run the gates internally and pause only on an exact stop condition. Report gate decisions at the end.
- **Repair**: for an existing artifact, reconstruct its current contract, classify the requested change, and reopen only the gates invalidated by that change.

Record the selected mode in the ledger. If the user does not choose, use Guided for new diagrams and Repair for existing artifacts.

## Initialize the contract

1. Read the supplied sources and existing artifact, if any.
2. Record purpose, audience, output format, dimensions, required and excluded content, nodes, relationships, labels, hard constraints, preferences, and assumptions.
3. Identify the canonical editable source, target export, owner, renderer, and verification method.
4. Convert vague requests into observable checks where possible. Prefer `horizontal (constant y)` and `vertical (constant x)` over ambiguous geometry terms.
5. Ask no more than five questions, and only when an unanswered decision would change semantics, topology, canvas geometry, or the global visual system.

For a short one-turn task, keep the ledger in the response. For multi-turn work or handoffs, write it beside the canonical source when file creation is authorized.

## Gate 1 — Semantic contract

Approve or internally freeze:

- purpose and audience;
- required and excluded content;
- node names, relationships, directions, and edge labels;
- source material and declared assumptions;
- output format, dimensions, aspect ratio, and hard constraints.

Do not start detailed layout before Gate 1 is approved or internally frozen.

## Gate 2 — Structure

Produce a low-cost wireframe or structural representation. Approve or internally freeze:

- hierarchy, grouping, and reading order;
- topology and relative placement;
- major whitespace allocation and information density;
- connector lanes and expected crossings.

Do not spend time on polish before Gate 2 is approved or internally frozen.

## Gate 3 — Rendered visual candidate

Render a candidate at the target aspect ratio. Approve or internally freeze:

- palette and contrast;
- typography and wrapping;
- icons, borders, arrows, and line treatment;
- spacing rhythm, emphasis, and overall density.

After Gate 3, limit work to export, local repairs required by frozen constraints, and QA unless a later request invalidates a gate.

At a Guided gate, show only the artifact and ledger versions, preview, delta from the previous approved version, decisions frozen by approval, unresolved blockers, and one approval request. Corrections keep the same gate open.

## Classify changes and invalidate only what changed

Process changes in this order: `semantic -> topology -> layout -> wording -> style -> export`.

- Semantic scope change: reopen Gates 1–3.
- Topology or global layout change: reopen Gates 2–3.
- Global visual-system change: reopen Gate 3.
- Local wording, connector, alignment, or export repair: keep gates closed and rerun affected QA.

When a major change supersedes an earlier approval, state the superseded constraint and update the ledger before editing.

## Patch or regenerate deliberately

Patch the canonical source when the correction is local and does not alter frozen global constraints.

Regenerate or globally reflow only when semantic scope, topology, canvas geometry, or the visual system changes globally; the current source cannot support a safe local repair; or the artifact is corrupt or not reproducibly editable.

Before regeneration:

1. preserve the last approved candidate;
2. snapshot the ledger and identify invalidated gates;
3. carry every non-superseded frozen constraint into the new source or prompt;
4. record the expected blast radius.

After regeneration, rerun all QA. If the same frozen hard constraint fails twice with the same method, stop before a third attempt and propose a controlled method change.

## Rendered-output QA

Inspect the actual render at 100% and fit-to-screen. Verify:

- every required item exists and excluded content is absent;
- node labels, relationships, arrow directions, endpoints, edge labels, and legends are semantically correct;
- no element overlaps, clips, crops, occludes, or escapes the safe area;
- reading order, hierarchy, grouping, alignment, spacing, connector lanes, and crossings are coherent;
- text is readable at target size and wrapping, Korean, and special glyphs render correctly;
- contrast, color use, typography, icons, borders, and line weights are consistent;
- canvas size, aspect ratio, background, file format, and embedded assets are correct;
- the exported file opens successfully;
- every frozen hard constraint has a recorded pass result.

Syntax or XML validity is necessary but never sufficient. If the artifact cannot be rendered and visually inspected, report validation as unavailable and do not claim completion.

## Exact stop conditions

Stop and request direction when:

- a Guided approval gate is reached without approval or waiver;
- hard constraints conflict;
- a missing decision would change semantics, topology, canvas geometry, or the global visual system;
- required source material or an asset is missing or its permitted use is uncertain;
- the ledger or canonical artifact version is stale, ambiguous, or concurrently edited;
- the output cannot be rendered and visually inspected;
- the same frozen hard constraint fails twice with the same method;
- continuing requires unauthorized scope expansion, external side effects, or destructive action.

Do not stop for a non-blocking cosmetic choice. Record a reasonable assumption and expose it at the next gate or final report.

Finish only when all unwaived gates are approved or internally frozen, no hard constraint remains open, rendered QA passes, the final export opens, and the delivered artifact and ledger versions match.
