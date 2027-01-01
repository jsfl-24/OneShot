# OneShot product and architecture

OneShot helps a filmmaker turn a private screenplay into an editable, approved
shot plan on their own computer. The core research problem is cinematic shot
segmentation. Storyboards are optional and downstream of approval.

See the [roadmap](plan.md) for milestones, [status log](STATUS.md) for evidence,
[setup guide](../README.md) for local services and [agent guide](../AGENTS.md)
for development conventions.

## From screenplay to shot plan

1. Create a project and upload PDF, DOCX or plain text. Extract text with
   PyMuPDF, python-docx or the text parser. Keep the source, heading and raw
   scene text for traceability.
2. Analyze the screenplay and scenes for characters, dialogue, actions and
   narrative context. The director can review scenes before configuring equipment.
3. Confirm project constraints and correct ambiguous locations. Retrieve
   cinematic knowledge and generate structured drafts for selected scenes.
4. Review framing, angle, lens, movement, duration, action, dialogue, visual
   description and continuity. Edit drafts, add director notes and approve shots.
5. Open Storyboard to preview approved shots for the selected scene and
   generate individual still-frame prompts. Open Animatic to play the
   approved shots as timed stills with subtitles. Open Export to download the
   project's approved shots in playback order as CSV, PDF or XLSX.
   The XLSX worksheet uses the CSV columns, with a frozen header,
   filters, numeric durations and wrapped notes.

**Shot boundaries** follow shifts in subject, action, narrative beat, dialogue,
visual information or camera coverage needed for continuity. Sentence boundaries
alone are insufficient. Preserve scene context and the previous shot's visual
relationships when choosing coverage.

### Screenplay writing

Use **New screenplay draft** or **Write from selected revision** in
Screenplay. The writer formats scene headings, action, character cues,
dialogue, parentheticals and transitions. **Enter** adds the next
element, **Tab** changes the element type, and **Escape** followed by
**Tab** leaves the writing area. Draft scenes let you jump to a heading.

Character cues suggest names from the current draft and the selected
revision's scene breakdown. Accept a suggestion or type a new name.
Enter after a completed character cue opens a dialogue element. Name
suggestions retain their original spelling, including Malayalam.

**Scene cards** number draft scenes in order and show the first action
line. Typing an INT. or EXT. scene heading in an Action row creates a
card. Select a card to jump to its heading or use its arrows to move the
whole scene. The card order is saved with the draft and becomes the
scene order of the new revision.

Scene cards show an estimated runtime per scene and for the whole draft.
Estimates update as you write, using about one minute per 55 formatted
lines. Line wrapping is approximate. Estimates are read-only and do not
affect approved shot durations.

English and Malayalam can share the same draft. Local draft recovery
uses the existing autosave settings. **Save as new revision** creates a
new screenplay from the formatted text. Original scenes, manual edits,
approved shots and playback order stay with the original revision.

## Application boundaries

The bottom dock opens Projects, Screenplay, Breakdown, Shot Planning,
Storyboard, Animatic, Production, and Export in the same window. The scene workspaces share
scene selection. Back and Forward revisit project workspaces and respect
the same unsaved-draft safeguards as the dock.

### Production

Choose the screenplay revision, then enter actor and location availability,
night windows, scene estimates and actor looks. Add shoot days and assign
scenes in shooting order. Each day has a 12-hour window from call to wrap,
with dates shown across midnight. Times are displayed in the device's
local time zone.

Review conflicting and unconfirmed inputs before confirming a day and
opening its call sheet. Suggestions check the slot after the last assigned scene and
prioritize scenes that need fewer additional actor bookings, nearby
locations and fewer look changes. Confirm assignments yourself.

Changes that affect a confirmed day's plan require a fresh confirmation.
Unrelated edits leave that day's confirmation and saved call sheet available.
If another session saved first, **Save draft and reload** keeps your edits
in a local recovery draft while loading the latest schedule. Review the
draft before discarding it and reapplying any changes you still need.

Add named equipment units and their dated availability in **Production**.
Assign units under **Scene estimates, looks and equipment** to see the selected day's
equipment list. Review flags unavailable units, unconfirmed availability,
and overlapping equipment bookings across shoot days in the selected revision.
The same checks apply to scene suggestions and day confirmation.

Open **Shoot-day checklist** for a saved day to review its scenes, actor
calls, locations, look changes and equipment. Tick items as you go,
then use **Save schedule** to keep progress for that day. After schedule
changes are saved, unchanged items keep their ticks. Use **Print checklist**
for a copy with call and wrap times and the current check marks.

The day’s **Time estimate** totals shooting, setup, travel and applicable
look-change minutes. It flags missing scene estimates and shows time
remaining or over the 12-hour wrap. **Budget estimates** use one schedule
currency and show day and revision totals. Blank costs are unestimated.
Save costs with the schedule. Cost edits preserve day confirmation.

Open **Take log** on a scheduled scene to record shot or slate references,
take numbers, results and notes. Mark the scene **To shoot**, **In progress**
or **Complete** and use **Save schedule**. The shoot day shows the
completed scene count. The log and status follow a scene when it moves
to another day in the same revision.

For a saved, confirmed day with a clean review, choose **Download call
sheet PDF**. The printable copy includes call and wrap with the time
zone, actor calls, shooting order, locations, looks and exterior-night
cues. Save pending changes before downloading.

Schedules are saved per revision in the local project database. They
are currently outside portable project backups and project duplication.
Scheduling preserves screenplay order, shot approvals and playback timing.

### Animatic

Select a screenplay revision and a starting scene. Animatic plays its
approved shots in saved order and continues through the remaining scenes
in director order. It uses a local image linked as a storyboard frame,
or a placeholder for the same approved duration. Play, pause, scrub,
or jump to a shot. Project runtime reflects the selected revision.

Action and dialogue subtitles use matching lines from the screenplay
source. Shots without a matching line play without that subtitle.
Written transition cues at scene boundaries take no additional time.
Playback is silent and read-only.

Breakdown shows the current scene's screenplay source, resolved location,
setting, time of day and unreviewed character mentions. The Film Bible
catalogue supports manual entries, aliases and linked scenes. Use the
screenplay index to review source mentions across revisions.

Approve a project entry and then confirm its use in each scene. Scene
notes, evidence and quantities belong to the link. Changes to the entry
or quoted source can put the use back into review. Screenplay Comparison
can preview and copy selected links into a revision as drafts.

**Suggest elements** runs on demand for the selected scene through local
LiteRT. The review list shows source excerpts and marks inferred
requirements. A director can edit a suggestion, dismiss it, or save a
draft scene use. If the source changes before saving, rerun suggestions.

**What this scene will use** previews approved Film Bible context for the
selected scene and explains exclusions. Compare scenes in the current
screenplay to review differences in confirmed notes, evidence or quantities.
The preview is read-only. Shot generation uses the same included Film Bible facts.

Project copies and restores assign fresh IDs to entries and scenes.
Backups use version 1 for empty catalogues, version 2 for draft catalogues,
and version 3 when the catalogue contains approvals. Restore accepts all
three versions and preserves each confirmation's reviewed entry version.

Use the File, Edit, View, and Help menus for project navigation, draft saving,
and workspace commands. **Ctrl+K** searches those commands. **Ctrl+S** saves
recovery drafts. On macOS, use Command in place of Ctrl. Help lists the
shortcuts. A browser can reserve some shortcuts, so the same actions are
available through the menus.

OneShot checks local services at launch. Open **Help → Service diagnostics**
for service status and **Retry checks**. Use **Help → Open offline demo**
to browse a sample screenplay and shot list without the API. **Exit demo**
returns to the live workspace.

The [Python backend](../src/oneshot/) owns data and business rules. Thin FastAPI
routes in [api](../src/oneshot/api/) call [services](../src/oneshot/services/).
[Parsers](../src/oneshot/parsers/) extract documents. Pydantic
[schemas](../src/oneshot/schemas.py) define API and structured JSON contracts.
[SQLModel tables](../src/oneshot/db_models.py) define persistence. Consult the
running backend's OpenAPI schema at `/openapi.json` for request and response shapes.

The Vue workspace calls FastAPI over local HTTP and consumes server-sent events
(SSE). Tauri will manage the desktop lifecycle. The former HTML test harness
was retired after the director verified the Vue workflow.

### Shot table

In Shot Planning, choose **Show table** to see the scene in playback
order. Edit a draft cell and leave it or press Enter to save. To change
one field across drafts, select their rows, choose a field and value,
then apply. Drag a draft handle onto another draft or use the arrow
buttons to change playback order. Approved rows are read-only in the
table and keep their playback positions.

To apply a camera and lens preset, select one or more drafts, choose
**Camera and lens preset** in the **Field** menu, then choose a preset
and apply it. Presets set framing, angle, movement and lens in the
selected plan. If any selected draft conflicts with production
constraints, OneShot shows the reason and saves none of the changes.

Use the **Lighting notes** column to record lighting direction for a
draft. Leave the cell to save, or clear the text and leave the cell to
remove the note. Notes belong to the selected plan. Approved notes are
visible and read-only in the table.

Use **Shot annotations** to record a directing note on a draft in
the main or alternate plan. The column displays existing Director
notes. Edit the text and leave the cell to save, or clear it to remove
the note. Approved annotations are read-only in the table.

Star draft or approved shots from the table or cards. Choose **Show → Favourites**
to see starred shots in the current plan in playback order. Return to **All shots**
to reorder drafts. Stars are stored on this device. Main and alternate drafts
have separate favourites, and shared approved shots show the same star across plans.

Shot durations are shown in seconds. **Scene total**, **Approved** and
**Drafts** show minutes and seconds for the selected plan. Totals use
all saved shots in that plan, including rows hidden by filters.

**Coverage** reviews the full selected plan for shot presence, required
openers, character tags, script dialogue missing from saved shot dialogue,
adjacent shots with the same camera setup, and production-constraint
warnings. Dialogue is matched by wording. The panel is read-only.

### Alternate shot plans

In Shot Planning, open **Alternate plans** and choose **New alternate**
to name a copy of the main plan’s drafts. Use the plan selector to
return to the main plan or open another alternate. Inline edits, bulk
edits and reordering save to the selected alternate. Rename it or
delete it from the same controls.

All plans show the current approved shots in their existing playback
order. Approvals are managed in the main plan. Storyboard and Export
use the approved shots from that plan. Alternates are stored in the
local SQLite database. Portable project backups and project duplicates
currently contain the main plan only.

### Shot references

Open **References** from a shot card or table row. For a main-plan
draft, search the project's local assets and link an existing file.
Choose a linked file to preview or open it. Unlinking removes only
that shot's reference. Approved-shot references are read-only here.

Open **Coverage → Shot dependencies** to check the selected plan's
linked shot references for missing local files. Open a finding to see
the file in References. Relink it in **Assets** in the project header,
then choose **Check again**. The check includes shared approved shots
and main-plan drafts, including shots hidden by filters.

### 2D Blocking

Open **2D Blocking** in Shot Planning. Add labelled actor, prop and camera
markers to the top-down grid. Move them or rotate a camera to see its
approximate viewing direction. Switch between the main plan and an
alternate using the shot plan selector.

Each scene and plan has its own setup. Changes save on this device and
are separate from shot approvals, durations and playback order. Portable
project backups contain the shot plan without these local setups.

### Continuity and change review

Open **What this scene will use** in Breakdown. Compare an explicitly
chosen scene in the current screenplay or another revision of the
project. Review changed source text and differences in confirmed props,
wardrobe, characters and locations. A missing fact stays unknown.
Stale confirmations, location conflicts, changed quantities or notes on
shared approved facts, and changed source across revisions flag existing
work for review.
Use Shot Planning or Storyboard to make any changes after review.

The list identifies saved shots and approved storyboard shots in the
scenes under review. It uses current comparisons and approval state.
Shot generation records the screenplay revision, scene text and approved
Film Bible facts it used. Change Review shows which inputs changed and labels
plans without recorded history **Unknown**. Refresh one flagged scene to save
new shots in a separate alternate plan. **Open refreshed plan** opens that
plan in Shot Planning. Existing shots and their playback
order are preserved. Generation history stays in the local database.

### Private inference and retrieval

- [AI adapters](../src/oneshot/ai/) use local LiteRT services for Gemma 4 E2B
  on port 8101 and EmbeddingGemma 300M on port 8100. Never send screenplays
  to hosted inference. Only services can persist validated model output.
- [Retrieval](../src/oneshot/rag/) augments every shot generation prompt with
  cinematic context from Qdrant. The embedding identity is
  `litert/embeddinggemma-300m` with 768 dimensions. A mismatch requires
  re-ingestion. The local store permits one process per directory.
- On retrieval failure, stop generation. Return HTTP 502 for a single request
  or emit an error event without a completion event on an open SSE stream.
  Provider and retrieval implementations stay replaceable. Fine-tuning is a
  future research option only if evaluation shows a need.

### Storyboard prompt handoff

Link a local image to an approved shot as a **Storyboard frame** from
Assets. The Storyboard card previews the frame, and Animatic updates
after a file is relinked without moving the playhead.

`POST /shots/{shot_id}/storyboard` generates one still-frame prompt from an
approved shot. See the [sample JSON response](storyboard-prompt.example.json).
Use `shot_id` to match the result to a shot and pass `prompt` as the image
description. `negative_prompt` defaults to `null`. The image generator
decides how to map these fields to its own inputs.

Prompt generation reads the approved plan. If the shot or its scene context
changes while the prompt is being generated, the API returns HTTP 409.

## Data ownership and isolation

One filmmaker can keep multiple projects in one local SQLite database.
A project owns screenplays, a screenplay owns scenes and a scene owns shots.
A scene's project ID must agree with its screenplay. Scene constraint reads,
writes and generation check the full chain. Missing and mismatched parents
both return 404.

### Project assets

Open **Assets** from the project header to import local images, audio and
documents. OneShot copies them to the managed `assets` folder under its
uploads directory. You can rename, search, preview and link an asset to
Film Bible entries, shots, and approved shots used as storyboard frames.
Open PDF and TXT locally and download DOCX to view it.

The library shows each use and offers **Relink file** for a missing managed
copy. Unlink an asset before removing it or deleting an individual target.
An existing storyboard link follows its shot while approval is under review.
Project deletion removes owned links before deleting their parent records.

Files are limited to 16 MiB each. Version 4 project backups include asset
bytes and links within the existing 64 MiB backup cap. Duplication and
restore copy the files independently and assign fresh asset and target IDs.
Relink missing files before a copy or backup. Backups without asset data
continue to use versions 1–3.

Partial unique indexes allow one default per project (`scene_id` is null)
and one override per project and scene. Resolve duplicate, orphaned or
conflicting rows explicitly before upgrading. See [migrations](MIGRATIONS.md).
Indexes support screenplay order and shot playback. Monitor ownership scans
on large deletions as collections grow.

Uploads live outside SQLite. Ingestion creates a new file exclusively and
commits the screenplay and scenes together. On failure, roll back and clean
up only the new upload. SQLite foreign-key enforcement is disabled. Project
deletion checks references under a short write lock, stops on ownership
conflicts and deletes children first. Protect shared source paths before
commit. File removal after commit is best effort. Crashes or filesystem
errors can leave files behind.

## Director-defined production constraints

Open **Project Settings** from the project header to edit the project's name
and description or open its production defaults. Defaults use the existing
constraints inspector and its confirmation step.

The director confirms four project choices before generating any shots.
All screenplays in the project share these defaults.

| Choice | Meaning |
| --- | --- |
| Available lenses and camera movements | Each list specifies allowed choices. An explicit empty list allows any choice. |
| High and low angles | Each needs a separate yes or no. |
| No restrictions | Both lists are empty and both angles allowed. Equipment ownership remains unspecified. |
| Location, equipment, preferences and extra notes | Optional guidance. |

- Null means unanswered on a project and inherited on a scene. Omitted update
  fields keep their saved values. Explicit false and explicit overrides equal
  to defaults remain meaningful. Clear an override with null.
- Existing settings require one-time review. Incomplete confirmation returns
  422. Changing defaults without confirming clears readiness. Keep approvals
  and surface conflicts with saved limits for review.
- Single, batch, streamed and full-pipeline shot requests require confirmation
  before inference or stream startup (409 if missing). Analysis alone remains
  available. Neither scene nor request overrides can bypass confirmation.
- Resolve project defaults, then scene overrides, then temporary request values.
  Use the same limits for retrieval, prompting and validation. Recheck before
  saving. Edits and approvals use saved limits.

## Locations and establishing shots

[Location identity](../src/oneshot/services/locations.py) follows the original
heading. Normalize case, punctuation and whitespace, remove recognized time
suffixes and separate rooms from the main place. Keep interiors and exteriors
distinct. The first hospital exterior and interior each need an opener. Moving
from the ICU to the corridor or returning at night adds no requirement.

Determine first visits per screenplay in `(scene_number, id)` order, regardless
of generation order. A location change informs continuity separately. Ask the
director to resolve ambiguous headings with a main place and INT/EXT correction.
Recompute affected first visits and review existing plans after correction.

- On a first visit, the first retained shot must have `is_establishing=true`,
  Wide or Extreme Wide framing, a nonblank visual description and compatible
  production limits. The director judges whether it orients viewers. Reuse a
  qualifying approved opener. Reject an invalid generated opening before
  saving (502).
- Legacy null flags mean unknown purpose. Require review before replacement
  (409). The director can classify an eligible first shot while retaining its
  approval state or insert a new opening draft ahead of existing shots.
  Check the expected first shot and plan version before applying the change.
- Approve the required opener first. Editing it blocks new approvals until it
  qualifies and is approved again. Unchanged later shots retain approval.

## Editing and regeneration

Autosave keeps unfinished form edits in the current browser profile. Turn it
off in **File → App settings** to save drafts manually. OneShot asks
whether to save, discard, or cancel when an in-app transition would lose edits.
OneShot restores a saved draft when you open its form again. Confirming
constraints or applying an edit remains a separate action. If a shot changed,
review the recovered text before discarding it. Drafts for unavailable shots
appear in the scene shot list. Select screenplay files again after reopening.

Playback follows `position` within a scene. Inserting an opener assigns the
next shot number while preserving approved references. Reorder only draft
slots. Saving a content change to an approved shot returns it to draft in the
same transaction. Rejected or unchanged edits preserve approval.

1. Preview [replacement](../src/oneshot/services/replacement.py) separately
   from confirming production constraints. Protect manually edited, reordered,
   inserted and classified drafts, plus every legacy draft of unknown history.
   New AI drafts start unedited.
2. Show edited and unknown counts separately for each affected scene. Confirm
   the preview snapshot once before a batch starts, including SSE. Cancellation
   leaves every scene unchanged. A replacement flag alone cannot authorize
   loss of manual work. Full pipelines cannot replace existing plans.
3. Recheck the snapshot and context before saving each scene. Stop on stale
   state and request a fresh preview. Preserve approved shots throughout.
4. For initial generation, report rejected candidates and retain valid shots
   if the opening rule passes. When replacing drafts, an empty result or any
   hard validation failure preserves the entire original scene plan. Warnings
   alone allow replacement. Earlier committed scenes survive a later failure.
