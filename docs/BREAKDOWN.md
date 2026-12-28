# Breakdown workspace and Film Bible

The Breakdown workspace and Film Bible milestones (B1–B5) are implemented.
[Suite roadmap](plan.md#suite-roadmap)

## What a director should be able to do

Open a scene, see what production needs, check the source, correct a
suggestion and reuse the same person or object in another scene. From any
Film Bible entry, find the scenes that depend on it. Keep the difference
between a lasting fact and a temporary condition visible.

### Walkthrough for review

Use this synthetic two-scene script throughout implementation and tests.

| Scene | Source | Director's decision |
| --- | --- | --- |
| 4 · INT. STATION – DAY | Maya wears a red jacket. She holds a brass key in her left hand. | Create **Maya**, **Red jacket**, **Brass key** and **Station**. Link all four to Scene 4. Record the hand and wearer on this scene. |
| 5 · EXT. STATION – NIGHT | The courier puts the key into her pocket. Six commuters wait in the rain. | Confirm **The courier** refers to Maya, reuse the key, record its new position, add six background performers and rain. Leave wardrobe unknown until reviewed. |

Opening **Brass key** shows both scenes and their different notes. Removing
the key from Scene 5 leaves Scene 4 intact. Station can be one production
location while its interior and exterior retain separate establishing-shot
requirements. A revision that replaces the key with a ticket gets a new
review. The original screenplay still shows the key.

## Workspace contract

Add **Breakdown** between Screenplay and Shot Planning. Keep the active
capsule visible, the existing palette, keyboard labels and one window.
Use two views inside Breakdown.

| View | Navigation | Main area | Inspector |
| --- | --- | --- | --- |
| Scene breakdown | Current screenplay, shared scene search, filters and director order | Scene heading, source text and elements grouped by category | Evidence, suggested matches, quantity, scene notes and review actions |
| Film Bible | Project-wide category and name search, including aliases | Entries with approval state and usage count | Identity, description, enduring facts, aliases and linked scenes grouped by screenplay |

- Default to the selected scene when one exists. With an empty project,
  offer **Add entry** in the Bible once editing ships and **Open Screenplay**
  for upload. Distinguish no script, no scenes, unanalyzed scene, no links,
  no matches, loading, failed load and offline inference.
- A director can add an element manually, choose an existing entry or create
  one, inspect its other uses, and unlink it from this scene. Show what will
  change before a project-wide edit. Never infer identity from a name alone.
- **Open linked scene** selects its screenplay and scene after the draft
  guard succeeds. Restore the preceding selection on cancellation. Keep
  project tool history separate from record selection. Disable scene
  shortcuts while browsing the project-wide Bible or typing in an editor.
- Use the existing draft save, discard and cancel flow for scene, revision,
  record, project, tool and history changes. Scope recovery to project
  identity, record and base version. Recovering an edit never approves it.
  Retain form text on failed save and show conflicts before overwriting.
- Target categories are characters, locations, props, wardrobe, vehicles,
  lighting, background performers and special requirements such as stunts,
  rain or VFX. Include project-level visual style and cinematography notes.
  Record quantities only where known. Missing information stays unknown.

## Proposed data and review rules

Use one project catalogue and one set of scene links. Keep initial
suggestions transient. This lets B1 reuse current data and keeps B2 small.

| Proposed record | Minimum fields and invariants |
| --- | --- |
| Film Bible entry | Stable ID, project ID, category, display name, aliases, description or lasting notes, review state, edit version and timestamps. Use a validated alias list. Permit distinct people with the same name. Index project and category. |
| Scene element | Stable ID, scene ID, entry ID, optional positive whole quantity, scene notes, source kind, optional evidence, source snapshot identifier, review state, edit version and timestamps. Enforce one link per scene and entry, with a reverse index for usage. |

Derive the screenplay from the scene. Validate project → screenplay → scene
and project → entry together on every read and write. Reject mismatched
ownership even for guessed IDs. Repeated mentions form one link. Two
distinct keys that must be tracked separately need distinct entries.
Start with text notes for relationships such as who holds a prop. Defer
structured relationship graphs until a consumer needs them.

### Review states and source changes

1. **Suggestion** is an unsaved candidate. Show its source and a short
   excerpt when available. Let the director edit, match, create or dismiss.
   Dismissal lasts for the current review. A later run may suggest it again.
2. **Draft** is a saved entry or link awaiting explicit approval. Creating
   an entry and its first link is one transaction. Approving an entry and
   confirming its use in a scene are separate decisions.
3. **Approved** means the director confirmed that exact version. Content
   edits return the changed record to draft. Record the approved entry
   version on link confirmation. Flag dependent links for review when that
   version changes. Keep the notes and previous decision visible.
4. **Needs review** is derived from a changed entry version or changed
   source evidence. Compare the relevant source fields, including resolved
   locations for location suggestions. Ignore renumbering and director order.
   Present the evidence beside the current text. Allow reconfirmation,
   correction or unlinking. Manual records without evidence remain manual.

Use scene IDs throughout. [Scene detection and analysis](../src/oneshot/services/scene_service.py)
can correct headings, insert scenes, renumber them and replace analysis
fields. Reanalysis may refresh candidates. It must never replace saved
entries or links. A [screenplay revision](../src/oneshot/services/screenplay_service.py)
is a separate screenplay. Reuse project identities across revisions and
start each new scene with independent links. Offer explicit copy as drafts
only after a reviewed source/target match. Reject duplicate targets, stale
previews and populated targets without overwriting either side.

### Authority and downstream use

- Preserve [location and production rules](ONESHOT.md#locations-and-establishing-shots).
  Use resolved location, setting and time from the current scene. Correct
  them through the existing location workflow. Keep first visits in
  original scene order, navigation in director order and shots in playback
  order. Future shooting schedules have their own order.
- Project guidance supplies defaults. A confirmed scene detail applies
  only in that scene. Do not carry temporary facts forward automatically.
  Surface contradictory evidence for review. Production restrictions and
  approved shot framing remain authoritative.
- The context preview returns only approved project guidance and
  approved, current links with approved entries for the requested scene.
  Include IDs and versions, order deterministically and bound prompt size.
  Never include another revision's scene notes. Never infer that a missing
  link proves an element is absent.
- The context preview is read-only. Changing generation prompts requires
  separate approval and regression checks for single, batch, SSE,
  replacement and storyboard paths. Preserve mandatory cinematic retrieval,
  validation and stale-context checks. Keep screenplay facts out of the
  shared cinematic knowledge collection. Bible edits never rewrite shots.

## Implementation sequence

### B1 — Read-only scene inventory

**First deliverable.** Walk from Screenplay into Breakdown, inspect Scene 4,
switch to Scene 5, open the project index and return to the shared scene.

- Reuse the typed screenplay and scene reads. Show resolved locations,
  setting, time, analysis characters and source text. Label character
  mentions as unreviewed. Show an analysis action via Screenplay when
  necessary. Use only available evidence. The key and jacket enter through
  manual review in B3 or extraction in B4.
- Build a provisional Film Bible index from saved scene reads across the
  project, loaded on demand. Group exact normalized labels by category for
  browsing, retain each source ID and mark ambiguous matches. Report partial
  loads and retry only failed reads. Avoid a request per scene.
- Extend `projectTools` in [App.vue](../frontend/src/app/App.vue),
  [workspace history](../frontend/src/app/workspace.ts), the icon set and
  saved-tool validation in `ProjectView.vue`. Reuse `ProjectScreenplays.vue`
  for selection and scene navigation. Keep editor instances and draft
  registration intact. Cancel or ignore obsolete reads on project switches.
- **Exit check** — dock, View menu, command search, Back/Forward, library
  resume, dirty-edit cancellation, busy save, keyboard focus, narrow 390 px
  dock, empty and partially loaded projects, two revisions with repeated
  headings and same-name characters. Verify zero new writes or model calls.

### B2 — Persistence, ownership and recovery

**Deliverable.** A local backend that can store Film Bible entries and
link them to exact scenes, then carry those records through project
operations. The read-only workspace stays available while manual editing
is built in B3.

1. **Add the catalogue and scene links.** Put the two tables in
   `db_models.py` and request and response contracts in `schemas.py`.
   One project owns each entry. Each link uses a scene ID and an entry
   ID. Enforce a unique scene and entry pair. Allow distinct entries
   with the same name. Upgrade a populated disposable database, verify
   indexes and compare existing project, scene, constraint and shot data.
   Existing projects begin with an empty saved catalogue and can still
   browse the read-only index. Confirm the prior revision with Alembic
   current and heads on the isolated target. Review the autogenerated
   migration before applying it. [Migration instructions](../AGENTS.md#schema-changes)
2. **Expose entries, links and usage.** Build the first four API rows
   below with thin routes and transactional services. A director can
   eventually create a draft entry and its first link in a single
   operation. Require an expected version on updates and deletion.
   Validate the full ownership chain and read dependents under the same
   short write lock as mutations. Repeating an attachment returns the
   existing link without overwriting its notes. For combined create and
   attach, scope the retry key to the project and reject changed inputs
   on replay. Keep approval actions and revision carry-forward in B3.
3. **Integrate project lifecycle and backups.** Keep catalogue data on
   archive and unarchive. Duplicate and restore remap scene and entry IDs
   so source and copy can be edited independently. Preserve review
   versions and evidence. Derive source fingerprints from evidence fields
   so new database IDs and scene renumbering preserve review state.
   Read backup versions 1 and 2. Write
   version 2 when catalogue data is present and keep writing version 1
   for projects with an empty catalogue. Older OneShot releases can
   still open those version 1 backups. Version 1 imports start with no
   saved entries. Version 2 uses typed records, backup-local references,
   and the existing 64 MiB limit. Validate new rows and their references
   before staging uploads. Roll back rows and clean up staged uploads
   if restore fails. [Project lifecycle service](../src/oneshot/services/project_service.py)
4. **Prove deletion, isolation and recovery.** Block removal of an entry
   with scene links and return the affected scene IDs. Unlinking a use
   leaves the entry and its other links available. Project deletion
   validates both sides of every link, rejects corrupt ownership, and
   removes links before either parent. SQLite foreign-key enforcement
   is disabled, so integration tests must verify the order and rollback.

**Acceptance walkthrough.** Through the API, create Maya and a brass key
in the sample project, link the key to both scenes, and store different
notes for each use. Replay an attachment, submit a stale edit, and try
linking an entry from another project. Verify that the data stays
consistent. Archive, unarchive, duplicate, and restore a backup as a
new project. Compare the linked notes and edit the restored copy
independently. Delete one use and then delete the test project. Verify
that an old backup, an invalid new backup, and a failed restore each
follow the behavior above. Run migration, project API and isolation
tests, then the full backend suite and Ruff before B3.

### B3 — Manual Breakdown and Film Bible editing

**Deliverable.** Build the two-scene example by hand, review it, then
copy selected uses into a revised screenplay for a second review.

1. **Build the catalogue and scene editors.** Extend the existing
   Film Bible and Breakdown views using the B2 endpoints. Search by name
   or alias and filter by category. Create entries even before uploading a
   script. From a scene, link an existing entry or create one with its
   first link. Edit the scene's quantity, notes, and evidence alongside the
   source text. Show linked scenes grouped by revision and distinguish
   project-wide edits from changes to one use. Keep the provisional script
   mentions available for review. Alias matches suggest records for the
   director to choose. Delete an unused entry after confirmation. Use a
   separate unlink action for a scene use.
2. **Recover drafts and handle conflicts.** Reuse the existing recovery
   helper and navigation guard. Key editor recovery by project and record,
   with the saved version as its baseline. Preserve edits after a failed
   request or stale version conflict. Show the current saved version before
   allowing the director to reapply changes. Cover keyboard navigation,
   project resume and cancellation with an unsaved form.
3. **Approve entries and scene uses separately.** Add explicit, versioned
   approval actions. Require an approved entry before confirming a scene
   use. Store the entry version confirmed by the link in a
   nullable column. Advance content versions on content edits and return
   the changed record to draft. Validate the reviewed link version,
   entry version and evidence snapshot together under the write lock
   before confirming a use.
   Derive **Needs review** when an approved link's entry version or
   source snapshot changes. Reuse the B2 snapshot rules. Show the changed
   evidence or entry before reconfirmation. Preserve approvals and
   remapped links on duplicate and backup restore. The
   compatibility rule keeps writing v1 for empty catalogues and v2 for
   draft-only data. Write v3 when review data requires the new contract
   and read all three versions.
4. **Carry selected uses into a revision.** Reuse the screenplay comparison
   UI for scene pairing. Add a dedicated Breakdown preview and confirmation
   so copying shots and constraints remains independent. Reuse project
   entries and copy selected links as drafts with their notes and
   quantities. Flag changed source text in the preview and retain quoted
   evidence only if it is still present in the target scene. Bind the
   preview to source and target scene IDs, relevant text and record
   versions. Recheck it under the write lock. Reject stale previews,
   duplicate targets and any populated destination. Preserve original
   scene links and approvals.

**Exit check.** With inference stopped, create Maya and link the brass
key to both scenes. Approve the entry and each use. Recover an unsaved
note after reopening and verify that a failed save or stale version
preserves the form. Edit the approved key entry, review both links, then
unlink one and verify the other remains. Carry a link into a revision as
a draft, including a stale-preview test and an occupied-target test.
Round-trip approved and stale links through a separate restore. Rehearse
the additive migration on a disposable B2 database and verify all backup
versions alongside the full backend and Vue suites and a browser walkthrough.

### B4 — Optional local suggestions

- Use **Suggest elements** in the selected scene. The review list shows
  excerpts and flags inferred candidates. Choose an existing entry or
  create one with its first scene use. Saving creates a draft scene link.
- Start with one explicitly selected scene. Reuse analyzed characters and
  resolved location first. Use a separate structured extraction request
  for additional production elements. Send the minimum local context to
  Gemma 4 E2B via the existing LiteRT interface. The model has no database
  access and cannot choose stored IDs, approve facts or write records.
- Validate category, name, optional quantity and exact supporting text
  against the scene. Keep quantities unknown when the excerpt lacks an
  explicit count for the named element. Reject invalid output and show
  the reason. Recheck the scene after inference and again under the write
  lock when saving. Keep manual editing available during inference and
  after timeout, cancellation or model failure.
- **Exit check** — mock malformed JSON, unsupported categories, invented
  evidence, repeated mentions, ambiguous aliases, changed source, stale
  responses and cancellation. Repeated runs preserve approved and edited
  data. Record optional live local checks separately using synthetic scenes.

### B5 — Approved context preview and handoff

- Open **What this scene will use** in Breakdown to inspect current
  approved facts and their Film Bible sources. The preview explains
  excluded draft, stale, contradictory, and overridden facts. It uses
  the resolved scene location when checking location links and treats
  approved project style and cinematography as defaults.
- Compare two scenes within the same screenplay. Differences in approved
  notes or quantities are visible together. A missing fact stays unknown.
  A size warning identifies incomplete previews. Neither comparison nor
  preview changes the shot plan or sends context to inference.
- **Exit check** — verify the key moves from hand to pocket, unknown wardrobe
  stays unknown, conflicting and draft facts are excluded, a changed source
  prompts review, and an unrelated revision contributes no scene facts.
  Compare existing shot plans, prompt requests and exports before and after.
  Finish with a walkthrough before starting the asset manager.

## API surface

B1 uses existing reads. Editing, carry, suggestions and context routes
are available. Scope these routes under
`/projects/{project_id}`. Keep existing scene and shot response shapes stable.

| Operation | Relative path | Contract |
| --- | --- | --- |
| GET, POST | `/bible/entries` | Filter by category, name or alias. Create a draft, optionally with its first scene link and a retry key. |
| GET, PATCH, DELETE | `/bible/entries/{entry_id}` | Read details with usage, update an expected version, delete only if unused. |
| POST | `/bible/entries/{entry_id}/approve` | Approve the entry at the expected content version. |
| GET, POST | `/scenes/{scene_id}/breakdown` | Read links and review state or attach an existing project entry. |
| PATCH, DELETE | `/scenes/{scene_id}/breakdown/{link_id}` | Edit or unlink one use with version checks. |
| POST | `/scenes/{scene_id}/breakdown/{link_id}/confirm` | Confirm a use against the reviewed link, entry and evidence versions. |
| POST | `/breakdown/carry-preview`, `/breakdown/carry` | Validate scene pairs, preview conflicts, then copy selected links as drafts against the snapshot. |
| POST | `/scenes/{scene_id}/breakdown/suggestions` | Return transient candidates, evidence and source version. |
| GET | `/scenes/{scene_id}/breakdown/context` | Preview approved facts and reasons for exclusions. Optionally compare a scene in the same screenplay with `compare_scene_id`. |

Return 404 for missing or foreign ownership, 409 for stale or conflicting
writes, 422 for invalid input and 502 for an invalid or unavailable model
response. Routine edits cannot set approval flags. Require an explicit
review action and expected version. Report failures without raw script
content in diagnostics.

## Verification and decisions

Use [repository checks](../AGENTS.md#environment-and-verification) from the
root with uv, isolated databases and offline fixtures. Extend the project
isolation, project API, screenplay, scene analysis and migration tests as
each behavior lands. In `frontend/`, run the focused Vitest cases, full
Vue suite, type check and build. Exercise the walkthrough in a browser
with disposable fixtures. Stop temporary servers and record results,
skips and migration targets in [STATUS.md](STATUS.md).

Review the two-view workflow and provisional index with the director.
Review the approved context walkthrough before starting asset management.
Asset storage, image generation, scheduling, timeline editing and
automatic downstream regeneration follow their own roadmap milestones.
