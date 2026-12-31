# Printable call sheet PDF

## First delivery milestone

1. Add **Download call sheet PDF** to the existing call sheet in
   Production. Enable it for a saved, confirmed day with a clean
   current review. Ask the user to save pending schedule changes first.
2. Build the document from the same reviewed day used on screen.
   Include the project, screenplay revision and day; call and wrap
   dates and times with a time zone; each actor's call; and the
   shooting-order table with scene numbers, slots, locations, cast,
   look notes and exterior-night cues.
3. Extend the existing local PyMuPDF export service. Send the reviewed
   call-sheet data with the revision, day and saved schedule version.
   Validate the payload and reject an obsolete version or a day that
   has lost confirmation. Keep schedule calculations in Production.
   Render a print-friendly layout with readable type, wrapped notes
   and repeated table headers when a sheet spans pages.
4. Download one PDF with a filename that identifies the project and
   shoot day. Surface export errors in Production so the user can retry.
   Keep the export read-only with no database migration.

## Acceptance checks

- Export a disposable overnight day with call on Tuesday at 22:00 and
  wrap on Wednesday at 10:00. Compare actor calls, scene order and
  look notes in the PDF against the call-sheet preview.
- Check a multi-page schedule with long locations and look notes.
- Verify that unsaved changes, unconfirmed days and a stale saved
  version do not produce a crew-ready PDF. Verify that exporting
  preserves the schedule, screenplay order and shot playback order.
