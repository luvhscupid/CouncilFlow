I found Revision 3 of the plan. The branch now includes explicit changes for the two P0 issues from my last review: Git index/HEAD tracking and the complete artifact-integrity inventory. It also adds the override rules, corrects the README wording, and records the earlier architecture decisions as ED1–ED5.

Those are the right corrections. I’m checking the actual specification and decision text now, especially whether the new scope boundaries and integrity rules are implementable without contradicting the lifecycle.

Major progressNot ready to freeze M1

Reviewed commit: b8d105122c5ee795c2ed529a9785b32985c88c69 View revision 3⁠￼

I read the updated architecture, skill model, specification, roadmap, risks, migration, handoff, merge notes, and review-response documents.

1. Previous findings: results

Previous finding	Result
Starting-tree snapshot	
Command meaningfulness	
Skill delivery vs actual usage	
Replaceable role implementations	
Pause/resume recovery	
Git index and HEAD scope	
Complete artifact integrity inventory	
Required-item override semantics	
README overclaim	
Earlier architectural decisions	

The changes are substantive, not cosmetic. In particular, the artifact inventory is much better. checkpoint.md being explicitly derived and untrusted is the right decision: recovery information should not secretly become verification evidence.

2. Remaining issues

P0: retry --reset doesn’t define how to restore the Git index

The new spec correctly recognizes that index changes are scope violations.

However, it creates a recovery problem:

* The Worker stages a file without changing its working-tree content.
* index_sha256 changes.
* The scope gate detects index_changed.
* The Owner requests retry --reset.
* The reset contract restores changed file contents, but doesn’t explicitly restore the original index.

The working tree can be restored while the index remains modified. The next attempt therefore inherits the violation.

Required correction: preserve enough starting index information to restore it, or explicitly refuse --reset when index state has changed and provide a safe recovery procedure. Test a stage-only mutation.

There’s also a naming problem: index_sha256 is described as covering the whole index, but it hashes the output of git ls-files -s -z. That captures index entries, not necessarily every piece of index metadata. Either narrow the guarantee to tracked staging entries or define exactly which additional index state is covered.

P1: The refs scope statement contradicts itself

The specification says:

* HEAD, current branch, and refs are in scope.
* Other refs are out of scope.
* Detection checks whether HEAD or branch changed.

Those statements don’t describe the same boundary.

For example, a Worker could move another branch or tag without changing the current branch or HEAD.

Required correction: choose one:

* Enforce only HEAD and the current branch, explicitly excluding other refs.
* Or snapshot and compare all refs.

I recommend the first. It keeps the default scope gate small and consistent with the stated anti-bloat philosophy.

P1: Ledger integrity still has a crash-consistency gap

The artifact inventory is now comprehensive, but the write protocol is not yet transaction-safe.

The spec says run.json is updated and its resulting hash is recorded in the ledger. Those are two separate writes.

Consider:

1. Write new run.json
2. Atomic rename succeeds
3. Process crashes
4. Ledger append never happens

Now run.json contains a state that the ledger doesn’t authorize.

Atomic file replacement protects against partial files. It does not make two separate files update atomically.

Required correction: define a recoverable commit protocol. For example, a write-ahead ledger event with an explicit prepared/committed state, plus deterministic recovery after interruption.

Add crash-injection tests at every boundary:

* Before writing the new state.
* After writing the temporary file.
* After renaming run.json.
* Before and after ledger append.
* During ledger append.

This matters because CouncilFlow’s recovery guarantees depend on the integrity mechanism surviving precisely these failures.

P1: Role implementation contract still lacks a concrete loading mechanism

I agree with the thin extension model. Methodology is replaceable; authority is not.

But the document says an implementation skill supplies a role template that replaces the built-in template, without defining:

* Where that template lives.
* How cf resolves it from the implementation ID.
* How it gets delivered to the host.
* What happens if the template is missing or malformed.

The implements field identifies the role, but does not fully define the implementation package.

Required correction: specify a minimal implementation layout and resolution rule. No signing framework or plugin runtime needed.

For example:

my-tdd-worker/
  SKILL.md
  councilflow.json
  templates/
    worker.md

Then define how the profile selects and resolves templates/worker.md, and make missing templates a preflight failure.

P1: Skill verification has one remaining ambiguity

In 03-skills-and-installer.md, step 6 says Verifier judgement about skill application is advisory unless the profile is strict.

But the profile’s strict preset is defined as enabling mutation_probe and strict_pins. It does not define a separate skill-verification policy.

That leaves two different meanings of strictness mixed together.

I would separate them:

* mutation_probe: test whether commands discriminate.
* strict_pins: pin skill versions/hashes.
* Skill evidence: determine whether required skill outcomes are actually checked.

The first two are already independent. The third should be explicitly defined rather than implicitly attached to strict.

This doesn’t mean every skill needs a new mandatory gate. It means the documented guarantees must match the actual completion rules.

P2: Category assignment still has a timing ambiguity

cf start says it assigns categories, but the category rules also depend on the packet’s writes paths.

The packet is created later, after planning.

The clean sequence should be:

cf start
   |
   +-- classify from task text
   |
Planner
   |
   +-- proposes writes
   |
cf packet
   |
   +-- resolve final categories
   +-- resolve conditional skills
   +-- freeze packet
   +-- dispatch Worker

This also clarifies when conditional Worker skills become available.

3. What I would preserve

Several design decisions are now strong enough that I would stop revisiting them:

* Four canonical roles.
* Lead-only communication with the Owner.
* Core-owned integrity, replaceable intelligence, adapter-owned host integration.
* No nested subagents in the core.
* Optional Headroom rather than a mandatory dependency.
* Portable core with host-specific adapters.
* Independent Verifier authority.
* Checkpoint recovery without depending on surviving model context.
* No claim that skill delivery proves methodology compliance.

The ED1–ED5 section now reflects the earlier architecture direction we established. The remaining confirmation is an Owner decision, not something I should silently mark approved.

4. Final verdict

Architecture approved

The overall CouncilFlow 3.0 direction is coherent. I would not restart the design or introduce another architectural overhaul.

Before freezing M1:

* Resolve index restoration during --reset.
* Make the Git refs boundary consistent.
* Define ledger crash recovery.
* Specify role-template resolution.
* Separate skill verification from the existing strictness preset.
* Clarify category resolution timing.

My recommendation: fix the first three before implementation. They affect integrity and recovery, not just documentation. The other three can be closed as precise M1/M4 contract details.

M0 can proceed under its existing timebox. I would not authorize M1 against the current spec until the first three are settled.

One important distinction: this was a review of the plan documents, not an implementation or test review. The next meaningful review should examine the actual councilflow/ implementation, especially snapshot recovery, ledger crash handling, and adversarial tests. No need for another broad architecture review after these corrections.