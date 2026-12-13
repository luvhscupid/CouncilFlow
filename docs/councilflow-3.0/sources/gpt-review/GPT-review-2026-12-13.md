My verdict: I agree with the direction of CouncilFlow 3.0, but I would not authorize implementation of this plan exactly as written.

I think this is a genuinely good architectural direction. More importantly, it addresses a problem that has been developing throughout CouncilFlow 2.x: the machinery intended to make the workflow more reliable has gradually become a significant part of the work itself.

However, I found several architectural issues that I would resolve before M1.

I reviewed the combined plan, all 10 main documents, the original Grok and Gemini proposals, and the repository’s project contracts and relevant 2.x implementation.

Direction approvedArchitecture needs correctionsNot ready for implementation

The reviewed plan is on docs/councilflow-3.0-plan, at commit 94e0e87. Its stated 2.x baseline is main @ e0c142f.

1. What I strongly agree with

These are decisions I would preserve.

A. The boring core philosophy

This is probably the most important improvement.

2.x accumulated:

* 21 hardcoded capabilities.
* 20 generated agent files.
* 5,511 lines of Python across its plugin scripts and hooks.
* Mandatory infrastructure dependencies.
* Increasingly complicated verification machinery.

3.0 proposes moving domain intelligence into skills and keeping the core responsible for workflow integrity.

That separation is correct.

I particularly like this principle:

The council is boring. The skills plugged into it are not.

I would make that a permanent architectural principle.

B. Keep the four roles

Lead, Planner, Worker and Verifier should remain the canonical workflow responsibilities.

I agree with:

* Lead owns communication with the Owner.
* Planner is optional based on task complexity.
* Worker gets a fresh context per attempt.
* Verifier independently judges the result.
* No nested subagent requirement.

I would not introduce more mandatory roles.

C. Portable core + thin adapters

This is better than trying to create one universal plugin.

CouncilFlow Core

State machine · Evidence · Criteria · Verification · Checkpoints

Claude

Adapter

Codex

Adapter

Others

Adapters

User-owned ecosystem

Skills · MCPs · Models · Tools · Custom role implementations

This also respects the idea of building multi-host compatibility from the beginning without pretending every host is already supported.

D. Headroom becomes optional

Agreed.

Headroom, Ponytail, Codebase Memory and other tools should contribute value without becoming mandatory infrastructure.

The plan correctly distinguishes between:

* A tool being installed.
* A tool being available.
* A tool actually improving the result.

Those are three different things.

E. Sequential execution before parallel execution

Also agreed.

I would rather have one reliable Worker completing a large task through several verified slices than introduce a Worker Fleet before we have evidence that parallelism improves acceptance probability and cost.

M7 and M8 are sensible places for those experiments.

2. The problems I would fix before implementation

These are not cosmetic documentation suggestions. Some affect the integrity of the entire system.

P0 · Must resolve

Problem 1: The scope gate loses an important 2.x guarantee

This is my biggest technical concern.

In 2.x, the workflow records the repository’s initial state through start-snapshot.json.

That matters because a repository might already contain:

* Uncommitted modifications.
* Untracked files.
* Staged changes.
* Work from another session.

The 3.0 plan proposes simplifying the scope gate to:

writes versus actual Git diff and untracked files.

But the new specification doesn’t define an equivalent initial repository snapshot.

Consider:

Repository before CouncilFlow starts:
src/api.py          modified
src/auth.py         clean
          |
          v
CouncilFlow starts
          |
          v
Worker modifies:
src/auth.py

How does CouncilFlow distinguish the Worker’s modification from the pre-existing modification?

Without a recorded starting state, it cannot reliably attribute the changes.

My recommendation:

Keep a minimal starting-tree snapshot.

Record:

* HEAD commit.
* Tracked-file modifications.
* Untracked files.
* Relevant file hashes.

Compare against that snapshot at verification.

Don’t restore every complicated 2.x edge case, but don’t remove the underlying guarantee either.

This is a case where simplification must preserve the property, not merely remove the code.

Problem 2: Command meaningfulness isn’t sufficiently enforced

The plan correctly says:

cf check passing does not mean the task is verified.

An independent Verifier must still PASS.

I agree completely.

However, look at 05-spec.md, invariant 4.

It requires:

* Valid report.
* Clean scope.
* Passing command criteria.
* Valid independent PASS verdict.
* Required skills acknowledged.
* Evidence keys present.

The verdict schema also contains:

{
  "command_meaningfulness": [
    {
      "id": "AC1",
      "ok": true,
      "note": "..."
    }
  ]
}

But the completion invariant doesn’t explicitly require every command criterion to have a meaningfulness assessment.

That leaves an opening.

My recommendation:

Require the Verifier to independently assess every command-based criterion.

The completion gate must reject:

* Missing assessments.
* Duplicate or unknown criterion IDs.
* Unsubstantiated PASS assessments.
* Explicitly meaningless commands.

Keep the separate cf check and Verifier verdict.

Do not make the Verifier’s narrative alone sufficient.

This is particularly important given the command-only verification problems you’ve previously encountered in 2.x.

Problem 3: Skill delivery is not skill enforcement

This is a conceptual distinction the plan recognizes but doesn’t completely resolve.

The proposed mechanism is:

skills-profile.json
        |
        v
skills-snapshot.json
        |
        v
packet-aN.json
        |
        v
Worker receives skills
        |
        v
Worker reports skills_read
        |
        v
Verifier evaluates evidence

This is good.

But skills_read is self-reported.

An agent can claim it read a skill without actually following its methodology.

The plan admits this limitation, which I appreciate.

However, I would make the product terminology more precise.

There are three different guarantees:

Guarantee	Can CouncilFlow enforce it?
Selected skill is delivered	Yes, structurally
Required skill is acknowledged	Yes, structurally, but acknowledgement is self-reported
Skill methodology is followed	Only through observable evidence and independent evaluation

For example, a browser-verification skill could require a screenshot artifact. CouncilFlow can check that the artifact exists and let the Verifier inspect it.

That is stronger than asking the Worker whether it followed the skill.

My recommendation: Make skills automatically delivered, and make their declared evidence requirements enforceable. Never advertise self-reported acknowledgement as proof of application.

Problem 4: The extension architecture is underspecified

This is where the plan doesn’t fully capture your previous architectural decisions.

You previously chose:

* Shared orchestration ownership.
* Hybrid role replacement.
* Hybrid compatibility boundaries.
* Open core control.
* Multi-host ecosystem.

The proposal handles multi-host compatibility and external skills reasonably well.

But it doesn’t adequately define replaceable role implementations.

I would distinguish:

Canonical role contracts

Lead, Planner, Worker and Verifier remain the standard responsibilities.

Replaceable implementations

Users and community developers can provide alternative implementations of those responsibilities.

For example:

Canonical Worker contract
       |
       +---- Standard Worker
       |
       +---- TDD Worker
       |
       +---- Frontend Worker
       |
       +---- Custom Worker

The workflow maintains the canonical evidence and authority requirements.

A replacement implementation can change how the work is performed, but cannot silently acquire the authority to approve itself.

I would also introduce explicit extension trust modes and a versioned compatibility contract.

The current councilflow.json sidecar is a useful beginning, but roles, categories, dependencies, evidence keys and conflicts aren’t a complete compatibility or trust model.

This should be resolved before M4.

P1 · Important design corrections

Problem 5: Pause/resume needs a more precise recovery contract

I like the feature, but the specification leaves questions unanswered.

Suppose:

Worker starts
    |
    v
Changes 3 files
    |
    v
MCP crashes
    |
    v
CouncilFlow PAUSED
    |
    v
Owner fixes MCP
    |
    v
RESUME

What happens to those three partially modified files?

Does the same Worker continue?

Does a fresh Worker receive the existing state?

Does the attempt number change?

How do we prevent repeated external side effects?

The plan says completed attempts are never rerun, but it needs to distinguish a completed attempt from an interrupted attempt.

Also, 05-spec.md requires --override when skipping a required item, while the CLI definition doesn’t expose that option.

My recommendation: Define recovery semantics for interrupted roles, partial changes, retry boundaries and required-item overrides before M3.

3. Additional inconsistencies in the documents

I found several smaller issues worth fixing in the specification.

Location	Problem
03-skills-and-installer.md	Conditional skill selection doesn’t fully specify who determines task categories.
05-spec.md	The starting repository snapshot is absent from the run artifacts.
05-spec.md	Strict profile couples mutation probing and strict skill pinning, although D2 and D4 are separate decisions.
02-architecture.md	Lead answering routine questions on the Owner’s behalf needs a boundary. It must not invent Owner decisions.
03-skills-and-installer.md	Global/repository profile merge semantics are ambiguous.
02-architecture.md	Atomic state transitions and concurrent access protection aren’t sufficiently specified.
05-spec.md	Tamper detection through the ledger needs a concrete integrity mechanism and explicit limitations.

One particularly important detail: the plan should distinguish a missing optional skill from a missing required skill when evaluating sidecar evidence requirements. An optional skill shouldn’t accidentally become a mandatory completion gate.

4. My assessment of the roadmap

I would keep the general roadmap structure.

Recommended milestone sequence

* M0 · Baseline
    Stabilize 2.x, record decisions, preserve the reference version.
    Agree
* M1 · Core skeleton
    Four roles, state machine, criteria, scope, evidence, independent verification.
    Add the missing initial-tree snapshot and meaningfulness invariants.
    Revise
* M2 · Claude adapter
    Prove the new core with real tasks, including FAIL → retry → PASS.
    Agree
* M3 · Pause/resume
    Checkpointing, recovery, interrupted execution and preflight.
    Clarify recovery
* M4 · Skills and installer
    External ecosystem, profiles, role implementations, compatibility and enforcement.
    Expand contract
* M5 · Release
    Hardening, packaging, documentation and actual acceptance evidence.
    Agree
* M6–M8 · Extensions
    Codex, sequential slices, parallel experiments, context compression and dashboard.
    Agree

One thing I would change: don’t let M0 become another lengthy corrective-audit phase. Its purpose is to establish a reliable baseline, not to perfect every historical 2.x issue.

5. What I think CouncilFlow 3.0 should ultimately become

There is a bigger architectural idea underneath this plan.

I would describe CouncilFlow as three independent layers:

Layer 1 · Workflow integrity

CouncilFlow-owned

Criteria, state transitions, authority boundaries, evidence, verification and recovery.

Layer 2 · Intelligence

Replaceable

Lead, Planner, Worker and Verifier implementations, skills, model selection, methodology and specialized capabilities.

Layer 3 · Host integration

Adapter-owned

Claude Code, Codex, Cursor, Gemini CLI, OpenCode and future environments.

The important distinction:

CouncilFlow should control the guarantees, not dictate every method used to achieve them.

A community developer should be able to create an entirely different Worker implementation without rewriting CouncilFlow’s verification system.

A user should be able to replace their Planner without breaking the canonical packet contract.

A new host should be supported through an adapter without rebuilding the workflow.

And a custom skill should be able to contribute methodology without becoming another hardcoded CouncilFlow capability.

That is the ecosystem I would build.

Final verdict

Approve the direction

Do not approve the current specification unchanged.

The merged Grok + Gemini proposal is a strong foundation. Its central architectural decisions are sound.

But I would require the six principal corrections above before implementation, especially the starting-tree snapshot, command meaningfulness contract, skill enforcement boundaries and replaceable role architecture.

One final observation: the original proposals were genuinely useful to merge. Grok contributed stronger implementation detail and integrity considerations; Gemini contributed useful architectural simplification and a clearer product-level direction. The combined document is better than either proposal alone.

I would not throw this plan away or restart the architecture.

I would revise it, freeze the corrected contracts, and then begin M0.

The next useful step is to turn these findings into a focused CouncilFlow 3.0 plan-review document, with exact changes to the affected files and acceptance criteria, before anyone starts coding.