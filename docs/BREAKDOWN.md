# Breakdown workspace and Film Bible

**Planning only · first priority in the [suite roadmap](plan.md#suite-roadmap).**
The workflows, data model and routes below are proposals. Approve one
milestone at a time. Start with B1 after reviewing the example. B2 requires
explicit approval of the schema, lifecycle and backup format before coding.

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
- A future context reader returns only approved project guidance and
  approved, current links with approved entries for the requested scene.
  Include IDs and versions, order deterministically and bound prompt size.
  Never include another revision's scene notes. Never infer that a missing
  link proves an element is absent.
- First deliver a read-only context preview. Changing generation prompts
  requires separate approval and regression checks for single, batch, SSE,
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

- Review the two records, constraints, backup compatibility and API proposals
  below. Follow [migration instructions](../AGENTS.md#schema-changes).
  Confirm target and inspect Alembic current and heads. Generate and review
  an additive migration on an isolated compatible database at the prior
  head. Upgrade a populated copy and verify old records and indexes. Older
  projects start with an empty saved catalogue. Never auto-approve a backfill.
- Put SQLModel tables in `db_models.py`, Pydantic contracts in `schemas.py`,
  thin routes in `api/` and transactional rules in `services/`. Validate
  trimmed names, categories, lengths, aliases, quantity and source ownership.
  Compare expected versions under a short write lock. Retrying a link must
  not create duplicate entries or links.
- Extend [project lifecycle operations](../src/oneshot/services/project_service.py)
  together. Archive and restore retain records. Duplicate and backup restore
  remap scene and entry IDs and preserve review versions and evidence.
  Propose a version 2 backup writer and readers for versions 1 and 2.
  Restore v1 with empty collections. Validate size, counts, references and
  duplicates before committing. Roll back partial restores and staged files.
- Block deleting an entry still in use and show linked scenes. Unlink only
  the requested occurrence. With SQLite foreign keys disabled, extend
  ownership checks and explicitly remove links before entries or scenes
  during project deletion. Reject corrupt cross-project references.
- **Exit check** — test fresh and upgraded databases, duplicate/retry races,
  stale updates, foreign IDs, orphan rejection, archive, independent copy,
  both backup versions, malformed restore, rollback and child-first deletion.
  Require lifecycle coverage before enabling UI writes.

### B3 — Manual Breakdown and Film Bible editing

- Replace the provisional index with the saved catalogue. Keep unreviewed
  source mentions in a separate review list. Add search, alias matching,
  create, edit, link, unlink, usage view, approval and reconfirmation.
  Show project-wide versus scene-only scope on every form.
- Add draft recovery and conflict handling. Support explicit selection of
  matching revision scenes for copy as drafts. Keep the existing carry of
  shots and overrides independent. Preserve all original approvals.
- **Exit check** — complete the walkthrough offline with inference stopped.
  Reload, recover an unsaved note, change a global description, review both
  affected scenes and remove one use. Verify the other use survives.
  Restore a backup into a separate project and repeat the usage check.

### B4 — Optional local suggestions

- Start with one explicitly selected scene. Reuse analyzed characters and
  resolved location first. Use a separate structured extraction request
  for additional production elements. Send the minimum local context to
  Gemma 4 E2B via the existing LiteRT interface. The model has no database
  access and cannot choose stored IDs, approve facts or write records.
- Validate category, name, optional quantity and exact supporting text
  against the scene. Mark inferred requirements separately for manual
  review. Reject invalid output and show the reason. Recheck source identity
  after inference and again on acceptance. Keep manual work usable through
  timeout, cancellation or model failure.
- **Exit check** — mock malformed JSON, unsupported categories, invented
  evidence, repeated mentions, ambiguous aliases, changed source, stale
  responses and cancellation. Repeated runs preserve approved and edited
  data. Record optional live local checks separately using synthetic scenes.

### B5 — Approved context preview and handoff

- Implement the bounded reader above and show **What this scene will use**
  with links to source records. Separate excluded or stale facts and explain
  how to review them. Expose cross-scene differences for inspection without
  assigning automatic continuity errors.
- **Exit check** — verify the key moves from hand to pocket, unknown wardrobe
  stays unknown, conflicting and draft facts are excluded, a changed source
  prompts review, and an unrelated revision contributes no scene facts.
  Compare existing shot plans, prompt requests and exports before and after.
  Finish with a walkthrough before starting the asset manager.

## Proposed API surface for review

B1 uses existing reads. From B2, scope these proposed routes under
`/projects/{project_id}`. Keep existing scene and shot response shapes stable.

| Operation | Relative path | Contract |
| --- | --- | --- |
| GET, POST | `/bible/entries` | Filter by category, name or alias. Create a draft, optionally with its first scene link and a retry key. |
| GET, PATCH, DELETE | `/bible/entries/{entry_id}` | Read details with usage, update or approve an expected version, delete only if unused. |
| GET, POST | `/scenes/{scene_id}/breakdown` | Read links and review state or attach an existing project entry. |
| PATCH, DELETE | `/scenes/{scene_id}/breakdown/{link_id}` | Edit, confirm or unlink one use with version checks. |
| POST | `/breakdown/carry-preview`, `/breakdown/carry` | Validate scene pairs, preview conflicts, then copy selected links as drafts against the snapshot. |
| POST | `/scenes/{scene_id}/breakdown/suggestions` | Return transient candidates, evidence and source version. |
| GET | `/scenes/{scene_id}/breakdown/context` | Preview approved facts and reasons for exclusions. |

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

Before B1, review the two-view workflow and provisional index with the
director. Before B2, settle alias ambiguity, the one-link-per-entry rule,
approval invalidation, backup version and API contracts. Before B4, agree
on the extraction categories and evidence required for each. Defer asset
storage, image generation, scheduling, timeline editing and automatic
downstream regeneration to their respective roadmap decisions.
