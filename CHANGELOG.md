# Changelog

All notable changes to Cammello are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/).

## 0.19.6 - 2026-12-20

Working version fix-up (test series).

### Added
- Rename scheme "Event + person": the event is typed once for the whole
  series in its own field (remembered between sessions), the person is the
  caption up to the first comma (profession dropped), and the number counts
  per person from the start number, e.g.
  `Málaga Film Festival 2026 - Ángela Cervantes - 1.jpg`.

### Fixed
- The "Person and event" rename scheme (and the naming button) no longer
  puts the raw `created_during` QID into file names. The event's label is
  fetched from Wikidata in the caption's language (else its `mul` label);
  without a label the event is left out.

### Fixed
- The description check no longer warns about a correct
  `depicts_override=...` line ("looks like a depicts=value tag but uses _").
  The shorter key `depicts` matched first and took the `_` for a wrong
  separator.

### Changed
- The upload log shows how long a file took and the overall speed
  ("(14.8 s, 0.7 MB/s overall)": sending plus Commons processing), so a slow
  connection can be told apart from a slow program.

## 0.19.5 - 2026-12-03

Test version (odd minor).

### Added
- The dropdown name of a campaign now comes from the campaign's JSON
  (`display.headerLabel`; for `{{Template|Title}}` the title argument),
  falling back to the page name.

### Fixed
- The campaign list page is read more forgivingly: every `[[Campaign:Name]]`
  link counts wherever it stands (table, running text, with or without a
  leading colon); HTML comments are ignored. Plain bullet lines are only the
  fallback. The error for a page without campaigns now shows the syntax.

## 0.19.4 - 2026-12-03

Working version fix-up (test series).

### Added
- Campaigns from Commons are read at start (in the background, silent
  offline): new campaigns of the list page are added, campaigns Cammello
  wrote earlier are refreshed - unless you edited the file. A campaign you
  untick or remove does not come back by itself; ticking it again lifts
  that. Remembered in `~/Cammello/commons_campaigns.json`. Not done in tests
  or with `CAMMELLO_WORKFLOWS` set.

### Fixed
- Sign-in loop "HTTP 401 ... Jwt is expired" right after a fresh
  authorization: when the keyring refused to overwrite or delete the old
  entry (seen on macOS), the dead old token pair was read again instead of
  the new one. The new pair is now kept in the settings in that case and
  wins over the keyring entry.

## 0.19.3 - 2026-11-28

Test version (odd minor).

### Added
- Campaigns from Commons: File > "Campaigns from Commons..." reads the list
  page `Commons:Cammello/campaigns` (one campaign per bullet), and each
  ticked campaign is built from its Commons upload-campaign page
  (`Campaign:<name>`): default and automatic categories, the automatic
  wikitext as templates, and a licence other than CC BY-SA 4.0 if it comes
  first. "Created during" and the date come from Wikidata (the item whose
  Commons category, P373, is the campaign's first category - only when
  exactly one item matches). `Uploaded via Campaign:<name>` is added as a
  category when that category exists.
- Each campaign becomes an ordinary file in `~/Cammello/workflows.d/`, so
  sorting, hiding of old ones and editing work as before. Unticking removes
  the file again; a file you made or edited and renamed is never replaced
  or removed. New campaigns need no new Cammello version.

## 0.19.2 - 2026-11-28

Test version (odd minor).

### Added
- Anyone can pass a campaign on: loading a `.cammello` file works again -
  File > "Load workflow from file...", dropping the file on the window, and
  double-click / "Open with" (Windows, macOS) or starting Cammello with the
  file. Cammello shows what the file sets and asks first; the file is stored
  in `~/Cammello/workflows.d/` next to the shipped campaigns. (Taken out in
  0.19.0, put back here.)

### Changed
- A campaign loaded from a file counts as used, so an old one does not drop
  out of the dropdown at once (see 0.19.1).

## 0.19.1 - 2026-11-28

Test version (odd minor). Includes 0.19.0, which was never released.

### Added
- Against clutter: a campaign that is older than a year (by its `date`) and
  that you never picked on this computer no longer appears in the workflow
  dropdown. "Older campaigns..." at the end of the list shows them; picking
  one brings it back for good. Campaigns without a `date` never hide.
- Campaigns you picked before come first in the list, the most recently used
  on top, then the others newest first. A selected or saved campaign is never
  hidden. What was picked is remembered per computer in
  `~/Cammello/workflow_usage.json`.

### Changed
- `release.sh` is generic (macOS and Windows/Git Bash): it reads the version
  from `cammello/constants.py`, derives the notes file name, commits nothing
  and releases exactly what is on `origin/main` (it refuses to run from a
  dirty folder, a folder behind GitHub, or when the tag exists). Tag, GitHub
  release and Wikidata P348 as before.

## 0.19.0 - 2026-11-28

Test version (odd minor).

### Added
- Campaigns. Campaign workflows (one `.cammello` file per occasion, same
  format as `workflows.toml`) now ship with Cammello in `assets/campaigns/`.
  At start they are copied ONCE into `~/Cammello/workflows.d/`: an existing
  file is never overwritten, and a file you deleted does not come back
  (`campaigns_seen.txt` remembers every name that was ever copied). First
  campaigns: Dak'Art 2026 (Dakar Biennale) and Frankfurter Buchmesse 2026.
- The workflow dropdown shows the standard workflows of `workflows.toml`
  first, then a separator, then the campaigns - newest first by the optional
  `date = "2026"`, `"2026-11"` or `"2026-11-24"` in the file (undated last).
- File menu: "Open campaigns folder..." shows `workflows.d`, where a campaign
  is edited or deleted by hand.

### Changed
- Loading a single workflow file through the menu, by dropping it on the
  window or by double-click / "Open with" is gone from the interface.
  Campaigns come with the download instead. (The loader itself stays in the
  code, with its tests.)
- The example files moved from `workflows_examples/` to
  `cammello/assets/campaigns/`.

## 0.18.34 - 2026-11-28

### Fixed
- FTP with IPTC: for a RAW file the .xmp sidecar was sent under the RAW's
  name - the agency received XML instead of the picture. The RAW now goes up
  under its name and its sidecar next to it as `<name>.xmp`; exporting a RAW
  copies its existing sidecar along (rating, develop settings).
- IPTC into a RAW sidecar: person and event were written without XML
  escaping. A name like "Simon & Garfunkel" made the whole sidecar - the
  Lightroom develop settings included - unreadable for the Adobe XMP Toolkit.
  Values are escaped now and read back unescaped; an event stored as an
  attribute is replaced instead of duplicated.
- Sidecars (rating/label and IPTC) are written atomically through a
  temporary file. A full disk or a crash in the middle used to leave an
  empty or truncated sidecar. A sidecar that is not UTF-8 is refused and
  left unchanged instead of being rewritten with replacement characters.
- Rating/label in element form (`<xmp:Rating>2</xmp:Rating>`): Cammello added
  the attribute next to it, the property then existed twice and the XMP
  Toolkit rejected the whole packet. The element is replaced now. Labels are
  escaped, so "&" and quotes no longer break the packet.
- Commons API: transient answers (HTTP 429, 500, 502, 503, 504) are retried
  after 3, 8 and 20 seconds, or after the server's longer Retry-After
  (capped at 120 s). An upload that was retried and then reports "exists" (or
  "no change") counts as stored when the file on Commons is byte for byte the
  local one.
- Files larger than 95 MB are uploaded in chunks; Commons takes at most
  100 MiB in one request, so large TIFFs used to fail.
- Removing GPS data, and writing a new position, used an empty string to
  delete keys - which pyexiv2 does not treat as deleting: the keys stayed in
  the file, emptied. They are deleted now. Writing a position also removes
  the old position's altitude, direction, timestamp and its XMP copy.
- SFTP connects with the configured timeout (before, a host that did not
  answer held the upload until the operating system gave up); a wrong
  password closes the connection; a refused FTP login closes its socket.
- Flickr: an HTML error page in place of the upload answer gives a readable
  error with the HTTP status instead of an XML syntax error.
- IPTC export and FTP: the Commons title used as file name is made safe for
  every platform (":" "?" "\"" and the like become "-", "/" no longer creates
  sub-folders, reserved Windows names get a "_").
- File name, EXIF text and user name are escaped in rich-text labels.
- Upload: when the access token ran out (after four hours) during an upload,
  the request was repeated with an EMPTY file, because the first attempt had
  read the file to its end - the first file after the expiry failed. The file
  is rewound before the retry.
- Gallery page: it is now read through the API with its timestamps and
  written back with them. An entry a colleague added to a shared gallery
  between the read and the write used to be lost without any notice; now the
  server reports the conflict and Cammello reads the page again (up to three
  attempts). A caption can no longer close the gallery tag it sits in.
- Folder export: when an edited picture could not be rendered, the original
  was copied under its own name without a check and overwrote a file of that
  name in the target folder. It is now skipped like any other existing file.
- Folder export and edited upload copies are written to "<name>.part" and
  moved into place, so a copy cut short by a crash or a full disk no longer
  stays behind as a truncated file that later exports skip as "exists".
- Structured data: the same statement twice (a QID entered twice, or once in
  a field and once by the workflow) is sent once.
- Upload: an "exists" warning without a successful result is no longer
  reported as an overwritten file.
- A lower-case "[[category:…]]" in a description is treated as a category
  instead of staying inside |description=.
- The closing dialog of an upload ("Upload complete", the summary, "Details
  in the Log tab") is translated; whether the run was cancelled is no longer
  read from the English beginning of the text.
- Windows: a quote in a volume name can no longer break out of the eject
  command.

### Changed
- Writing IPTC (button and FTP) shows a progress dialog and can be cancelled;
  the window used to freeze for the whole batch. Reading a file's IPTC opens
  it once instead of twice.
- User-Agent of the Commons API and the sign-in names a contact, as the
  Wikimedia policy asks (it already did for Wikidata).
- Internal: invisible characters in sdc.py are written as escapes; the
  title check now names line and paragraph separators too. A duplicate
  translation key is gone.
- Edited upload copies are deleted right after their upload instead of at
  the end of the run - a long batch no longer fills the temp folder.
- Culling view: a cropped picture with annotations is cut out first and then
  painted, instead of painting a second full-size copy (half the memory).
- Internal: the photograph's file page is assembled in sdc.py
  (`build_photo_wikitext`, `collect_categories`), byte for byte as before;
  `set_structured_data` builds its values through one helper.
- Tests: test_keychain_01819 puts the real sign-in settings back after its
  run (it used to wipe the stored user name), and test_edit_0140 no longer
  fails on a machine whose old token slots have already been migrated. New:
  test_qk2_01834.

## 0.18.33 - 2026-10-15

### Added
- Workflows: new section `[workflow.statements]` adds fixed structured-data
  claims to every file uploaded with that workflow, e.g. `P1435 = "Q123"`
  (Q-IDs, several separated by ";" give one claim each) or
  `P856 = "https://example.org"` (any other text is ONE string value). A
  property the dialog's own fields or the EXIF settings already produce is not
  written a second time (the field wins). The value is not checked against the
  property's datatype; Wikibase rejects a wrong one. The load-file confirmation
  lists every statement in full. Item and string values only; dates,
  quantities and coordinates are not supported here.
- Annotations in the culling view, made for screenshots in tutorials: the key
  A (or "Annotate" in the edit panel) draws arrows, ellipses, rectangles and
  translucent highlights on the current picture. Drag on the picture; 1-4
  pick the tool, R/Y/G/B/W the colour (red, yellow, green, blue, white; the
  panel has buttons for both), Shift gives a circle, a square or an arrow in
  45-degree steps. Backspace removes the last one, Shift+A all of them, Ctrl+Z
  steps back; Enter, Esc or A ends the mode. Like a crop they are not burnt
  into the file: they are kept with the picture's edits and drawn into the
  copy that leaves Cammello (upload, folder export), after crop and tone, so
  a white balance never tints them. Line thickness is adjustable ([ and ] or
  the slider in the panel, 0.1-10 % of the long edge); every note keeps the
  thickness it was drawn with, so changing the pen only affects new ones.
  Five neon colours (yellow, green, pink, orange, blue) join the palette: N
  steps through them (Shift+N back), the panel has a swatch for each. At
  most 200 per picture. The edit badge shows in the strip and "Reset all"
  removes them.
- PNG pictures in the culling view (scan, grid, loupe, edits, export). An
  edited PNG stays a PNG, with its transparency and colour profile (a folder
  export is named `<name>_edit.png`); RAW and JPEG still render to JPEG. A
  rating on a PNG goes into an `.xmp` sidecar next to it - a PNG itself is
  never modified. EXIF data of a PNG is not carried into the rendered copy.

## 0.18.32 - 2026-10-14

### Added
- Optional field "Photographer's category" under Author (Author and license
  group, mirrored in Settings): the name of the photographer's Commons
  category, e.g. "Photographs by Harald Krichel". It is added to every file
  of the upload as one `[[Category:…]]` line (deduplicated; brackets,
  braces, pipes and a `Category:` prefix are stripped). Empty = nothing is
  added. Not used by the music workflow. Saved with the settings and the
  settings file; a workflow can hide or prefill it as `photographer_category`.
- "Clear list" button in the MediaWiki toolbar (next to Rename): empties the
  table, e.g. what culling sent over. Files on disk are untouched; it asks
  only when a file has a description of its own.
- The floating edit panel in the culling view can be hidden: a cross in the
  panel, and a pencil in the culling toolbar brings it back. The choice is
  remembered. The keys C, W and +/- keep working while it is hidden.

### Changed
- Rename and F2 in the MediaWiki file table now rename the source files ON
  DISK as well (they only set the Commons target name before). A RAW+JPEG
  partner and the .xmp sidecar with the same name go along. All or nothing:
  an existing target name, a name Windows cannot hold, or two files with
  the same new name stop the whole rename with a message and change
  nothing. Names freed by the batch itself (shifting a numbered series) are
  handled through temporary names. The table, the open culling strip and
  the stored edits/channel marks follow the new paths.
- The Wikitext column of the file table no longer shows what stands under
  "Author and license" (creator, copyright, licence lines): it is the same
  for every file and is still added at upload.

### Fixed
- "Other templates" were uploaded but missing from the Wikitext column of
  the file table. The column now shows them (appended), and follows the
  field while typing. The uploaded text is unchanged.
- "Suggest captions" under the selected file(s) did nothing and said
  "Nothing to fill" when the BASE description already had a caption. It now
  looks only at the file's own fields, so a base caption no longer blocks
  it (categories still skip what the base already has).
- Removing files from the table (Delete, Clear list) now also removes the
  [T] mark of those pictures in the culling strip.
- Login with a saved OAuth token that Wikimedia rejects ("HTTP 401 ... Jwt
  is expired") and that cannot be renewed: the dead token pair is now
  forgotten and the authorization window opens, instead of a raw error that
  returned on every further Login. A fresh token that fails again still
  shows its error (no dialog loop).

## 0.18.31 - 2026-10-13

### Fixed
- OAuth sign-in on Linux (Fedora): "Start authorization" opened no browser.
  `QDesktopServices.openUrl` can silently do nothing there. The link is now
  opened through `xdg-open`/`gio`/`sensible-browser` with the original
  (un-bundled) library environment, then Qt, then `webbrowser`. If none
  works, the dialog shows the authorization link for copying, plus a hint
  to paste the result into the confirmation field.
- `test_0100` / `test_0110` made current (tab list, removed culling FTP
  button; in-memory keyring instead of the sandbox's missing one).

## 0.18.30 - 2026-10-13

### Changed
- The parameters of a workflow file are ENGLISH: `key`, `name`,
  `hide_fields`, `show_fields`, the sections `[workflow.prefill]`,
  `[workflow.set]` and `[workflow.example]`, and field names such as
  `templates`, `categories`, `created_during`, `camera_position`,
  `base_captions`. The generated template, "Add missing workflows" and the
  example file use them. The German spelling of 0.18.29 and earlier
  (`schluessel`, `felder_aus`, `vorbelegung`, `setzen`, `vorlagen`, ...) is
  still read, in the same file and in `.cammello` files, so nothing on disk
  or in the hands of a recipient stops working.
- File menu: "Save base_description", "...to file..." and "Load
  base_description from file..." are translated ("Basisbeschreibung
  speichern" etc.; es, fr, it as well). The tick "incl. selected file" is
  gone; the settings file holds the settings and the base description only.
- The confirmation when loading a `.cammello` file shows every value in
  full (it cut at 90 characters before) and names the fields the file hides
  or shows.

### Fixed
- The 110 px high raw text field of the base description was on screen in
  the NORMAL mode as well: the workflow switch showed the registry field
  `basisbeschreibung` for every workflow. It belongs to expert mode, where
  it replaces the structured fields; in the normal mode it is hidden now.

### Security (QK)
- Loading a `.cammello` file: the bytes that are STORED are now checked
  again (size, UTF-8, TOML, blocks). Before, the file was read a second time
  after the confirmation without a check, so a file replaced in between, or
  one grown past the limit, could be stored. A leftover `.part` file is
  removed on failure.
- `.cammello` file names: Windows device names (CON, NUL, COM1, LPT1, ...)
  are prefixed, since they are reserved with any extension; names are cut to
  80 characters.
- Wikidata labels are open to anyone's edits. In the linked Information
  description a label (subject and event) is stripped of `[ ] { } | < >`, so
  a vandalised label cannot close the `{{lang|1=...}}` template or open other
  wikitext (`captions.wiki_safe`).
- Category suggestions from Wikidata (P373 or label): a name with
  characters a page title cannot contain (`[ ] { } | < > #`, line breaks)
  is dropped instead of being written into `[[Category:...]]`.

## 0.18.29 - 2026-10-13

### Added
- "Suggest captions" under depicts (P180) in the per-file editor of the
  MediaWiki module, for the selected file(s). One press fills, from each
  file's own depicts and the event of the base description:
  - the captions in every configured language (the learned conjunctions
    apply, otherwise the plain "Name, Event"),
  - the Information description for each language with interwiki links,
  - the categories of the depicts entries (Commons category P373, label as
    fallback), added to the file's own categories.
  Only what is still empty is filled: a caption, description or category
  written by hand is never overwritten, so the button can be pressed again
  after changing depicts. One Wikidata request serves the whole selection.
  Nothing is remembered behind the user's back: the conjunctions are only
  stored by the batch dialog "Generate captions", which has the review step.
- `captions.fill_missing`: the Qt-free rule behind it.
- Event workflows: a new section `[workflow.setzen]` in `workflows.toml`
  REPLACES the named fields when the workflow is picked in the dropdown,
  filled or not - for an event the other templates (e.g. the WikiPortraits
  template), the base categories and "created during" in one click.
  `vorbelegung` keeps its meaning (fills only an empty field). `setzen`
  applies only when the user picks the workflow: not at start-up and not
  after "Reload workflows", so fields tuned since are never overwritten. The
  categories of the selected file are never touched, only the base. A fresh
  `workflows.toml` documents the section; an existing file gets a new block
  by hand.
- Workflow files to pass on: a workflow can be sent as a small text file
  with the extension `.cammello` (the same TOML as `workflows.toml`, one or
  more `[[workflow]]` blocks). The recipient loads it with one action:
  menu "Load workflow from file…", dropping it on the window or the file
  list, a double-click (macOS: the bundle now declares the type; Windows:
  "Open with" once, the file is then passed as an argument) or a start
  with the file as argument.
  - Cammello shows what the file sets (marking changes to licence, author,
    creator, source and permission) and asks before anything is stored.
  - The file is copied to `~/Cammello/workflows.d/`; `workflows.toml` is
    never touched. A newer version of the same file name replaces the older
    one, removing a workflow is deleting the file. A workflow key that is
    already taken (own file, built-in, another loaded file) is refused; the
    user's own `workflows.toml` always wins.
  - After loading, the workflow is in the dropdown, selected, and its
    `setzen` and `vorbelegung` are applied.
  - A file is checked first: extension, size (64 KB), UTF-8, TOML, workflow
    blocks. Only registry field names and plain text are accepted, nothing
    in it is executed.
  - Build: `make_bundle_types.py` writes the document type into the macOS
    `Info.plist` in a new step before code signing.
  - `workflows_examples/Frankfurter_Buchmesse_2026.cammello` as a starting
    point.
- New tests `test_suggestcaps_01829.py`, `test_workflowset_01829.py` and
  `test_workflowfile_01829.py`.

### Changed
- In the per-file editor of the MediaWiki module, depicts (with "If no
  depicts" and the caption button) is now the first row of the section,
  above the captions.
- `test_workflow_0150.py`: a workflow entry now also carries `set`.
- Caption languages: the defaults are now en, de, fr, it (were en, de, es,
  fr in the dropdown and a broad set of 14 for "Generate captions"). Both
  "Generate captions" and "Suggest captions" use the four plus every
  language the user added via "Other (ISO code)..." in the caption-language
  dropdown; an added language stays until it is removed with "Remove saved
  language...". Spanish is no longer a default; it can be added like any
  other (a file that already has a Spanish caption keeps it).

- File menu: "Save settings", "Save to file…", "Load from file…" and the
  "incl. selected file" tick moved from the right column to the File menu,
  as "Save base_description", "Save base_description to file…", "Load
  base_description from file…" and a checkable "incl. selected file".
- The per-file "Suggest" button next to Categories is gone: "Suggest
  captions" under depicts adds the same depicts categories. The base
  "Suggest" (event category) stays.
- New workflow field `captions_basis` (felder_aus / felder_an) hides the
  captions of the BASE description - one text for every file, which a series
  of portraits does not want. The built-in Events/Portraits workflow hides
  it; add `"captions_basis"` to `felder_aus` in your own workflows.toml.

- Several files selected: the structured editor now shows ONE merged view.
  A field all files agree on shows its value; a field they differ in (or
  only some have) shows `<mixed>` (captions, depicts, "if no depicts",
  Information texts, categories, free text, ...). Typing over `<mixed>`
  sets the field in every selected file; leaving it alone changes nothing.
  Removing a caption row clears that language in all files. In the
  categories field, keeping `<mixed>` and adding a category adds it to each
  file's own categories; replacing `<mixed>` replaces them everywhere. The
  marker is never written to a file (`sdc.merged_view`, `sdc.MIXED`).
  Expert mode still shows the first file's raw text.
- New button "Clear description" below the editors empties the description
  of the selected file(s) after a confirmation; the base description stays.
- The button "Information from caption" is gone (its job is done by
  "Suggest captions", which writes the linked Information text).

### Fixed
- A conjunction with a connector but an EMPTY "Event form" ended the caption
  after the connector ("Anna bei"): the event was missing in exactly the
  languages that had a conjunction stored. The event's plain label is now
  used as the form, in captions and in linked descriptions.
- Conjunctions typed without blanks ("bei", "at") produced captions like
  "Anna Müllerbei Berlinale": the dialog stored the text as typed.
  `captions.join_tail` now puts a blank before a connector that starts with
  a letter or dash and one between connector and event. Comma and apostrophe
  connectors (", ", "l'") and scripts written without word spaces (ja, zh,
  ko, th, ...) are left as typed.
- "Suggest captions" failed with "Wikidata request failed: 429 Client Error:
  Too Many Requests". Three changes, because the cause cannot be known for
  sure:
  - Every Wikidata call (`wikidata.wd_get_json`) now waits and retries twice
    on HTTP 429 and 503 (the Retry-After time, at least 1 s, at most 6 s)
    before it gives up.
  - "Suggest captions" asks once instead of twice: the Commons categories
    (P373) come from the same `wbgetentities` answer as the labels
    (`captions.commons_categories`).
  - The User-Agent now names the repository and the Commons user page
    (User:Seewolf) as contact, as the Wikimedia policy asks.
  A rate limit that persists shows a plain message ("try again in a
  minute", `wikidata.wd_error_text`) in "Suggest captions", "Generate
  captions" and the category fetch.

## 0.18.28 - 2026-10-05

### Fixed
- Culling grid: scrolling and page jumps in large folders were slow on
  Windows (FastRawViewer builds the same pages at once). Three causes on the
  scroll path, all fixed:
  - The visible range was found by scanning from row 0, one query per row
    above the viewport on every scroll tick. It is now a binary search.
  - Every tick of a scrollbar drag or page jump queued thumbnails for the page
    it passed over, and the queue is first in, first out, so the page you
    landed on waited behind all of them. Scroll ticks are now coalesced (30
    ms), queued thumbnail jobs that are no longer on screen (plus margin) are
    dropped before they run, and thumbnails on screen are decoded before the
    margin.
  - A row that was already decorated and cached was requested again on every
    tick; the cache hit emitted a signal and re-decorated the row each time.
    Settled rows are skipped.

## 0.18.27 - 2026-09-29

### Added
- "New item" next to depicts (P180) in the per-file editor of the MediaWiki
  module: for a person who has no Wikidata item yet. A menu of occupations
  (actor, film director, film producer, screenwriter, musician, singer,
  composer, writer, journalist, politician, athlete, other person) opens the
  new-q5 tool on Toolforge with the properties that fit that occupation -
  for actors IMDb ID, occupation and educated at
  (https://new-q5.toolforge.org/?property=P345%7CP106%7CP69). The tool takes
  no values from the address, so the name from the caption ("X at Y" -> "X")
  is copied to the clipboard. Address and property sets live in the new
  Qt-free module new_person.py. Only https addresses reach the browser.

## 0.18.26 - 2026-09-27

### Added
- Templates in the WRONG FIELD are caught before the upload starts. A licence
  template outside the "License" field, a page template ({{Do not crop}},
  {{WikiPortraits …}}, {{Location …}} …) inside a field that becomes an
  {{Information}} parameter (author, source, permission, other fields), a
  category in one of those fields, a language template {{xx|1=…}} in "Other
  templates", and templates or links in an SDC caption are listed field by
  field with where they belong. "Fix first" (the default) stops the upload,
  "Upload anyway" goes ahead. The rules are Qt-free in
  sdc.misplaced_template_problems; findings are also written to the log.

### Changed
- The selection frame in grid and filmstrip is blue (#9fd3ff on the dark
  scheme, #0a3a8c on the light one) instead of medium gray. Against the
  medium-gray culling surround the old frame reached only 1.5:1 (dark) and
  1.2:1 (light); the new one reaches 3.2:1 and 3.7:1. The current-image
  frame (white/black) is unchanged.

### Fixed
- The heading "== {{int:filedesc}} ==" now always sits right: the photo path
  writes it directly above {{Information}} (it wrote none before; the music
  path already had one). A filedesc or licence heading TYPED into any field
  is removed, so each heading appears exactly once and never inside a
  parameter.

### Notes
- Ctrl/Cmd-click to add or remove single files already worked in grid and
  filmstrip (Qt ExtendedSelection); it is now covered by a test with real
  mouse events in both views.

## 0.18.25 - 2026-09-27

### Fixed
- Only the language templates {{xx|1=…}} now go into the Information
  |description=. Standalone page templates entered in the description or the
  extra field - {{Do not crop}}, {{WikiPortraits …}} and the like - were
  landing inside |description= next to {{en|1=…}}, where they do not belong
  (Harald's report). They are now hoisted out and placed AFTER the
  {{Information}} block, in the same spot as the global "Other templates",
  and deduplicated - a template entered in both the description and the extra
  field, or also set globally, appears once. Templates nested inside a
  language template, plain prose and links are left untouched, and a
  description with no page templates is byte-for-byte unchanged.

## 0.18.24 - 2026-09-25

### Added
- Structured-data CAPTIONS are generated in every configured language at
  once, from the file's depicts (P180) and created-during (P10408), using
  the labels Wikidata already holds - one wbgetentities call for the whole
  selection. Metadata → "Generate captions…". The conjunction between the
  name and the event ("bei der", "at the") is grammatical, not mechanical,
  so it is learned PER EVENT and PER LANGUAGE and remembered; a language
  without a learned conjunction falls back to the caseless "Name, Event",
  which reads correctly everywhere. A hand-captioned file in the selection
  teaches the rest. The caption is plain text capped at 250 characters (a
  Wikibase label carries no markup); interwiki links (`[[:de:Article|Text]]`
  from the sitelinks) are offered separately, for the Information-template
  DESCRIPTION, never for the caption. The whole rulebook is Qt-free in
  captions.py, so what the preview shows is exactly what is written.
- The default caption languages are en, de, fr, es, it, nl, pt, pl, ru, uk,
  sv, ja, zh, ar - a broad, editable set (QSettings key
  Captions/languages), not "every language Wikidata has".
- Multi-select in the LOUPE view, the same as the grid always had: Ctrl+A /
  Cmd+A selects every image passing the filter, and Ctrl/Cmd-click in the
  filmstrip adds or removes one. The selection drives BOTH rating and the
  three send targets (add to tabs, save to folder, move). Select all sits
  in the Edit menu; it is culling-scoped, so its shortcut is inert on the
  other pages and never swallows a text field's own select-all.

### Notes
- Ctrl/Cmd-click multi-select was already native to the filmstrip (Qt
  ExtendedSelection) and needed no new code; only Ctrl+A did, because the
  strip is focus-less so its built-in select-all could never fire.

## 0.18.23 - 2026-09-25

### Added
- Ctrl+Z takes back RATINGS and COLOUR LABELS, not just image edits. From a
  user's report: "I was doing a lot of rejecting when I accidentally
  bulk-rejected the whole thing which meant I had to redo the whole thing
  again." A bulk action is ONE undo step - rejecting 200 images in one
  keypress comes back in one Ctrl+Z, which is the whole point. Ten steps
  deep, and every image gets its OWN previous value back, not a common one.
- Redo, on the binding Qt picks per platform (Ctrl+Y on Windows,
  Cmd+Shift+Z on macOS) via QKeySequence.Redo rather than a hard-coded
  string.
- A classic Edit menu, right after File, with Undo and Redo. Both entries
  NAME what they would do ("Undo Reject (200 images)"), so the menu answers
  "what would Ctrl+Z do here" without pressing it, and both are greyed out
  while there is nothing on the stack. The page-level shortcuts stand down
  in favour of the menu actions: two owners for one key sequence make Qt
  fire neither.
- The status bar reports every undo and redo by name, and says so when some
  of the images are no longer in this folder instead of silently doing
  less than the label promises.

### Notes
- Renames are still NOT undoable, as before: by the time one would be
  undone it has already touched the file system, which is a different
  problem and needs a different answer.
- An action that changes nothing is not remembered. Pressing the same
  rating twice would otherwise fill the ten slots with no-ops and push the
  step the user actually wants out of reach.
- The bookkeeping (`edits.ActionHistory`) is Qt-free and knows nothing
  about what a step means; reading and writing values stays in the culling
  page. That is what makes the whole of it testable without a window.

## 0.18.22 - 2026-09-23

### Changed
- The sign-in window is down to ONE way in (Harald: "das Programm soll ja
  moeglichst einfach fuer Benutzer sein"). Gone: the copyable
  authorization link with its Copy and Open buttons, the "show the link
  only" switch, and a browser chooser that was built and taken out again
  the same day because it did not work on macOS. Press the button, the
  default browser opens the Wikimedia page, confirm with "Allow" - done.
  The paste field stays for the rare case where the loopback answer does
  not arrive: the code is then in the browser's address bar.

### Removed
- OAuth 1.0a, entirely: `cammello/mw_oauth.py`, the "classic
  authorization" switch, the manual oob code flow with its watcher and
  second loopback server, the request signing in `api.py`,
  `_login_with_stored_oauth` and `verifier_from_input`. The OAuth 2.0
  consumer is approved for other users, OAuth 2 has been the default since
  0.17.0 and has carried the real uploads since; a second signing path
  meant a second set of secrets and a second set of failure modes.
  `LOOPBACK_PORT` (8127, unchanged - the registered callback is compared
  exactly) and `MWOAuthError` moved into `mw_oauth2`, which had been
  borrowing them. The bot password stays as the fallback.
- The status line no longer reads the 1.0a keyring slots at all. A
  leftover pair cannot sign anything in any more, so showing it as
  "authorized" would be untrue - and it saves a keychain prompt.
- `test_oauth_loopback.py`, which tested only the 1.0a flow.

### Fixed
- THE CRASH of 2026-09-23, with the crash log as proof: the authorize
  thread was a CHILD of the sign-in dialog (`parent=self`), and a failed
  attempt left it running - `_on_failure` re-enabled the button but never
  stopped the thread. When the dialog was then torn down, Qt deleted a
  running QThread, which is `qFatal("QThread: Destroyed while thread is
  still running")`, i.e. abort() - not an exception, which is why the log
  ended mid-sentence. The C stack in `cammello_crash.log` shows exactly
  that chain: QLabel mouse release (the login link) -> sipQDialog dtor ->
  deleteChildren -> QThread dtor -> qErrnoWarning -> QMessageLogger::fatal
  -> abort. Three changes: the worker has NO parent any more, every exit
  from the dialog goes through `done()` which stops it, and a thread that
  refuses to stop within two seconds is parked in a module-level list
  instead of being dropped, so nothing ever deletes a running QThread.
- The OAuth 2.0 path was gated on `mw_oauth.is_configured()`, the OLD
  consumer key (QK finding, 2026-08-07): removing 1.0a would have switched
  OAuth 2 off with it. Both places ask `mw_oauth2.is_configured()` now.

## 0.18.21 - 2026-09-23

### Changed
- The two ways of renaming became one. The MediaWiki toolbar carries the
  WORD "Rename" where the tag icon used to be, F2 opens the same dialog,
  and the caption-based schemes that used to sit behind their own icon
  button live inside that dialog. The dialog now opens for a SINGLE row as
  well - it used to start an inline edit there, which put the caption
  schemes out of reach for one file; typing a name directly is still one
  double-click into the cell away.
- Names built from a caption get three controls, the same widget in the
  rename dialog and in the naming button's preview: the caption LANGUAGE
  (English preselected, because a Commons filename is English by
  convention), the ORDER of person and event, and the CONNECTOR between
  them - free text, with the last eight offered as a list. All three are
  remembered, on confirmation rather than while typing.
- "Names from descriptions" stays, menu entry and preview included, and
  its list is now rebuilt live while those three controls are changed.
- BEHAVIOUR CHANGE: the event half of a name now comes from the file's own
  `created_during` field and from nowhere else. Until 0.18.19 it was cut
  out of the caption text, which only worked when the caption happened to
  say "at" - a file without the field now gets a name without an event
  where 0.18.19 would have guessed one. The person half is still cut at
  the "at", so the event does not appear twice.
- The naming logic is pure and lives in `sdc.py` (`name_from_parts`,
  `caption_languages`, `propose_names`), so both ways use literally the
  same code and the whole of it is testable without a window. Collision
  handling sits there too, because it is a decision about the whole
  selection and cannot be made row by row.

- The two date schemes are gone from the rename dialog (Harald): a capture
  date in a Commons filename is noise - the date is in the metadata and on
  the file page anyway. `{date}` survives in the free template.
- The free template's placeholders are explained in a tooltip, on the field
  AND on its caption, with an example. They were documented in a single
  cramped line before, which nobody reads on a field they are typing in.

### Fixed
- `BulkRenameDialog` reached for per-row caption material even when the
  caller passed none, and raised `IndexError` while merely opening - found
  by the existing `test_folder_0160` and `test_langalt_0152`. The caption
  rows are padded to the row count.

## 0.18.20 - 2026-09-23

### Changed
- One icon set for the whole app. All toolbar symbols were drawn by hand
  with QPainter, each one on its own, and it showed: different stroke
  weights, different optical sizes, and two buttons that borrowed the
  platform's own icons (Open folder, Reload) and looked foreign beside
  them. Every symbol now comes from Lucide - single-colour 24x24 stroke
  icons on `currentColor`, the set RapidRaw uses, ISC licence. Only the
  icons in use ship, as SVG files under `cammello/assets/icons/` together
  with their licence; they are inked from the window's own text colour, so
  they stay legible in the light and the dark scheme alike. The hand-drawn
  `pictogram()` stays as the fallback for a build without QtSvg or without
  the assets, so a button is never empty.
- The filter has a ROW OF ITS OWN below the toolbar, opened and closed by
  the funnel. Folding it in place made the toolbar change width and pushed
  the hand-off buttons around; the row keeps the toolbar still. The funnel
  still carries a dot when the row is closed while a filter is active, and
  the state is still remembered between sessions.
- The toolbar labels moved into the tooltips when the buttons became icons
  in 0.18.18, which made the tooltip the label - but they still carried
  whole explanatory paragraphs. They are now the label and nothing else
  ("Ordner öffnen", "Karte auswerfen", "Von Kamera importieren", "Filter
  aufheben", "Ordner neu laden", "Namen aus Beschreibungen"), and tooltips
  are set two points larger with a little padding, because a label wants to
  be read. The dropped explanations go into the manual, not into the bin.

## 0.18.19 - 2026-09-23

### Fixed
- Target filenames with repeated spaces, underscores or non-breaking spaces
  reached Commons unchanged and came back as a 'badfilename' warning whose
  message named no cause - the server only reports what it WOULD have
  stored, and two spaces look like one in a table cell. MediaWiki rewrites
  a title before storing it (Title.php::secureAndSplit), so Cammello now
  applies the same rules first: runs of spaces, underscores and the whole
  family of Unicode spaces collapse to one, writing-direction marks go,
  accents are composed (NFC), and the first letter is capitalized the way
  MediaWiki capitalizes it. Silently - "Anna  Mueller.jpg" is obviously
  meant to be "Anna Mueller.jpg".
- The four things MediaWiki refuses outright rather than rewriting -
  percent sequences, HTML character references, "~~~" and "."/".." paths -
  now produce a message naming the offending piece instead of a server-side
  "invalid title".
- api._explain_badfilename knew only ':', '/', '\\'. It now says which rule
  was hit ("repeated spaces collapse into one").
- The rules were read off pywikibot 11.7.0, whose own comment marks them as
  adapted from Title.php::secureAndSplit; Commons itself was unreachable
  from the build sandbox.
- Keychain prompts at every start: the two pre-0.14 OAuth slots were probed
  on every run, even in installations that never had them, and each probe
  is its own password prompt on macOS. They are now looked for once and the
  answer is recorded, so a later start reads ONE slot instead of three.
- The migration away from those slots deleted them without checking; a
  delete that quietly failed left them in place to be probed for ever. The
  return value is checked now, and the "gone" flag is never set
  speculatively - a wrong flag would hide a real authorization.
- The Settings page read the OAuth 1.0a entries even when an OAuth 2.0
  token was present, although both answers produce the same line.

### Added
- "Names from descriptions": a toolbar button (and Metadata menu entry)
  that builds the target filenames from the captions - person, event, and
  the camera's own number, falling back to a running number. It shows the
  old and the new name per row and writes nothing until confirmed; rows
  without a caption are left alone.
- Two matching schemes in the F2 bulk-rename dialog, which now receives the
  captions alongside the sources, dates and extensions.
- sdc.normalize_title_spacing / title_changes / split_caption /
  pick_caption / name_from_caption, all Qt-free.

### Changed
- camera_number moved from widgets.BulkRenameDialog into sdc, with the
  dialog delegating to it. Two hand-kept copies of the same logic is the
  _ASSIGN_RE mistake.

## 0.18.18 - 2026-09-22

### Changed
- The culling toolbar was too wide. Open…, From camera…, Eject card and
  Clear filter are icon buttons now: 92 px together instead of 455 px. The
  wording moved into the tooltips, and all four actions remain in the menus.
- The filter cluster folds away behind a funnel toggle (remembered): the
  minimum width of the culling pane drops from 2009 px to 1452 px. When it
  is folded AND something is filtered, the funnel carries a dot and says so
  in its tooltip - folding must not hide the reason images are missing.
  Folding is not clearing; the values stay.
- The M mode (number keys set stars or colours) is remembered between
  sessions instead of starting on stars every time.

### Added
- widgets.pictogram(): toolbar icons painted at 4x in the window's own text
  colour, repainted when the colour scheme changes. Qt's standard set has no
  camera, eject or funnel, and a font glyph already failed once in this app.

### Build
- The Linux build collects the libgphoto2 camlibs/iolibs/locale directories
  explicitly, the same gap that produced error -4 on macOS until 0.18.12.
- The CI test job ran 8 of over 60 test files. The full suite now runs as a
  non-blocking step, so unknown failures surface without holding up a
  release.
- Workflow permissions default to contents:read; only the three jobs that
  upload artefacts get write. A "Signaturstatus" step states plainly whether
  the app came out signed and stapled - skipped signing steps used to be a
  silent outcome.
- pip caching in all four jobs.

## 0.18.17 - 2026-09-10

### Added
- The camera picker shows the camera's own previews (GP_FILE_TYPE_PREVIEW,
  so the body sends its embedded JPEG rather than a 45 MB raw). They stream
  in while the dialog is open, VISIBLE ROWS FIRST: scrolling tells the
  worker what is on screen, so a preview arrives after one or two frames
  instead of after everything above it. A missing or broken preview is an
  empty tile, not the end of the run.
- The preview connection is stopped and waited for before the copy starts -
  PTP allows one session, and a second one is error -53. If it does not
  stop within 15 seconds the copy is refused with a message rather than
  attempted.

### Fixed
- Error -53 ("Could not claim the USB device") reached the user raw. It is
  now retried once after 1.2 seconds - the macOS helper usually lets go
  right after it has looked at the camera - and then explained: quit
  Lightroom/Photos/Image Capture/EOS Utility and run killall ptpcamerad.
  In five languages.

## 0.18.16 - 2026-09-10

### Added
- An "Eject card" button next to "From camera…", enabled only while the
  open folder is on a removable volume. It flushes pending ratings, closes
  the folder (a running reader holds file handles, which is what usually
  makes a card "in use"), unmounts, and then checks whether the volume is
  really gone before reporting the card safe - Windows' shell verb reports
  success before the drive disappears.
- Pending ratings that cannot be written stop the eject instead of losing
  work.
- camera.volume_of(), eject_command(), eject_volume(), still_mounted():
  diskutil on macOS, udisksctl on Linux, the Explorer shell verb on
  Windows. None of it could be exercised without a removable volume; the
  command wording and the ordering are what the tests hold.
- _cull_close_folder(): the teardown half of opening a folder, on its own.

## 0.18.15 - 2026-09-07

### Added
- The grid can show time taken and file size under each file name, toggled
  with the i key - the same key and the same state as the EXIF overlay in
  the loupe, so the two views cannot disagree. Off by default.
- CullItem.size, filled by the scan: the same stat that reads the file time
  for ORDER_TIME carries the size, so the line costs no extra file access
  and pressing i reads nothing at all. No EXIF: a screenful of tiles would
  mean a screenful of opened RAW files.
- culling.size_text() and culling.item_info_text() build the line.
- A "Day" selector next to "Order": all days (default) or one of the days
  found on the card, with a count each; today is labelled as today. Single
  choice. A shooting day starts at 4 in the morning, so an evening running
  past midnight stays one day - the same culling.session_day() the camera
  picker uses. It counts as an active filter, the clear switch resets it,
  and reloading the same card keeps the chosen day when it still exists.

## 0.18.14 - 2026-09-07

### Added
- A "Clear filter" switch next to the colour swatches: stars, hide-rejects
  and colours in one go. Disabled while nothing is filtered, so it also
  answers "is anything hidden right now?".
- Opening a folder or reloading a card clears the filter by itself. A
  filter left from the previous card hid most of the new one, with nothing
  on screen to say why.
- camera.suggest_card(): the first mounted volume with a DCIM folder. The
  Open dialog starts there when a card is mounted, otherwise where it
  started last time.

### Changed
- "Move/copy to…" starts at the system Pictures folder and remembers its
  own destination, separately from the folder Open remembers. One key for
  everything meant that after opening a card, Move suggested the card, and
  after a move, Open suggested the folder the pictures had just left.
- constants.stored_dir() / store_dir() hold the lookup once; the three
  folder memories (open, transfer, camera import) differ only in their key.

## 0.18.13 - 2026-09-05

### Added
- Importing from a camera now lists the card first and lets the user pick
  which frames to fetch, instead of copying everything. The picker shows
  name, folder, capture time and size per row, with quick filters for all /
  RAW only / JPEG only / none and a day selector. No thumbnails: a preview
  per frame is a round trip over the cable and the cost could not be
  measured without a camera.
- The destination folder is chosen inside that same dialog and remembered
  under its own key, falling back to the system Pictures folder. It used to
  be asked for up front and prefilled with the last folder opened anywhere -
  which, right after opening a card, was the card itself.
- Files already present in the destination are shown greyed and unticked,
  and no filter ticks them back on, so a second run after a cancelled
  import shows what is left.
- culling.session_day() / day_counts(): a shooting day starts at 4 in the
  morning, so frames after midnight stay with the evening before. One
  implementation, ready for the planned day filter on the card.

### Changed
- _CameraListWorker reads the card; _CameraImportWorker accepts a ready-made
  file list and then does not walk the card a second time. Without a list it
  behaves as it did in 0.18.3.

## 0.18.12 - 2026-09-05

### Fixed
- Importing from a camera failed with "[-4] Error loading a library" in the
  built app: the libgphoto2 driver directories were not in the bundle.
  libgphoto2 opens its drivers at run time from CAMLIBS and IOLIBS, and
  gphoto2/__init__.py only sets those variables when
  gphoto2/libgphoto2/camlibs and .../iolibs exist next to it - which
  --collect-all does not guarantee, because PyInstaller relocates every .so
  out of the package tree. build.yml now adds camlibs, iolibs and locale
  explicitly, with their destination paths.
- camera.py also locates the driver directories itself at start-up and sets
  the variables before gphoto2 is imported, first at the expected paths and
  then by a bounded walk of the bundle. A usable value already in the
  environment still wins, so a system install or a venv is never overruled.
- The build now fails when ptp2 or iolibs are missing from the finished
  .app. The fault was invisible until someone plugged in a camera.
- A crash when switching the colour scheme, found while testing this
  release and older than it: setting a NEW application stylesheet repolishes
  every widget QStyleSheetStyle has ever seen, including ones Python has
  dropped while Qt still has their deletion queued. 0.17.1 stopped setting
  the SAME sheet twice; this flushes the deferred deletions before setting a
  different one. Measured at 14 crashes in 33 runs of test_cullview.py
  before, 0 in 17 after.
- gphoto2 errors reached the user unwrapped as "[-4] ...". Camera.autodetect
  had no handler, and in connect() the port list was built before the try.
  Both go through one translation now: error -4 explains the macOS
  quarantine flag and how to clear it, and the driver paths go to the log.

## 0.18.11 - 2026-09-04

### Added
- "Order" in the culling toolbar: file name (the default, as before) or
  time taken. Remembered. Switching re-sorts what is already open without
  reading the folder again, so ratings and labels survive and the current
  picture stays on screen. The case it is for is a card holding two
  shoots, where 101EOSR5 can be older than 100EOSR5.
- The time is the FILE time the camera wrote, not EXIF DateTimeOriginal.
  It comes out of the directory entry the scan reads anyway - measured at
  3.3 ms against 0.6 ms for 1600 names - while EXIF would mean opening
  every RAW on the card. On a card the two are the same; Cammello's own
  copy and move carry the file time over.

### Fixed
- Opening the DCIM folder itself found nothing (0.18.10). DCIM holds no
  pictures of its own, and the card scope only switched recursion on when
  the folder it found differed from the one being opened. The card scope is
  always recursive now, whatever the subfolders checkbox says.
- The metadata reader keeps its own copy of the item list; its results come
  back as indices, and re-sorting under a running reader would have pointed
  every one of them at the wrong picture.

## 0.18.10 - 2026-09-04

### Changed
- Opening any part of a memory card opens the whole card: the volume, its
  DCIM folder or one of the numbered 1xxEOSR5 folders all end up showing
  every picture on the card in one strip. Those folders are the camera's
  file-numbering housekeeping, not an order the photographer chose. An
  ordinary working folder is still read flat, and MISC and the card's other
  bookkeeping folders stay out. An explicitly given scope - a reload, the
  automatic card open - is never widened.
- With more than one folder in the strip, the status line names the folder
  count and puts the subfolder in front of the file name, the row tooltip
  names the folder, and the log lists them. Nothing of this appears for a
  single folder.

## 0.18.9 - 2026-09-04

### Fixed
- Switching from the culling fullscreen to another program and back left a
  strange-looking window on macOS. The fullscreen is a separate borderless
  top-level window with the image view reparented into it, so the main
  window is left with a hole in its splitter; macOS raises the MAIN window
  when the application comes back, and that hole is what shows. The
  fullscreen window is now put back in front, and back into fullscreen,
  on every application activation, deferred by one event loop turn so it
  does not fight the window manager. A fitted picture is refitted, which
  also covers a screen that changed while the app was away.
- The hole itself is filled with a label saying where the picture went and
  that F or Esc brings it back, so a glimpse of the main window makes
  sense. The activation hook is released when fullscreen ends and on
  shutdown.

## 0.18.8 - 2026-09-03

### Changed
- No editing in fullscreen: crop (C), the white balance pipette (W),
  exposure (plain +/-), undo and reset are refused while the image-only
  fullscreen is up, and the floating edit panel stays hidden. The edit
  panel is not on screen there, so those keys changed pixels blind, and
  they sit right beside the rating keys fullscreen exists for. Ratings,
  labels, navigation, zoom and the view modes are unaffected. A crop in
  progress is cancelled rather than committed when fullscreen starts.
- The zoom is carried across an image change: stepping to the next picture
  while zoomed in keeps the on-screen size and the spot in the picture, so
  a burst can be checked at 100%. A fitted view stays fitted. Entering or
  leaving fullscreen refits a fitted view and leaves a zoomed one alone.

### Fixed
- A screen preview that arrived after the step was only shown when the view
  was fitted, so paging while zoomed in left the view empty.

## 0.18.7 - 2026-09-02

### Fixed
- Files and folders whose name begins with a dot are skipped when a folder
  is read. These were macOS AppleDouble companions: a card that has been in
  a Mac carries "._IMG_0001.CR3" beside every "IMG_0001.CR3", and since
  "._IMG_0001" is a different stem it arrived as an extra, unreadable entry
  rather than merging into the pair. .Trashes, .Spotlight-V100 and
  .DS_Store went the same way. The scan report counts them.

### Added
- "subfolders" in the culling toolbar reads the subfolders of the folder
  that is opened. Off by default and remembered. Pairing is keyed by folder
  AND stem, so IMG_0001 from two DCIM folders stays two entries.
- "open cards" opens a memory card by itself as soon as it is plugged in,
  subfolders and all. On by default and remembered. A volume counts as a
  card when it has a DCIM folder, and that folder is what gets opened.
  Volumes present at startup are not treated as new.
- Reloading a folder keeps the scope it was opened with.

## 0.18.6 - 2026-08-27

### Fixed
- Zooming in with Cmd/Ctrl + "+" no longer jumps far past the requested
  step. Zooming requests the full preview, which arrives moments later and
  is several times wider than the screen preview it replaces (2560 px
  against 8192 for an R5 frame); the swap kept the transform, and since
  what reaches the screen is scale times pixmap width, the picture grew by
  the resolution ratio. The scale is now divided by that ratio and the view
  re-centred on the same relative point, so the picture stays exactly where
  it was. A side effect: the reported zoom percentage becomes truthful.
- A pixel swap at the same resolution (the white balance / exposure path)
  no longer touches the view at all.

## 0.18.5 - 2026-08-27

### Changed
- The culling export button is called "Export…" again instead of
  "Save to…"; the action itself is unchanged.
- "Move to…" now opens a dialog with the target folder, the operation
  (move or copy) and the scope (whole group, or RAW + .xmp sidecar only)
  instead of a bare folder picker. It opens on move + whole group, which is
  exactly what 0.18.2 did, so the narrow scope is always a visible choice.
- The collision rule follows the operation, not the button: a move is
  refused as a whole if any name is already in the target, while a copy
  skips those names and goes on - the source stays where it is either way.
- culling.group_paths() takes a scope argument (SCOPE_GROUP, SCOPE_RAW).
  Without one it behaves exactly as before. An entry with no RAW file still
  yields its one file under SCOPE_RAW; there is no partner to leave behind.

## 0.18.4 - 2026-08-27

### Added
- Double-click in the culling grid opens that picture fullscreen. The image
  view has done this since 0.9; in the grid a double-click did nothing,
  which reads as broken. Leaving fullscreen returns to the grid it came
  from, while E and G still name their own mode.

### Changed
- The background reader for ratings and colour labels now reads in a small
  thread pool and reports in batches instead of one signal per file.
  Measured here: 800 rows updated one at a time cost 0.52 s of GUI thread
  against 0.002 s for the same work in one pass; cold-cache reads of 800
  pairs went from 0.42 s serial to 0.23 s threaded on a local SSD. The gain
  should be larger on a card reader, where per-file latency dominates.
- Rows in the filmstrip and grid are decorated when they come into view
  instead of all of them when the folder opens.
- Three timings are logged when a folder is opened: rows ready, metadata
  pass finished, first screenful of thumbnails complete.

## 0.18.3 - 2026-08-27

### Added
- "From camera…" in the culling module: copies pictures straight off a
  connected camera into a folder and opens that folder. Canon bodies speak
  PTP over USB, so the card is never mounted as a volume or a drive letter
  and "Open…" has nothing to point at. Meant as the backup when no card
  reader is at hand - a reader is considerably faster.
- Nothing in the target folder is ever overwritten. A name that is already
  there with the same size counts as already imported and is skipped, which
  makes an interrupted import resumable without a journal; a name that is
  there with a different size is reported as a clash and left alone.
- Every file is fetched to "<name>.part" and renamed on success, so a
  cancelled transfer cannot leave a short file that the next run would
  mistake for a finished one. The camera's timestamp is kept.
- New module cammello/camera.py (Qt-free) with the platform backends and
  the planning logic; new test suite test_camera_0183.py.
- The progress dialog can learn its total after it has opened
  (UploadProgressDialog.set_total/set_detail) - the number of files is only
  known once the card has been walked.

### Notes
- macOS (Apple Silicon) and Linux only for now. libgphoto2 has never been
  ported to Windows, where the way in is the Windows Portable Devices API;
  that backend is written in a later version against real probe output
  rather than guessed COM signatures, and the button says so meanwhile.
- The Intel macOS build is deliberately built without gphoto2: the x86_64
  wheel is macosx_15_0 and would raise that build's minimum macOS from 13
  to 15.

## 0.18.2 - 2026-08-20

### Added
- "Move to…" in the culling module, next to "Save to…". Moves the
  selected entries into a local folder and always takes the WHOLE group -
  RAW, JPEG and .xmp sidecar together, ignoring the pair selector. A copy
  may take half a pair because the original stays put; a move may not.
- Nothing in the target folder is ever overwritten: if any name is
  already there the move is refused as a whole and the names are listed,
  because a half-moved group is worse than one that did not move.
  Moving into the folder that is currently open is refused as well.
- Unlike "Save to…", a move never exports a rendered "<stem>_edit.jpg" -
  the original travels, so a RAW does not lose its partner.

## 0.18.1 - 2026-08-19

### Changed
- The music fields are split between the whole set and the selection.
  Recorded by, recording technique, source template, licence of the
  recording, instrument, period, country and other versions stay with the
  delivery; composer, year of death, year of composition, work and the
  licence of the composition move to the per-file description editor. One
  delivery is normally one performer on one instrument from one source,
  but the pieces on it have different composers.
- The five selection fields are SD_KEYS, so they get the per-file
  machinery that depicts already had: stored in the description cell,
  editable for several selected files at once, and the per-file value
  wins over the base value. An EMPTY selection field does not erase the
  batch value.

### Fixed
- sdc._ASSIGN_RE, which decides which lines are NOT free text, listed its
  keys by hand and had drifted: coordinates and object_coordinates were
  missing, so those lines were read as structured data AND left behind as
  free text, and every round trip through the editor duplicated them. It
  is built from SD_KEYS now and cannot drift again. Found because the
  music fields inherited the fault the moment they became SD_KEYS.

## 0.18.0 - 2026-08-19

### Added
- Music workflow for audio uploads of other people's recordings. New
  module music.py builds the file page: an author line with ROLES
  (composition / recording) instead of a single author, a licence section
  with one bullet per rights layer, and audio categories generated from
  the fields. Thirteen new fields (composer, year of composition,
  composer's year of death, recorded by, recording technique, source
  template, both licences, instrument, period, work, country, other
  versions) in a "Music and audio" box that only the music workflow
  shows. Harald's Mendelssohn file description (organ sonata op. 65 no. 5,
  recorded by Wolfram Syre) is the specification and is reproduced
  character for character by test_music_0180.py.
- Generated categories are CHECKED against Commons before they are used
  (new api.existing_pages, one query for the whole batch); a name Commons
  does not have is skipped rather than becoming a red link on every file.
  A failed check adds nothing and never fails the upload.
- Missing built-in workflows are offered at startup. load() reads the
  user's file OR the built-ins and never merges them, so a workflow file
  written before a built-in existed never learned about it - which is why
  the music workflow did not appear for anyone who already had a file.
  Cammello now asks once, appends the missing entries (existing text
  untouched, a copy kept as workflows.toml.bak) and remembers a "never
  ask again" per workflow.
- workflows.toml understands `felder_an`, the counterpart of
  `felder_aus`, for fields that are off by default. Without it the
  thirteen music fields would have appeared in every workflows.toml
  written before they existed, since `felder_aus` is an exclusion list.

### Changed
- The music workflow writes a layout of its own, deliberately different
  from the photograph one and only there: a `{{int:filedesc}}` heading,
  `{{int:license-header}}` without surrounding spaces, |source= before
  |author=, empty |permission= and |other versions= kept rather than
  dropped, and |other versions= instead of |other fields=. The photograph
  path is untouched and produces byte-for-byte what 0.17.1 produced.
- workflows.is_hidden() now answers through hidden_fields() instead of
  reading the raw exclusion list, so a field kept away by NOT being
  switched on counts as hidden - it did not before, and the UI and the
  query disagreed.

## 0.17.1 - 2026-08-18 (test series)

### Fixed
- Crash (SIGSEGV) when a second window is created or the colour scheme is
  switched. Every MainWindow re-applied the application-wide stylesheet,
  even when it was unchanged; QApplication.setStyleSheet() makes
  QStyleSheetStyle repolish every widget it has ever seen, and a widget
  destroyed in the meantime turns that walk into a dangling-pointer
  dereference. Confirmed under gdb in updateObjects(). The sheet is now
  only set when it actually differs. This is what made the CI test job
  abort with exit 139 from v0.17.0 on, so no binaries were built.
- release.sh survives a half-finished run: with everything already
  committed, `git commit` no longer aborts the script under `set -e`
  before it gets to tagging.

## 0.17.0 - 2026-08-06 (test series)

### Added
- Sign-in via OAuth 2.0 with PKCE as the default path (new module
  mw_oauth2.py, non-confidential client - NO client secret ships with the
  app any more, only the public client id). Bearer authentication in
  api.py with automatic refresh: an expired access token (they die after
  four hours) is renewed once via the refresh token and the failed
  request retried; the server rotates the refresh token on every renewal
  and the stored pair follows. The classic OAuth 1.0a path and the bot
  password remain selectable in the sign-in dialog; existing 1.0a
  authorizations keep working.
- The loopback catcher validates the OAuth state, so a stray or forged
  redirect cannot inject a foreign authorization code. Pasting the
  address-bar line remains the manual fallback.

## 0.16.2 - 2026-08-05

### Changed
- The FTP password and the Flickr secrets (API secret, OAuth token pair)
  now live in the OS keyring where one is available - the same store the
  MediaWiki login has used since 0.11. Existing plaintext values migrate
  automatically on first use; without a keyring backend everything works
  as before. The FTP checkbox keeps a neutral label; its tooltip
  explains the rule (asking the keyring just to label a checkbox would
  cost a macOS prompt at every start).
- The edit panel's dragged position survives a restart (stored as a view
  fraction, so a different window size keeps it in the same relative
  spot). Double-click still returns it home and clears the stored value.
- Start-up log: the Features line reports rawpy alongside pyexiv2; the
  update dialog only opens https URLs (anything else falls back to the
  releases page); folder scanning uses scandir; four orphaned
  translation keys removed; the log says "directory" like the UI does.

## [0.16.1]

### Added
- The workflows are an editable text file: `workflows.toml` in the user
  directory next to the log, created from a commented template on first
  start and never touched again, so it survives updates. A new workflow is
  a new `[[workflow]]` block; `felder_aus` hides fields, `vorbelegung`
  fills an empty field, `beispiel` sets nothing but the grey placeholder.
  Deliberately NOT under assets/: a built Cammello unpacks that fresh on
  every start, so an edit there would be gone at the next launch.
- File > Open workflow file... and File > Reload workflows.
- The last module is called "Uploads" and carries a Wikimedia Commons
  group with its own upload button; the button in the MediaWiki module
  stays. The list selection is carried over to the table and the ordinary
  upload runs, so every check that button does applies here too.
- A filter bar at the head of the image column: rating, colour label and
  channel. It drives the SELECTION instead of hiding anything - what does
  not match stays visible, lightly greyed. Lightroom semantics: stars are
  a ">= n" threshold, colours and channels are OR within their group, the
  groups combine with AND.
- The generated template lists every available field name, produced from
  the registry in the code so it cannot drift.

### Changed
- Field visibility is driven by field NAME instead of two hard-coded
  booleans, so any field can be hidden - not just the coordinates and the
  event. The list is an exclusion list: a field a later version adds shows
  up on its own.
- Presets are no longer limited to the templates and the base description;
  a workflow can preset any text field.

### Fixed
- Windows build: pyexiv2 is capped below 2.16. Version 2.16.0 (released
  2026-08-02) crashes PyInstaller's dependency analysis on Windows with an
  access violation while importing `pyexiv2.lib`. Mac and Linux are not
  affected.
- A file that cannot be READ from the local disk (an offline cloud
  placeholder, a disconnected drive, removed media) now reports the LOCAL
  PATH and the reason instead of letting a bare OSError escape as a
  traceback that named the Commons target - a file that does not exist on
  the user's disk. Cammello test-reads one byte before each upload.
- When the unreadable file sits on a network or removable drive, the
  message says so and suggests copying it locally. Only then - adding files
  from such a drive is not warned about, because it usually works.
- Such files are marked `unreadable` rather than `failed`, so a resume
  offers them again once they are available; genuine rejections are still
  skipped. The run summary and the resume dialog both say how many there
  were.
- With a filter active, an empty selection no longer means "all files":
  a filter matching nothing would otherwise have handed the whole list to
  the upload.
- A broken or unreadable workflow file falls back to the built-in
  workflows and reports the reason (with line and column) instead of
  failing silently.

## [0.16.0] - 2026-07-29

### Added
- The update check leads to the download page: a button opens the release
  instead of printing an address to retype.
- Bulk rename works by picking a naming scheme, the way Photos and
  Lightroom do, with a live example and only the inputs that scheme needs.
  One of the schemes keeps the camera's own number - the digits the source
  file name ends with.
- "Open directory..." in the MediaWiki toolbar loads a whole directory into
  the table without going through the culling module: top level only,
  uploadable extensions only, with a progress dialog that can be cancelled
  and a question before more than a thousand files.

### Changed
- Test and working versions are told apart by the MINOR number, the digit
  behind the first dot: odd is a test version, even a working one. So
  0.15.x was a test line and 0.16.x is a working one.
- How many of the camera's trailing digits a rename keeps is no longer a
  setting: it is derived from the selection as the largest run every
  selected file can supply, clamped to 3-6 digits. The spin box is gone.
- "Add language" preselects the first language that has no row yet instead
  of handing out English every time.

### Fixed
- The dock icon on macOS was square while the app ran. The bundle icon has
  been correctly rounded since 0.14.2, but the running app replaced it
  with the un-rounded source.

## [0.15.2] - 2026-07-29

### Added
- Alt text per language, uploaded as the "alt text" statement (P11265).
- An update check: once a day at startup and on demand from the Help
  menu. An even final digit means stable, an odd one experimental.
- Switching workflows now offers to clear fields the new workflow hides -
  hidden values would otherwise still be uploaded.

### Changed
- The gallery is one field again: the base description holds the FULL
  gallery page name, and the separate prefix setting is gone.
- The first workflow is now called "Events/Portraits".

### Fixed
- Language codes with a script or region part (ms-Arab, zh-Hant, pt-BR)
  were rejected and, worse, silently dropped when a description was read
  back. Reported by a user uploading Malay captions in Jawi script.
- The red dot on depicts stays away when the override below says there is
  nothing to link, and it now appears reliably: the marks are refreshed
  where the editor is loaded, not only when a field's text changes.
- Committing the editor after the file list had been replaced raised a
  RuntimeError and aborted the program.

### Removed
- The HTTP timeout field. The value still applies and a stored one is
  still honoured; only the input is gone.

## [0.15.1] - 2026-07-28

### Added
- The red dot now also marks per-file fields that are still empty: the
  categories, depicts, the caption and the Information text.
- A file needs at least one CONTENT category. Meta categories - who took
  it, which project it belongs to, maintenance buckets - do not count.
  The patterns live in `cammello/assets/meta_categories.txt` and can be
  edited without touching the source.

## [0.15.0] - 2026-07-28

### Added
- Second workflow "Buildings and Landscapes" beside "Event with portraits",
  switched from a dropdown next to "Ignore warnings". It presets templates,
  categories and structured data and shows only the fields the workflow
  needs; expert mode always shows everything.
- Position of the depicted object as a second coordinate, kept apart from
  the camera position: `{{Object location dec}}` in the wikitext and
  P9149 in the structured data (the camera keeps `{{Location dec}}` and
  P1259). Optionally fetched from the Wikidata item under "depicts".
- Location column in the file table, both coordinates under each other.
- Location menu: read the position from the file (sidecar first, EXIF
  second), match a GPX track, or clear all location data.
- GPX matching dialog with a preview of every match before anything is
  written; the camera clock offset is preset from the system time zone and
  stays editable, the maximum time gap is adjustable.
- Coordinates are written into JPEG and TIFF files and can be removed from
  them again - all GPS fields, EXIF and XMP. Place names are kept, RAW
  files are never modified.
- Sublocation in the IPTC module.
- Undo for the image edits (Ctrl+Z / Cmd+Z), 50 steps.
- Capture settings go into the structured data at upload: exposure time,
  f-number, ISO, focal length, capture date, media type, and the camera
  (and lens) as a Wikidata item when the EXIF string maps to exactly one.
  "Own work" additionally sets P7482.
- A red dot marks strongly recommended fields that are still empty; the
  "Author and license" group starts collapsed.

### Changed
- Crop, exposure and white balance now reach the UPLOAD. Until now they
  only applied to the culling export and the original went to Commons.
- The culling background is a neutral grey that follows the colour scheme.
- The pipette replaces the mouse pointer while sampling.
- The start screen stays for four seconds and is centred on the window.

### Fixed
- Previews that arrived late or not at all: a queued preview can be raised
  to a higher priority, a lost one is asked for again, and a failed decode
  is reported instead of only logged.
- Hiding a field left its form label standing.
- Wikidata lookups no longer freeze the window; they run in the background
  with a cancel button.
- Sidecar files are read with a size limit.

## [0.14.3] - 2026-07-25

### Fixed
- The start screen did not appear on macOS: it drew rounded corners on a
  transparent pixmap and asked for WA_TranslucentBackground to keep them,
  and it re-set the window flags after construction. The card is now opaque
  and rectangular, and the flags are left as QSplashScreen sets them.
- The start screen was closed as soon as the main window was up - a few
  hundred milliseconds on a fast machine. It now stays for at least 1.5
  seconds, and the log records whether it was shown.

### Added
- `make_icns.py`: builds the rounded macOS icon set locally. The same
  rounding lives in the CI workflow, so an .app built anywhere else never
  got it.

## [0.14.2] - 2026-07-25

### Added
- Live preview of white balance and exposure in the culling view, using the
  SAME lookup tables as the export, so the screen and the uploaded copy
  agree. numpy fast path with a pure-Python fallback; debounced on key
  repeat, immediate on an image change.
- The floating edit panel can be dragged anywhere in the view (grab any
  non-button area). Its position is kept as a fraction of the view, so it
  survives resizing and fullscreen, and is always clamped inside. A
  double-click on the background resets it to the top-right corner.
- The crop key legend is shown in the edit panel while cropping.
- A drawn start screen (NEW MODULE `cammello/splash.py`) carrying the app
  icon and the WikiPortraits wordmark, replacing the black window the
  application used to open with. The wordmark also appears in the About
  dialog. Both sit on a light band because the lettering is near-black.

- An interrupted upload batch can be resumed (NEW MODULE
  `cammello/upload_journal.py`). A crash-safe journal in ~/Cammello records
  the state after every file, written atomically, and carries the complete
  rows so a resume does not need the table. A file that was in flight when
  the process died is checked against Commons instead of being uploaded
  blindly a second time; gallery entries collected before the interruption
  are carried over and written once. Offered at start-up and via
  Upload → Resume interrupted upload.

### Fixed
- The white-balance pipette sampled the DISPLAYED image; with the new
  preview active, a second measurement would have been taken on already
  corrected pixels and applied the correction twice. It now reads the
  untouched source image, mapping through an active crop.
- macOS app icon corners: macOS does not round icons itself, so the build
  now masks the artwork with a superellipse (n≈5) on Apple's 824/1024
  grid. The same shape ships as `icon_rounded.png` for the splash and the
  About page.

## [0.14.1] - 2026-07-25

### Fixed
- Crop applied to EXIF-rotated JPEGs cut the wrong region: the culling view
  shows images upright, the export applied the normalized crop box to the
  unrotated pixels. The export now rotates upright first and resets the
  orientation tag in the passed-through EXIF.
- Rendered edits of RAW files lost the entire camera EXIF (date, camera,
  GPS); it is now taken from the RAW's embedded preview JPEG.
- F2 rename refused pure case changes on case-insensitive file systems
  (macOS default) and accepted Windows-reserved names (CON, NUL, …) or
  names ending in a dot/space; both fixed.
- Opening a culling folder no longer raises AttributeError when the culling
  module is disabled (missing pyexiv2).

### Added
- Target filenames are validated BEFORE upload: ':', '/' and '\' are
  forbidden in MediaWiki FILE names ($wgIllegalFileChars) and were silently
  replaced with '-', failing every file with a terse `badfilename` warning.
  The per-row error now names the offending character(s). A server-side
  `badfilename` warning, should one still occur, is explained the same way.

### Changed
- Exposure and white balance render in ONE combined LUT pass (one sRGB
  quantization instead of two).
- Persisting edits is debounced (400 ms) instead of a full settings flush
  per sixth-stop keypress; folder change, rename and shutdown still flush
  immediately.
- FTPS is the default protocol for fresh FTP configurations.

## [0.14.0] - 2026-07-24

### Added
- A floating edit panel in the top-right corner of the culling view, holding
  the ad-hoc edits in one place: crop, white balance and exposure, with the
  current state visible at a glance. It is a child of the view, so it
  travels into fullscreen and never lands behind the window.
- White balance with the pipette (W). Click a spot that should be neutral
  grey or white; the gains are computed in linear light, so the cast is
  removed rather than reduced. Green is the reference, a spot too dark to
  judge is refused.
- Exposure in sixths of a stop with + and -, shown as "EV +4/6". Ctrl/Cmd
  with + and - remain the zoom shortcuts.
- F2 renames the picture ON DISK. A RAW+JPEG pair and any .xmp sidecar are
  renamed together, and the path-keyed records (crop, white balance,
  exposure, channel marks) move with them. An existing name is refused, and
  a failure puts every already-renamed file back.
- File and folder dialogs start where you last were; with nothing
  remembered yet, in the system's Pictures folder.

### Changed
- The crop legend spells the ratios out: "1 free · 2 3:2 · 3 4:3 · 4 1:1 ·
  5 16:9 · 6 5:4 (same key again = rotate)".
- The culling view now SHOWS the applied crop. Pressing C brings the full
  frame back so the box can be pulled outwards again, Esc restores the
  stored crop.

### Fixed
- Unlocking the stored OAuth authorization costs one keyring prompt instead
  of four: both halves live in a single keyring entry, and secrets read once
  are kept for the life of the process. Installations with the two older
  entries are migrated on first use.

## [0.13.0] - 2026-07-24

### Added
- Geodata. The camera position is read from a file's EXIF when it is added
  and published in both halves: {{Location dec}} in the wikitext and the
  "coordinates of the point of view" statement (P1259) in the structured
  data. The per-file section shows the position in a "Coordinates" field
  that can be edited, cleared or re-read with "from EXIF"; automatic
  reading can be switched off in the upload settings.
- Non-destructive cropping in the culling view. Press C on an image to draw
  a crop with a rule-of-thirds grid and eight handles; number keys 1-6 pick
  an aspect ratio, and pressing the same key again flips it between
  landscape and portrait (3:2/2:3, 4:3/3:4, 16:9/9:16, 5:4/4:5; 1 is free,
  4 is square). Enter applies, Esc cancels, Shift+C removes. The resulting
  pixel size is shown while cropping, a scissors badge marks cropped files
  in the filmstrip, and the toolbar's mode label becomes a key legend for
  as long as crop mode is on.
- Crops are stored per file and never touch the original. They are applied
  when a file LEAVES Cammello: the culling folder export writes a rendered
  "<name>_edit.jpg" copy for edited files and a plain copy for the rest.
- New module edits.py: the per-image edit store (crop and, from a later
  slice, exposure) with a JPEG renderer that crops and adjusts exposure in
  linear light while preserving EXIF.
- The manual is linked from the Help menu (F1). It opens the on-wiki page
  in the current UI language - one page per language, the same five as the
  interface itself. An unknown language falls back to the English page.

### Fixed
- A gallery page is never overwritten because of a server hiccup. Reading
  the page now distinguishes "does not exist" (HTTP 404) from "could not be
  read" (anything else); a failed read aborts the gallery edit instead of
  treating the page as new and replacing a grown gallery with the current
  session's files.
- When the target page exists but has no gallery yet, a COMPLETE gallery
  block is appended. Previously only the file lines and a closing tag were
  written, leaving the filenames as plain text after a stray </gallery>.
- The gallery page title is assembled cleanly from prefix and suffix. You
  never type the separator: exactly one slash is inserted, and a leading
  slash on the suffix, a trailing one on the prefix, doubled slashes,
  surrounding whitespace and spaces around an inner slash are all absorbed,
  so no "//" can reach Commons as part of a page title.
- Cropping no longer crashes when resizing the box by a handle on stricter
  PyQt5 builds: the image rectangle is a QRectF, so it never mixes with the
  integer QRect that a polygon bounding box returns.
- The area outside the crop box dims transparently instead of rendering as
  solid black.

## [0.12.14] - 2026-07-20

### Changed
- License and copyright status are dropdowns: CC0 1.0, CC BY 4.0 and
  CC BY-SA 4.0 for the license template and for the structured license
  (P275), plus "copyrighted" for the copyright status (P6216). Picking a
  license in either license dropdown sets the other one to the matching
  value, so template and P275 item cannot disagree. All three fields stay
  editable - unusual licenses can still be typed.
- The copyright status offers all three relevant values with their
  meanings: Q73566113 (available under a Creative Commons license, the
  default), Q50423863 (copyrighted) and Q19652 (public domain).

## [0.12.13] - 2026-07-20

### Changed
- The tooltips of the Wikidata fields now LEAD with their property number
  (P180, P10408, P170, P275, P6216), so a property can be looked up
  without knowing which field it belongs to.
- They also explain the double concept behind Commons: author and creator
  (P170), license template and license (P275), caption and Information
  description are the SAME fact stored twice - once as wikitext, once as
  structured data. Each tooltip names its counterpart and says which half
  it is.

### Added
- Tooltips on the caption and description fields of the captions editor.
- Tooltips on the three MediaWiki section headings, saying how far each
  section reaches: settings that stay the same forever, one upload
  session, one picture.

## [0.12.12] - 2026-07-20

### Fixed
- No keychain access at application start. Building the window used to
  read the BotPassword and both OAuth tokens from the system keyring -
  on macOS up to four keychain prompts before the user did anything.
  The BotPassword field now loads when the BotPassword dialog opens, and
  the OAuth status is checked when the Settings window opens; signing in
  reads the tokens as before. An untouched, never-loaded password field
  is no longer saved on close (saving it would have deleted the stored
  secret).

## [0.12.11] - 2026-07-19

### Fixed
- Bundled apps (macOS .app) lost pyexiv2 - and with it the IPTC, FTP and
  Culling tabs. 0.12.9 made the pyexiv2 import lazy, which also hid it
  from the app bundler's static analysis, so rebuilt bundles no longer
  packaged the module. A compile-time-visible import keeps it in every
  bundle, and the presence probe now falls back to a real import when the
  path finders are blind; the Features log line names which probe decided.
- The log window asks Qt for the system fixed font instead of the family
  name "Monospace", which does not exist on macOS (font-alias warning at
  startup).

### Added
- Tooltips in the MediaWiki module that explain what BELONGS in each
  field: expected format, a concrete example, and where the value ends up.
  Covered are the Wikidata fields (depicts, created during, creator,
  structured license and copyright status - including what the cryptic
  defaults Q18199165 and Q73566113 mean), the upload settings (author,
  source, permission, license template), the depicts override, categories
  and the gallery suffix. The row labels answer too. Tooltips only -
  nothing was added to the layout, nothing moved, nothing appears until
  the pointer rests on a field.

## [0.12.10] - 2026-07-19

### Changed
- The remaining combo boxes on SCROLLABLE pages ignore the mouse wheel,
  like the language fields since 0.12.8: color scheme and language in the
  settings, the FTP protocol, and the Flickr license. Combo boxes in
  toolbars keep their wheel - there is nothing to scroll there.
- Opening a folder in the culling module logs one line explaining the scan
  (names listed, picture files, skipped extensions, RAW+JPEG pairs), and
  the status bar shows the folder name.

### Removed
- Dead code found by a full source check: the read of the removed Log
  feature flag, a local import shadowing the module imports, unused
  imports in the caption editor and the EXIF reader.

### Fixed
- Three sidecar/XMP read sites open their file via a context manager, so
  the handle is released promptly on every interpreter and error path.

## [0.12.9] - 2026-07-18

### Changed
- **Card scans read a fraction of the data.** The rating/label scan used to
  read up to 4 MB from the head of every JPEG; it now starts with 192 KiB
  (where cameras put EXIF and XMP) and only climbs to 4 MB - and then the
  whole file - when the XMP block was not found. Measured ~20x less I/O on
  typical camera JPEGs; on a 3000-image card that is roughly 0.6 GB pulled
  off the reader instead of 12 GB. Files with the XMP anywhere, and files
  without any, still read exactly as before.
- **pyexiv2 no longer loads in the GUI process.** All exiv2 work has run in
  the crash-isolated helper since 0.12.6, but three module-level imports
  still loaded the native library into the main process at startup - the
  very thing that architecture exists to prevent. The feature gate now
  checks that the module is installed without importing it, the helper
  imports it on first use, and a dead import in the preview module is gone.
  Startup is ~0.2 s faster; a broken pyexiv2 installation now surfaces at
  the first metadata access (with a clear message) instead of at startup.

### Removed
- Dead code found by a lint pass in the touched modules: an unused
  buffer in the RAW bitmap fallback and two unused imports.

## [0.12.8] - 2026-07-18

### Changed
- **One sign-in window, reached from both sides.** The "not signed in" link
  on the MediaWiki page and the button in Settings now open the same
  window. Previously the link fell through to the bot-password dialog
  whenever no OAuth token was stored, so a user who had never authorized was
  sent down the fallback path by the more prominent entry point.
- The bot password is the fallback INSIDE that window; Settings keeps the
  authorization status, "remove authorization" and an entry to edit the
  stored bot-password credentials.
- Authorizing signs you in immediately - no second click on Login.
- With an authorization already stored, the link still signs in silently:
  no window that only says you are already authorized. The Settings button
  always shows it (re-authorize, switch account).

### Changed
- Section headings are neutral and maximal-contrast: white on the dark
  scheme, near-black on the light one, instead of a blue accent.
- The FTP / Flickr sections use the same heading as everywhere else and
  fold away; they start expanded and the state is not remembered.
- IPTC: the constant creator / rights / contact block moved from a
  full-width band above the page into the right column, next to the file
  list and above the per-file fields.
- The collapse arrows of every section are a clear glyph in the heading
  colour instead of the platform style's small grey triangle.

### Fixed
- Section headings are legible again: a much stronger accent colour, chosen
  per colour scheme - the single mid blue of 0.12.7 nearly vanished on the
  dark background - plus weight and a size a step above the body text
  (a factor of the UI font, so headings follow it when you change it).
- The mouse wheel no longer changes the language combo boxes. Scrolling the
  MediaWiki page with a touchpad kept landing on "Other (ISO code)…" and
  popping up the code dialog; the wheel now scrolls the page instead.
- Both option boxes in the sign-in window ("show the link only" and
  "confirm manually") start unchecked every time. They used to remember
  their last state, so a single manual sign-in kept the dialog in manual
  mode indefinitely.
- Refreshing the OAuth status no longer raises in builds without a
  configured consumer, where the status widgets are never created.

## [0.12.7] - 2026-07-18

### Changed
- **Rejected images stay visible** (greyed out, red ✕) instead of being
  filtered away; the checkbox is inverted and now reads "hide rejects".
  An active star filter still hides them - a reject has no star count.
- Module strip: every title is bold at all times, the active one is set
  apart by colour alone. The width no longer changes when switching, so a
  title cannot be clipped.
- One button look across all pages (the MediaWiki style): the chrome for
  QPushButton and QToolButton lives in the application stylesheet; the
  Upload button's accent style is a property instead of an inline sheet.
- Section headings are quieter: accent-coloured text with a thin rule
  instead of a filled blue badge, and they scale with the UI font.
- The UI font is one point larger.
- Manual OAuth confirmation accepts the complete callback address from the
  browser - including the one from a failed 127.0.0.1 page - and reads the
  verifier out of it. A plain code still works.

### Fixed
- Ratings are clamped to the valid range (-1…5) when read, and an
  out-of-range value is logged with its raw XMP string; all star rendering
  goes through one bounded helper. Fixes an endless row of stars on a file
  whose XMP claimed an absurd rating.
- Greyed-out menu entries render correctly in Windows dark mode: Fusion is
  now used on Windows even in "system" scheme (the native style paints menu
  items itself and ignores the stylesheet), with explicit disabled palette
  roles.
- The OAuth authorization flow is instrumented - start, mode, link, bind
  result, callback arrival, timeout, success, failure and cancel all reach
  the log. Previously a failed sign-in left no trace at all.
- **Manual sign-in starts the loopback server too.** It used to request an
  'oob' callback and start no server; with a prefix-registered consumer the
  wiki redirects to the registered callback regardless, so the browser hit
  127.0.0.1 with nothing listening (ERR_CONNECTION_REFUSED). The manual
  mode now listens as well and completes on its own when the redirect
  arrives - pasting stays available as the fallback, and a true 'oob'
  request is used only when the port cannot be bound.
- The wait for the browser is 600 s (was 300 s), and its expiry is logged.

## [0.12.6] - 2026-07-18

### Added
- Lightroom-style module strip (top right): Culling · MediaWiki · IPTC ·
  FTP/Flickr; active step highlighted, synced with Cmd/Ctrl+1…4.
- Channel marks visible on the images: colored corner dot (teal = Commons,
  orange = commercial) in filmstrip, grid and the loupe/fullscreen overlay.
- Rejected images are greyed out with a red ✕ in the corner.
- Metadata menu with rating (0-5, X) and colour label (6-9; M toggles, 5 =
  purple in colour mode) actions - shortcuts visible, active only on the
  culling page.
- Bot password sub-dialog behind a small button under OAuth in Settings
  (fallback kept, stored passwords untouched).

### Changed
- Settings, Log and About are separate windows; the tab row carries only
  the four workflow steps.
- Menu entries are greyed out on pages they do not apply to; "Open folder"
  switches to the culling page first.
- Edit menu renamed to Metadata; "Remove selected" and "Clear list" moved
  to File.
- Section 1 of the MediaWiki page renamed to "Author and license";
  "Other templates" moved into the base description (and is cleared with
  it).
- "Not logged in" is a clickable link straight to the sign-in; signed in,
  the label shows the username.
- All pyexiv2 calls run in a crash-isolated helper process (spawn on
  Windows with freeze_support; fork on POSIX).

### Removed
- Bulk edit dialog (multi-select editing in the editor covers it).

### Fixed
- **Ratings and labels are written without any native library**: .xmp
  sidecars are patched as text, and embedded JPEG XMP is written by
  rewriting the APP1 segment. Fixes rating loss on Windows, where exiv2
  crashed on every sidecar and JPEG write.
- Person shown / Event are read and written as XML text for sidecars too.
- RAW files (CR2/NEF/…) show a thumbnail in the MediaWiki and IPTC lists
  again: the camera's embedded preview is used instead of asking Qt to
  decode a RAW, which also stops the libtiff console flood.
- The channel dot no longer replaces the thumbnail in the IPTC/FTP lists -
  it is drawn onto it.
- Disabled menu entries are mid-gray in dark mode (the rule was in the
  input-field stylesheet, which menus never see).
- Module titles are no longer clipped when active (bold) - the buttons are
  sized for the bold weight.
- exiv2 crashes no longer kill Cammello: a helper-process crash surfaces as
  a caught error naming the file, and the helper respawns.
- The IPTC module no longer opens RAW/DNG files with exiv2 at all - RAW
  metadata is read from and written to the .xmp sidecar (IIM fields are
  skipped with a log note).

## [0.12.5] - 2026-07-18

### Fixed
- **Overlapping buttons** in the narrow right-hand column: the caption
  button row now wraps, and the wrapping layout reserves each item's
  minimum width instead of only its preferred width.
- **Toolbars now actually shrink.** Capping the height had no effect because
  Qt never draws a widget below its minimum size hint; the compact controls
  are marked and the stylesheet zeroes their minimum height.
- **About and Settings were unreachable** after the tab bar was removed:
  their macOS menu roles moved them into the application menu (named
  "Python" when run from source). They now stay in Help and File.

### Changed
- Culling: minimum rating is a row of stars instead of a dropdown (click a
  star to filter, click it again for all), and the filter block is centred.
- MediaWiki toolbar reduced to login status, warnings switch and the upload
  button; Add files / Remove selected / Bulk edit / Clear live in the menus.
- Bulk edit selected added to the Edit menu (Ctrl/Cmd+B).
- The editor's Suggest button sits on the Categories row.

## [0.12.4] - 2026-07-18

### Added
- **Channel marks are set automatically by uploading**: a Commons upload
  marks its files CC/Commons, an FTP or Flickr upload marks them
  commercial. Set when the run starts, so an interrupted upload still
  records the decision.

### Changed
- Commons channel mark is teal instead of green (green clashed with the
  green colour label).
- View menu: working sections only (Cmd/Ctrl+1…n) plus Loupe (E), Grid (G),
  Fullscreen (F) - plain keys without modifiers. About and Log moved to
  Help without shortcuts; Login and Test connection moved to Upload.
- Culling and MediaWiki toolbars are much shorter; the culling filter block
  is set apart by separators; the Grid button left the toolbar.
- MediaWiki: "Clear all" is now "Clear"; the upload button says "Upload
  all" or "Upload selected" depending on the selection.
- The Suggest buttons sit in the label column now, so the Categories and
  "created during" fields use the full field width.

### Fixed
- Pressing Upload while logged out opens the login instead of a warning.
- Overlapping buttons in the right-hand column (the settings
  import/export row wraps now).

## [0.12.3] - 2026-07-18

### Added
- **Native menu bar** (File / Edit / View / Upload / Help), in the macOS
  system menu bar and in the window on Windows/Linux. It gathers the
  existing commands with their shortcuts; About, Settings and Quit carry
  the standard menu roles so macOS files them in the application menu.
  The View menu switches sections with Cmd/Ctrl+1…9.

### Removed
- **The tab bar.** Sections are now reached from the View menu; the pages
  themselves are unchanged.

### Fixed
- The culling **reload button** showed a barely visible glyph (invisible in
  some system fonts) and now uses the platform's reload icon.

### Changed
- **Culling: one file open per image instead of up to six.** The embedded
  preview and the orientation are now read in a single open, and the
  orientation is cached per session (cleared on folder reload). Filmstrip
  thumbs, the screen view and the 100% zoom all reuse it — noticeably
  faster browsing of large RAW folders, especially on slow volumes.

## [0.12.2] - 2026-07-18

### Added
- **OAuth: out-of-band (manual code) sign-in.** The sign-in dialog gained a
  "Enter the confirmation code manually" option. When enabled, Cammello
  authorizes with `oauth_callback=oob` instead of the loopback redirect:
  after clicking "Allow" the wiki shows a short verifier code that you paste
  into Cammello. This works with any consumer regardless of its callback
  URL, its "callback is prefix" flag, or its approval status — a reliable
  fallback when the automatic loopback confirmation cannot be used. The
  loopback flow is unchanged and remains the default.

### Fixed
- Corrected the consumer-registration guidance in the `mw_oauth` module
  docstring: the loopback callback must be registered as the bare host
  (`http://127.0.0.1`, or `http://127.0.0.1:`), because Special:OAuth checks
  the callback with a plain string prefix and the random loopback port would
  otherwise break the match. (Documentation only; no runtime change.)

## [0.12.1] - 2026-07-17

### Added
- **Channel marks: Commons (CC) vs. commercial (FTP/Flickr).** Right-click
  files in the MediaWiki table or the FTP/Flickr list to mark them for one
  channel (green = Commons, orange = commercial) or to remove the mark.
  Marked files stay visible in every list, but are grayed out, unselectable
  and excluded from uploads in the *other* channel — a CC-released file
  cannot slip to a stock agency, a commercial file cannot slip onto Commons.
  The exclusion also covers the "nothing selected = all files" fallback of
  every upload path. Marks persist across sessions (per file path, new
  module `channels.py`, QSettings scope 'Channels'). Unmarked files behave
  exactly as before.

## [0.12.0] - 2026-07-17

### Added
- **F2 rename in the MediaWiki tab (Lightroom habit).** One selected row: F2
  edits the target Commons filename inline (extension fixed, as before).
  Several rows: F2 opens a bulk-rename dialog with a name template — `{n}`
  becomes a zero-padded running number (auto-appended if missing), free start
  number, live preview; template and start number persist. Only the Commons
  target name changes, never the source files.
- **OAuth sign-in now signs real API requests.** The stored access token is
  used to build an `Authorization` header (RFC 5849 HMAC-SHA1, reusing the
  verified Flickr signing) on every request, with multipart upload bodies
  correctly excluded from the signature. When a consumer is configured and the
  user has authorized, Login uses OAuth automatically instead of prompting for
  a password; BotPassword remains the default until a consumer key/secret are
  filled in.
- A permanent "(takes effect after a restart)" hint next to the language
  dropdown in Settings.
- **Wikidata release automation.** `release.sh` records each release on
  Cammello's Wikidata item (Q140509313) via wikibase-cli: P348 with
  publication date (P577) and release-tag URL as reference (P854), new
  version *preferred*, superseded versions demoted to *normal*; idempotent
  and non-fatal (see `wikidata_version.js`).

### Changed
- **Culling toolbar tidied up.** "Open folder…" is now "Open…", with Reload
  moved next to it as a ⟳ icon button (glyph scaled up for legibility). The
  zoom −/read-out/+ controls were removed (zoom stays on the mouse wheel and
  Cmd/Ctrl +/-). The rating, rejects and colour filters are grouped under one
  "Filter:" label. The staging button is now "Add to tabs" (de: "Übernehmen";
  "Apply" was misleading) and the folder-export button "Save to…"; the
  "Send to:" label is gone.
- **MediaWiki editor gives categories more room.** The "Suggest category"
  buttons are now a compact "Suggest" behind the Categories field; the tooltips
  still spell out what each adds.

### Removed
- Dead code: the culling tab's direct FTP/Flickr send handlers (orphaned since
  their buttons were removed in 0.11.8) and duplicate i18n dictionary keys.

## [0.11.9] - 2026-07-17

### Fixed
- **Build broke on the compile check.** `mw_oauth.py` had a multi-line string
  inside an f-string expression — accepted by Python 3.12 but a `SyntaxError`
  on the 3.11 CI runner. The text is now assembled before the f-string, so it
  compiles on every supported Python version. No behaviour change; otherwise
  identical to 0.11.8.

## [0.11.8] - 2026-07-17

### Added
- **Culling: filter by colour, multi-select.** Colour swatches in the filter
  bar let several labels be shown at once; a grey swatch matches images with no
  label. No swatch active shows every colour.
- **Culling: "Reload folder" button** re-reads the current folder from disk
  (ratings/labels changed elsewhere show up without reopening).
- **Culling: `Cmd/Ctrl+A` selects all** visible thumbnails and `Cmd/Ctrl+D`
  clears the selection.
- **Settings: Special:BotPasswords is now a clickable link** in the MediaWiki
  account section, with the required grants spelled out.

### Changed
- **Culling: the three send buttons became one "Apply".** MediaWiki, FTP and
  Flickr targets were merged into a single "Apply" button that hands the
  selection (or all filtered images) to the MediaWiki, IPTC and FTP tabs at
  once, without uploading. "Folder…" stays separate; Flickr is reachable from
  its own tab.
- **Culling: the fullscreen overlay shows the running number** (e.g. `300/500`)
  next to the colour dot and stars.
- **macOS: the dock icon is padded** with the usual transparent margin, so it
  no longer looks oversized next to other icons.



### Changed
- **Wikidata lookup is now fuzzy.** When the prefix-based `wbsearchentities`
  search returns little, the person/event resolver falls back to a full-text
  (CirrusSearch) query — tolerant of word order, ordinals and stray spaces, so
  e.g. "78th Cannes Film Festival" resolves. Queries are whitespace-normalised.
- **Combined IPTC transfer actions.** "Person shown → depicts" and
  "Person shown → categories" merged into one action **Person shown → depicts
  + category** (pick each item once; adds both the P180 statement and the
  category). Likewise **Event → created during + category**.

### Fixed
- The IPTC field editor is no longer pushed off-screen by a wide file list:
  file names are elided, the list width is capped, the editor keeps a minimum
  width, and the action buttons wrap (new FlowLayout) when space is tight.

## [0.11.6] - 2026-07-17

### Added
- **IPTC "Event" field**, backed by the XMP property `Xmp.iptcExt.Event`
  (Photo Mechanic's "Event"). Single value.
- **Event → created during**: searches Wikidata for the event and sets it as
  the "created during" (P10408) statement (`created_during=<QID>`).
- **Event → category**: adds the event as a category, resolved via Wikidata
  to the Commons category (P373) or the name.

### Changed
- **Creator, Copyright notice and Credit** moved out of the per-image editor
  into a new constant **"Creator / rights / contact"** block, identical for
  every processed image and no longer derived from the MediaWiki data. It is
  edited in the Settings tab and shown collapsed at the top of the IPTC tab,
  persisted in the app settings, and written onto every processed image (even
  those without per-image IPTC edits).
- Added contact fields to that block: e-mail, phone, website and postal
  address (street, city, postal code, country), written to the IPTC Creator's
  Contact Info XMP fields (`Xmp.iptc.Ci*`).

### Removed
- The **"Source"** IPTC field.

## [0.11.5] - 2026-07-17

### Added
- **IPTC "Person shown" field**, backed by the XMP property
  `Xmp.iptcExt.PersonInImage` (what Photo Mechanic and Lightroom write);
  multiple names are semicolon-separated.
- **Person shown → categories**: adds each person as a category, either
  directly by name (`[[Category:Name]]`) or resolved through Wikidata
  (name → item → Commons category P373), with a per-person picker.
- **Person shown → depicts**: searches Wikidata for each person and lets you
  pick the item to add as a depicts (P180) statement.

## [0.11.4] - 2026-07-17

### Added
- **Wikimedia OAuth 1.0a sign-in**, opt-in and inert until a consumer key is
  configured (`mw_oauth.CONSUMER_KEY`). The button is hidden while
  `is_configured()` is false, so the BotPassword login stays the default until
  an OAuth consumer is registered and approved on Meta. New modules
  `credentials.py` (OS keyring wrapper) and `mw_oauth.py` (loopback handshake,
  JWT-verified identify, `authorization_header` for a future api.py binding).
- **MediaWiki BotPassword stored in the OS keyring** instead of QSettings
  plaintext, keyed by username, with automatic one-time migration of any
  existing plaintext value. Without a keyring backend the app keeps the old
  plaintext path unchanged; the account note states which mode is active.
- **Show/hide tabs from Settings.** A new "Tabs" group toggles every tab
  except Settings and About (Culling, MediaWiki, IPTC, FTP, Flickr, Log),
  backed by the existing `feature_*` keys and applied at the next start.
  MediaWiki and Log became hideable for the first time; their widgets stay
  built (the IPTC tab and Settings mirrors depend on them) — only the tab is
  withheld.

### Fixed
- `exifread` is listed in requirements again (it was dropped from the 0.11.3
  packaging), restoring the camera name in the culling EXIF overlay for RAW.

## [0.11.3] - 2026-07-16

### Added
- **Culling: Home / End** jump to the first / last image (loupe and grid).
- **Culling: double-click** on the image toggles fullscreen (like the F key).
- **Culling: `i`** toggles an EXIF info overlay (filename, camera, lens,
  focal · aperture · shutter · ISO · captured). JPEGs via Pillow, RAW via
  libraw/rawpy, with `exifread` for the RAW camera name when installed.

### Changed
- RAW thumbnail extraction runs in parallel across the loader pool again,
  restoring the pre-0.11.1 scan speed (the serialization added while chasing
  the 0.11.1 crash was unrelated and is no longer needed).

## [0.11.2] - 2026-07-16

### Fixed
- **macOS app: Culling / IPTC / FTP tabs no longer disappear.** The pyexiv2
  wheel's bundled `libexiv2.dylib` links against Homebrew libraries
  (inih, brotli, gettext) that were absent on the build runner, so the frozen
  app failed to `dlopen` it and silently disabled every pyexiv2-backed tab.
  The macOS build now runs `brew install exiv2`, which pulls those libraries
  in so PyInstaller bundles them; the app is self-contained without Homebrew.
- **Windows: hard crash (access violation) when opening a folder in the
  Culling tab.** exiv2 could crash the process while reading metadata during a
  folder scan (reproduced on Panasonic `.RW2`, but not limited to it). The
  scan read path no longer calls pyexiv2 at all: rating (`xmp:Rating`) and
  colour label (`xmp:Label`) are parsed as text directly from the XMP of the
  sidecar and JPEG. Writing ratings still uses pyexiv2 (one file, on demand).
- **Portrait photos shown sideways (Windows).** Image orientation is now read
  via Pillow for JPEGs and via libraw (rawpy) for RAW files, so previews are
  displayed upright.

### Added
- **Remove a saved caption language.** ISO codes added through
  "Other (ISO code)…" are persisted in the dropdown; a new
  "Remove saved language…" entry deletes one again. The four default
  languages (en, de, es, fr) cannot be removed. A row still using a removed
  code keeps it (its caption is never lost); the code just stops being
  offered as a default choice.

## [0.11.1] - 2026-07-15

### Added
- **Multi-select editing**: selecting several files no longer disables the
  per-file editor. The anchor row is loaded; a field the user CHANGES is
  applied to every selected file - only that field, each file's other
  fields, categories and free wikitext stay untouched (categories are
  replaced only when the categories field itself was edited). The status
  bar announces the mode ("{n} files selected ...").
- **Caption languages**: the dropdown shows four defaults (en, de, es, fr);
  "Other (ISO code)..." accepts any ISO code, which is validated, selected
  and PERSISTED - the dropdown grows with the codes actually used.
- **Frozen-build diagnostics**: the log's second line now states the
  pyexiv2 status (with the import error when unavailable) and every feature
  flag - a binary that hides tabs now says exactly why.
- **MediaWiki account in the Settings tab**: username and password next to
  the other service credentials (QSettings scope 'Login', shared with the
  login dialog, which is prefilled from it). The password is stored in plain
  text with a warning; leaving it empty keeps the old ask-per-session flow.
- **"Clear base description" button** below the base editor (with
  confirmation); the live sync then updates the wikitext of every row.
- **"Information from caption" button** (captions editor): fills each
  language's Information wikitext with its caption text, but only where that
  Information field is still empty (never overwrites hand-written wikitext).
- **depicts is mandatory**: the upload blocks files that have neither a
  P180 QID (their own or from a depicts= line in the base description) nor
  one of three per-file override checkboxes under the depicts field:
  "No Wikidata item", "Not applicable", "Unidentified" - presented as a
  single dropdown ("If no depicts:") so the full labels stay readable. The
  choice is stored as `depicts_override=` in the file description.
- **WikiPortraits maintenance categories**: when an override is set AND the
  upload sits in a WikiPortraits context (a {{WikiPortraits ...}} template or
  a WikiPortraits (sub)category), the matching category is added at upload
  time: needing Wikidata item / without identifiable person / needing
  identification.
- **Category suggestions** (two "Suggest category" buttons): the per-file
  one derives Commons categories from the depicts QIDs; the base one, next
  to "created during", adds the event category to the BASE description.
  Wikidata P373 first, label as fallback, one wbgetentities call. An event
  without a year in its name gets the year from the Date column appended
  ("Berlinale" + 2026-02-14 -> "Berlinale 2026"). Case-insensitive dedup.
  VERIFY: the live wbgetentities call could not be exercised from the build
  environment (logic is unit-tested against a fake fetch).

### Fixed
- **Multi-select editing now also propagates FREE-TEXT changes** - the
  per-language Information templates ({{en|1=...}}) and expert/extra
  wikitext. The diff was rewritten to work on decomposed FIELDS (captions,
  depicts, override, info:<lang>, extra) instead of key=value lines only,
  so a changed Information or expert-mode text is applied to every selected
  file while each file keeps its own untouched fields.
- **"Not applicable" no longer implies a person**: its stored value was
  `no_person`, named for people only, though the option also covers
  buildings, landscapes etc. The value is now `not_applicable`; existing
  descriptions carrying `no_person` still map to the same maintenance
  category.
- **Binaries were built without the assets** (`--collect-submodules`
  collects modules, not data files): the logo/icon was missing from every
  .app/.exe. The build workflow now bundles `cammello/assets` via
  `--add-data` on all three platforms and ships paramiko explicitly.
- **Application-level stylesheet**: the input/group/About rules moved from
  the main window and per-widget setStyleSheet() calls onto the
  QApplication. Per-widget stylesheets on the collapsible groups kept
  producing captions/description fields with wrong (dark) backgrounds on
  macOS; an application-level sheet reaches every widget unconditionally.
- **About tab is dark by design** now (#16222e with light text and
  inline-colored links) - it hosts the dark logo tile, and its contrast no
  longer depends on the platform's rendering of the color scheme.
- **Application icon** now has rounded corners (macOS-style, radius ~22%).
- **Wikidata fields no longer carry their OWN background color**: the blue
  border alone marks them. The special light-blue background was the last
  field-level color in the app and kept producing wrongly colored fields on
  macOS (a renderer interaction we could not reproduce in CI) - with no
  background/color property of their own, the WD fields now inherit exactly
  what every other input field shows, by construction.
- **Wrongly colored fields (macOS dark mode)**: at construction the LIGHT
  input-style variant was always applied, so scheme='system' on a dark
  desktop mixed light inputs into a dark UI - and the Wikidata fields
  (light-blue) were styled ONCE at build time and never followed the scheme
  at all. The input variant now syncs with the actual palette before any
  styling, the WD fields have a dark variant and are re-styled on every
  scheme switch.
- **The per-file subtitle** is now "Selected file(s) - description" (it
  edits every selected row, not one file).
- **created_during= leaked into the extra-wikitext box**: the key was
  missing from the assignment-line filter, so a base description round-trip
  showed the line as free wikitext.

## [0.10.0] - 2026-07-15

Consolidated development between the 0.9.12 release and the next release.
(Earlier internal version numbers 0.10.0-0.15.0 were collapsed into this one
entry; no release was made from them.)

### Added
- **Merged FTP / Flickr tab**: one shared file list (multi-select) and one
  status area serve both services; the FTP server/upload groups and the
  Flickr account/upload groups sit side by side. The tab title follows the
  enabled features (`FTP / Flickr`, `FTP`, or `Flickr`).
- **Flickr license selection**: a license chosen in the upload group
  (account default, All rights reserved, the CC 2.0 family, CC0, Public
  Domain Mark) is applied per photo via `flickr.photos.licenses.setLicense`
  right after the upload; the choice is persisted.
  VERIFY: license IDs are the documented Flickr table, not re-checked live.
- **Release default**: the IPTC tab is HIDDEN by default; `--enable-tab
  iptc` brings it back (persists). Culling, FTP, Flickr are on.
- **Flickr upload** (new tab + Culling target `-> Flickr`, hidden switch
  `feature_flickr`, independent of pyexiv2). OAuth 1.0a is implemented with
  the standard library and verified against the OAuth-spec example vector in
  `test_flickr.py`; HTTP goes through `requests` - no new dependency. The
  multipart upload body carries ONLY the photo (RFC 5849 and Flickr's legacy
  signing rules then agree on the signature); the title (target filename) is
  set afterwards via `flickr.photos.setMeta`. One-time browser authorization
  with out-of-band verifier; key/secret/token live in QSettings.
  VERIFY: not tested against the live Flickr API from the build environment.
- **FTP tab rebuilt** to mirror the IPTC tab: shared file list on the left
  (multi-select), server settings/actions in a scroll area on the right. The
  upload now follows the SELECTION (nothing selected = all files); with the
  IPTC feature off the button uploads the files as they are.
- **About tab** (logo when `cammello/assets/icon.png` exists, version,
  tagline, links, CC0 license, component list). `main()` sets the window/Dock
  icon from the same file; see `cammello/assets/README.md`.
- **Selection counts everywhere**: Culling status shows `n selected`, the
  IPTC/FTP/Flickr lists show `x of n selected` / `n file(s)` labels (the
  MediaWiki upload button already carried its count).
- **Grid navigation**: Up/Down move one ROW in the culling grid (column
  count read off the actual layout), one image in loupe view.
- **Five UI languages** (English, Deutsch, Español, Français, Italiano),
  chosen in the Settings tab. English is the source language and the
  translation key, so an untranslated string falls back to English instead of
  showing a key. The choice is persisted as `ui_language` and applied at the
  NEXT start (`main()` sets the language before the window is built - live
  retranslation of an already-built window was deliberately not done: it
  would touch the MediaWiki core for cosmetics). First start follows the
  system locale if it is one of the five. Log messages stay English on
  purpose (diagnostic channel). New module `i18n.py` (241 keys, no Qt
  dependency); `test_i18n.py` checks coverage against every literal `tr()`
  in the source, per-language completeness, that every `{placeholder}`
  survives translation (a dropped one would crash `.format()`), and that the
  window builds in all five languages.
- **Culling: three send targets** for the selection (no selection = every
  image passing the filter; RAW+JPEG pairs follow the pair selector):
  *MediaWiki* (the file table, as before), *FTP* (uploads the files as they
  are - no IPTC writing - to the server configured in the FTP tab, with the
  usual progress/cancel dialog), and *Folder…* (copies - never moves - into a
  local folder off the GUI thread; a copied RAW brings its `.xmp` sidecar
  along, the write-behind queue is flushed first so fresh ratings are on
  disk, and existing files in the target folder are never overwritten).
- **Settings duplicated where they are used**: the MediaWiki upload settings,
  the IPTC write settings and the FTP server settings now appear BOTH in
  their functional tab (primary widgets - persistence unchanged) and in the
  Settings tab, as linked mirror widgets that sync bidirectionally
  (`widgets.link_line_edits` & Co.; every sync handler compares before
  setting, so the update chain always terminates).
- **Hidden per-tab switches**: `feature_culling`, `feature_iptc` and
  `feature_ftp` (QSettings booleans, default on, no UI) disable the Culling,
  IPTC and FTP tabs individually, INCLUDING their references elsewhere: the
  Settings-tab mirror sections, the Culling "-> FTP" button (needs FTP), and
  the FTP tab's "Write IPTC + upload all" button (needs IPTC; with IPTC off
  the FTP tab keeps only the server settings, which the Culling target still
  uses). Flip them once from the command line - `--disable-tab ftp` /
  `--enable-tab ftp` (names: `culling`, `iptc`, `ftp`) - the choice is
  persisted and the app starts normally. pyexiv2 remains the hard gate for
  all three. The IPTC/FTP settings persistence was split accordingly
  (`_iptc_save/load_settings` vs. `_ftp_save/load_settings`), so each part
  only touches widgets of a tab that was actually built.
- The progress dialog takes an optional verb/title (defaults unchanged), so
  the culling folder export can say "Copying" instead of "Uploading".
- **IPTC module** (new tab, strictly additive): reads/edits 12 IPTC fields per
  file (shared file list with the Files tab), "Fill from MediaWiki data"
  (captions, categories -> keywords, author, date, target filename - QIDs are
  deliberately not resolved), "Caption -> Wikitext as <lang>", writing to
  copies in an export folder (default) or into the originals (opt-in); empty
  fields delete the tag, foreign IPTC tags are left alone, the envelope is
  marked UTF-8.
- **FTP tab**: agency upload via FTP / FTPS / SFTP with progress dialog and
  cancel; own status area. Password asked per session; storing it is opt-in
  and PLAIN TEXT. Files, IPTC data and write settings come from the IPTC tab.
- **Culling tab** (Photo Mechanic replacement, phase 1): folder scan with
  case-insensitive RAW+JPEG pairing, preview pipeline on the embedded
  full-resolution camera JPEG (scaled decode inside the decoder, visible-range
  lazy thumbnails, two-level LRU cache, browsing-direction prefetch,
  full-level for 100% zoom), ratings 0-5 / reject / color labels as standard
  XMP (sidecars for RAWs - never touched -, embedded for JPEGs, pairs get
  both; Lightroom sidecars amended, not replaced; in-camera ratings read),
  localized label sets (de/en, matched across languages on read), coalescing
  write-behind queue, filters (min stars, rejects), grid view (G), image-only
  fullscreen (F/Esc) with a bottom-right overlay showing stars and the label
  color, continuous zoom (slider + Cmd/Ctrl +/-), E = standard view,
  multi-selection (rating keys apply to all selected), "Selection -> file
  table" and drag-and-drop onto the Files tab (tab bar switches on hover),
  discreet color marking as a bottom bar in filmstrip/grid cells.
- **Settings tab**: EVERYTHING configurable in one place, saved on close -
  the MediaWiki upload settings (moved out of the Files tab), the IPTC write
  settings, the FTP server, and the culling preferences (auto-advance after
  rating, color label set, RAW+JPEG pair handling). The tab exists regardless
  of pyexiv2; feature sections appear only when available.
- Culling: the zoom has a value display ('Fit' or the percentage), the
  slider snaps at 100% and ranges from the Fill scale of the current image up
  to 200%.
- Appearance: a color scheme selector (system / light / dark) in the Settings
  tab, applied app-wide via a Fusion palette and persisted; the system
  palette is snapshotted once per application. The dropdown POPUP of combo
  boxes is now styled explicitly (the forced-light combo showed the system's
  light text on dark systems - unreadable), and combos size themselves to
  their contents (a stylesheet disables the native width logic on macOS).
- Culling selection marking, scheme-aware and as FRAMES (the thumbnail
  itself stays untouched): selected images carry a medium-gray frame in the
  filmstrip AND the grid; the current image carries a white frame on the dark
  scheme / a black frame on the light scheme (drawn inside the selection
  frame when both apply). The MediaWiki upload settings section arrives
  collapsed in the Settings tab.
- Zoom: the slider was replaced by +/- buttons with a percent display and a
  ladder of 12 roughly proportional, mental-arithmetic-friendly steps
  (5, 10, 15, 25, 33, 50, 67, 100, 150, 200, 300, 400%); Cmd/Ctrl +/- walk
  the same ladder. Combo boxes reserve room for the drop-down indicator (the
  widest entry was clipped).
- The scheme switch is applied for real now: the input stylesheet has a dark
  variant that is re-applied on switch (fields were hardwired light), dialogs
  pick the active variant, and the whole widget tree is repolished after a
  palette/style change.
- Grid/fullscreen transitions: F from the grid leaves the grid and goes
  fullscreen (used to silently do nothing), G from fullscreen leaves
  fullscreen into the grid; returning from fullscreen rescrolls the strip to
  the current image. Selection/current frames are 5 px wide; the label color
  bar sits inset past both frames (under the stars) so it is never covered.
- The files-table header shows a split cursor on draggable column edges (an
  explicit filter - not reliable natively with app-level stylesheets on
  macOS). Settings fields have content-appropriate widths: the column is
  capped at 720 px, QID fields at 180 px, the FTP port at 90 px.
- The Files and FTP tabs were not clickable: the tab-bar drag switcher was
  accidentally a QWidget - an invisible child widget of default size sitting
  on top of the leftmost tabs and swallowing their clicks. It is a QObject
  now; a test clicks every tab.
- Tab order: Culling is now the first tab (most-used in a shoot workflow).
  Upload settings are shown in the MediaWiki tab (where they are used), FTP
  server settings in the FTP tab, and IPTC write settings in the IPTC tab.
  The Settings tab keeps Appearance and Culling preferences.
- The "Files" tab is called "MediaWiki" now (it holds the Commons workflow;
  the name also distinguishes it from the IPTC/FTP side).
- Culling cells: the delegate draws the whole bottom area itself - the file
  name line (with [P] = RAW+JPEG pair / [T] = already in the file table,
  both explained in a tooltip), and below it ONE band shared 50/50: stars on
  the left, the color bar on the right. Item text is empty; nothing can
  collide with anything anymore.
- The thumbnail column of the MediaWiki table is draggable between 1x and 2x
  (156-312 px); the icon size follows the column width, and the source
  pixmaps are rendered at 2x so the enlarged view does not blur.
- The IPTC file list shows thumbnail + name per row (matching the MediaWiki
  tab) and COPIES the icons from the main table - zero decoding, which also
  removes the delay when opening the tab.
- Filmstrip: the color bar covered the stars (both fought for the same
  pixels of the 140-px cell as item text). The delegate now draws the stars
  line and the color bar itself in a controlled bottom band - stars above,
  bar below, both inside the frames; cells are slightly taller.
- Two crash drivers in the scheme switch removed: QApplication.setStyle is
  only called when the style actually differs (it destroys the previous
  QStyle app-wide - reliable segfault when applied per window construction),
  and the repolish pass runs only on a user-triggered switch, never during
  window construction.
- New OPTIONAL dependencies: pyexiv2 (without it the IPTC/FTP/Culling/Settings
  tabs are hidden, the MediaWiki side is unaffected), paramiko (SFTP only),
  rawpy (RAW previews only). macOS: the pyexiv2 wheel links against Homebrew
  libraries - `brew install exiv2` (see README).
- CI: Node-24 actions, offscreen test suite as a required stage before the
  builds, --collect-all for pyexiv2/rawpy, workflow_dispatch takes the target
  tag as input.
- New test suites: test_merge, test_iptc, test_culling, test_cullview;
  test_imports auto-discovers the package modules.

### Security
- **FTPS now verifies server certificates**: `ftplib.FTP_TLS`'s default
  context performs NO certificate verification; the client now uses
  `ssl.create_default_context()` (verification + hostname check).
- **SFTP now verifies the server host key** against `~/.ssh/known_hosts`
  instead of trusting whatever answers (MITM protection). Unknown or
  mismatching keys are rejected with an instructive message; add a new host
  once via the `sftp`/`ssh` command line.

### Fixed
- **Combo boxes were stretched to the full form column** (a 440 px wide
  dropdown for "ftp"): short-content combos are capped now (protocol 110 px
  incl. its mirror, color scheme 130, language 140, culling combos 110/150).
- **The IPTC language dropdown clipped its two letters**: a fixed 60 px
  collided with the 24 px the stylesheet reserves for the drop-down
  indicator; it has a minimum width now instead of a fixed one.
- **The MediaWiki upload settings were invisible in BOTH tabs**: the group
  was detached from the Files tab for the "everything in the Settings tab"
  move but never added to the Settings tab either (an orphaned widget). It
  now lives in the MediaWiki tab again (attribute names unchanged) and is
  mirrored into the Settings tab.
- **Wikidata suggestion dropdowns unreadable on the dark scheme**: the
  completer popup is a TOP-LEVEL QListView, so neither the window stylesheet
  nor the repolish pass of a scheme switch reaches it - it kept the platform
  default background under the dark palette's light text. The popup now gets
  explicit scheme-matched colors, refreshed right before every show, so a
  runtime scheme switch is picked up. (VERIFY on macOS: this was the one
  remaining unstyled dropdown class; if the plain combo popups still look
  wrong there, that is a separate issue - a screenshot would help.)
- The upload settings (creator/copyright/license) never reached Commons (the
  worker's base_text argument was assigned and never read); preview and upload
  now share merge_descriptions() as the single source of truth, with agreed
  merge rules (depicts merged; captions and single-QID keys: file overrides
  base; gallery_suffix base-only) and log warnings for overridden values.
- A permissiondenied from wbeditentity now explains the missing bot-password
  grant ("Edit existing pages").
- The Wikitext column is drag-resizable (was a Stretch section); the IPTC tab
  scrolls instead of squeezing field rows; batch adds to the file table no
  longer freeze the GUI (row-height relayout suspended during the batch);
  thumbnail decode no longer decodes full resolution; browsing no longer
  alters the selection.

## [0.9.12] - 2026-07-12

### Fixed
- The upload settings (creator, copyright, license) never reached Commons:
  start_upload() put them into a base_text argument that UploadWorker assigned
  and never read, while row['description_all'] was built without them. P170,
  P6216 and P275 were therefore never written - although the preview column
  showed them, because the preview assembled its text differently. Preview and
  upload now both go through merge_descriptions(), so what the Wikitext column
  shows is what gets uploaded. The dead base_text argument is gone.
- Base and per-file description are merged by rule instead of being
  concatenated and re-parsed (where extract_structured_data() took the FIRST
  occurrence for creator/copyright/license/depicts/created_during/
  gallery_suffix - the base silently won - but the LAST one for caption_XX -
  there the file won):
  * depicts: base and file merged, duplicates removed, order kept
  * caption_XX, creator, copyright, license, created_during: the file overrides
    the base (not merged: these are written as a single QID per property)
  * gallery_suffix: base only; a per-file value is ignored
  * free wikitext: base first, then the file
  Overridden or dropped values are written to the log as warnings.
- A permissiondenied error from wbeditentity now says what it usually means:
  the bot password is missing the "Edit existing pages" grant. The upload
  itself only needs an upload grant, which is why the file goes up and only
  the structured data is refused.
- A file that was uploaded but whose structured data (or gallery entry) could
  not be written was reported as a failure: the summary said "Done: 0/1
  file(s) uploaded" although the file was on Commons. Upload and
  post-processing now have separate error handlers. The upload counts as soon
  as the file is on Commons; a failure afterwards is flagged in the row status
  ("Uploaded (SDC failed)"), in the message ("Uploaded, but structured data
  failed: ...") and in the summary ("1 of them without structured data").
- The progress window did not close when the upload finished. QDialog.close()
  raises a close event, which QDialog answers by calling reject() - and
  reject() was overridden in 0.9.11 to mean "cancel", so it swallowed the
  close. There is now an explicit force_close(); Esc and the window's close
  box still mean "cancel".
- Cancelling a run whose last file is already in flight can no longer finish
  with a bare "Done": the summary says the cancel arrived too late.

## [0.9.11] - 2026-07-11

### Added
- A progress window appears when an upload run starts: "Uploading 3 of 12
  file(s)", the name of the file currently going up, a progress bar counting
  finished files, and a Cancel button.
- Cancel. The file currently in flight is finished first, then the run stops,
  so no file is left half-uploaded on Commons. Files already uploaded are still
  added to the gallery page. The summary reports what happened ("Cancelled:
  3/12 file(s) uploaded, 9 not started."). Esc routes into Cancel instead of
  closing the window behind a running upload.

### Changed
- The tab formerly called "Upload" is now called "Files" - it holds the file
  table, it does not start an upload. Emojis removed from both tab labels.

## [0.9.10] - 2026-07-11

### Changed
- The Upload button now acts on the **selected** rows; if no row is selected it
  uploads all of them (as before). The button label follows the selection
  ("Upload selected (3)" / "Upload all (12)"), and the QID check only inspects
  the rows that are actually going to be uploaded, so an invalid QID in an
  unrelated row no longer blocks the upload.

### Fixed
- The worker's row index is mapped back to the table row (`upload_row_map`).
  Without it, uploading a selection would have written status messages into
  the wrong rows.
- The early exits in `start_upload()` (not logged in / no files / invalid QIDs)
  now write a line to the log. They only raised a message box before, so an
  Upload button that appeared to do nothing left no trace in the Log tab.

## [0.9.9] - 2026-07-11

### Fixed
- Login was broken since the package split: `widgets.py` used `QSettings` in
  `LoginDialog.__init__` without importing it, so clicking Login raised
  `NameError: name 'QSettings' is not defined` and no dialog ever appeared.
- Same class of bug, found by an AST scan of all modules and fixed before it
  could surface: `workers.py` used `MediaWikiApi` without importing it (the
  login would have failed again right after the dialog), and `api.py` used
  `os` (in `upload()`) and `extract_name_from_caption` (in the gallery page
  update) without importing either. In the pre-0.9.0 monolith these names were
  module-level globals and visible everywhere; the split did not carry them
  over. Uploads could not have worked in 0.9.x.
- New static test (`test_imports.py`) walks the AST of every module and fails
  if any global name does not resolve in that module's namespace, so this bug
  class cannot come back unnoticed. `test_login.py` exercises the full chain
  LoginDialog -> LoginWorker -> MediaWikiApi.

## [0.9.8] - 2026-07-11

### Changed
- The preview thumbnails in the file table are 50% larger (icons 96x64 ->
  144x96 px, thumbnail column 104 -> 156 px, default row height 70 -> 105 px).
- The "Description" column (the effective wikitext of a file) is now called
  "Wikitext" and is noticeably wider: its neighbours were narrowed (source
  file 250 -> 180 px, target filename 240 -> 200 px, status 150 -> 110 px)
  and the splitter gives the table more room (720:420 -> 880:400). All three
  columns stay interactive and can be resized by hand.
- The Wikitext column no longer grows a row without limit. A new
  CappedRowHeightDelegate limits it to 12 text lines (WIKITEXT_MAX_LINES in
  constants.py); longer text is clipped in the cell but remains complete in
  the cell tooltip.

## [0.9.7] - 2026-07-10

### Fixed
- Dark mode on macOS made the app unusable: input fields forced a white (or
  light-blue, for Wikidata fields) background but never set an explicit text
  color, so Qt5 used the system's dark-mode text color (light) on top of it,
  producing white-on-white text. All stylesheets that force a light background
  now also force a matching dark text color (#1a1a1a), independent of the
  system theme.

## [0.9.6] - 2026-07-07

### Changed
- The collapsible sections use a simple collapse arrow (down = expanded,
  right = collapsed) in the section title instead of a checkbox.
- All input fields have higher-contrast borders; the per-language Information
  wikitext boxes get the same border as the other fields. The Wikidata fields
  keep their light-blue background and gain the same border.
- Form labels are narrower (fixed width, word-wrapped) and the input fields
  take the remaining width — approximately a 30:70 split. The width cap on
  single-value Wikidata fields was removed so they grow with the form.
- All emojis removed from button and checkbox labels.

## [0.9.5] - 2026-07-07

### Added
- After the structured data of an upload includes depicts (P180), the file page
  is purged via `action=purge` with `forcelinkupdate=1`. A plain purge only
  re-renders the page; only the link-table update refreshes category
  membership, so the file leaves the "missing SDC statements" maintenance
  categories immediately instead of waiting for the next re-parse. Purge
  failures are logged and never abort the upload.

## [0.9.4] - 2026-07-07

### Fixed
- Performance: selecting a row decoded the image at full resolution just to
  show the 300x200 preview (~720 ms per click on a 45 MP JPEG in testing). The
  preview now uses the same scaled QImageReader path as the thumbnails
  (~23 ms, ~30x faster). No functional change.

### Audit notes (0.9.4 review)
- Security review found no dangerous calls (no eval/exec/subprocess/pickle),
  HTTPS-only endpoints, request timeouts everywhere, passwords never persisted
  and masked in logs. Known by design: the debug log contains per-file wikitext,
  and the BotPassword is held in memory for auto-relogin.

## [0.9.3] - 2026-07-03

### Changed
- Internal refactor only (no behaviour change): the large `MainWindow` class was
  split across mixin modules — `mw_settings.py` (settings + log helpers),
  `mw_files.py` (login + file table), `mw_editor.py` (row/editor sync, effective
  column, bulk edit) and `mw_upload.py` (upload + validation). `main_window.py`
  keeps `__init__`, the UI builders and `main()`, and `MainWindow` now inherits
  the mixins. `main_window.py` shrank from ~1280 to ~400 lines.

## [0.9.2] - 2026-07-03

### Changed
- Internal refactor only (no behaviour change): the single ~3300-line
  `Cammello.py` was split into a `cammello/` package (constants, logging_setup,
  sdc, exif, api, workers, wikidata, widgets, editors, main_window). `Cammello.py`
  remains as a thin backward-compatible entry point that re-exports the package,
  so `python Cammello.py` and the PyInstaller build keep working. The duplicate
  `IMAGE_EXTS` definition was consolidated into the single ordered tuple in
  `constants.py`.

## [0.9.1] - 2026-07-03

### Added
- The "Upload settings", "Base description" and "Selected file" sections are
  collapsible: click the checkbox in the section title to fold/unfold them.

### Changed
- The per-language Information wikitext field is now a wide (~90% of the row),
  right-aligned, height-resizable multi-line box (drag the grip beneath it).
- Depicts (P180) removed from the base description; it is per-file only. An
  existing `depicts=` in a base description is dropped.

## [0.9.0] - 2026-07-03

### Added
- Each language row in the structured editor has a second field for the
  Information-template wikitext of that language, uploaded as `{{lang|1=…}}`
  (e.g. `{{de|1=…}}`). Existing simple `{{lang|1=…}}` lines in a description are
  loaded into the field automatically; bulk caption edits keep the information
  wikitext intact.

### Note
- Templates whose value contains a nested template (e.g.
  `{{en|1=With {{other}} inside}}`) are intentionally not extracted and remain
  in the extra text unchanged.

## [0.8.8] - 2026-07-03

### Fixed
- Performance: typing in the base description or the upload-settings QID fields
  refreshed every table row on every keystroke (~1.3 s per keystroke at 200
  rows). The Description-column refresh is now debounced (one refresh 250 ms
  after typing stops), skips unchanged cells and batches the repaint; keystroke
  latency at 200 rows is ~3 ms. Upload correctness is unaffected (upload reads
  the underlying data, not the display column).

## [0.8.7] - 2026-07-02

### Changed
- The table shows a single "Description" column containing the combined
  effective text (base + file). The separate per-file description column is
  hidden but kept internally as the editable data store (the side editor writes
  to it and upload reads it). Long entries wrap, rows grow to show the full
  text, and the full text is also shown as a tooltip.

## [0.8.6] - 2026-07-02

### Added
- New read-only table column "Effective (base + file)" that shows, per row, the
  combined description as it will be uploaded: creator/copyright/license (from
  Upload settings) + the base description + the per-file description. It updates
  live when any of those change, making the effect of the base description on
  each file visible in the table.

## [0.8.5] - 2026-07-02

### Changed
- The three section headings (Upload settings, Base description, Selected file)
  are highlighted with a bold, colored title badge.

## [0.8.4] - 2026-07-02

### Fixed
- The per-file editor writes to the table's Description column live on every
  edit again (as before 0.8.2). The 0.8.2 "update on field switch only"
  trigger depended on GUI focus events (editingFinished / focus-out) that did
  not fire reliably in every environment, which could make edits appear not to
  be saved. Live sync uses textChanged and does not depend on focus events.
  The robust item-based commit target from 0.8.3 is kept, so edits still land
  on the correct file after sorting or row removal.

## [0.8.3] - 2026-07-02

### Fixed
- Per-file edits could be written to the wrong row (or appear to go missing)
  after the table was sorted or a row was removed, because the editor tracked a
  fixed row number that then pointed at a different file. The editor is now
  bound to the file's table item, so a commit always targets the correct file
  regardless of sorting or removal; a removed item is detected and skipped.
  The description is committed to the table on field switch and on row change.

## [0.8.2] - 2026-07-02

### Changed
- The per-file editor writes its changes into the table's Description column on
  field switch (a field losing focus / editing finished) rather than on every
  keystroke. Row switching, expert-mode toggle, upload start, bulk edit and
  save-to-file each flush the current edit first, so no edit is lost.

## [0.8.1] - 2026-07-02

### Changed
- The Wikidata suggestion list is larger and more readable: bigger font, wider
  popup and more visible rows.

### Note
- No change was needed for the maintenance category — every upload already
  adds `[[Category:Uploaded with Cammello]]` (present since the early
  "automatic maintenance category" feature). This was verified, not added.

## [0.8.0] - 2026-07-02

### Added
- Wikidata name search on the Creator, Depicts and Created-during fields: type
  a name (e.g. "Harald Krichel") to get a live suggestion list showing label,
  description and QID (Wikidata `wbsearchentities` API). Selecting an entry
  inserts the QID; for the multi-value Depicts field only the current token is
  replaced. These fields now accept free text while typing.
- Pre-upload validation: before uploading, all Wikidata fields (creator,
  copyright, license, depicts, created-during — in the upload settings, the
  base description and every per-file description) are checked to contain valid
  QIDs. If not, the upload is blocked with a list of the offending fields.
- Bulk edit: select several rows (Ctrl/Shift-click) and set one field for all
  of them at once via a dialog — Depicts (with Wikidata search), Categories,
  Caption (en/de) or Date. An empty value clears the field.

### Changed
- The strict "Q + digits only" validator is kept on the Copyright and License
  fields but removed from the now-searchable Creator, Depicts and
  Created-during fields (they are validated before upload instead).

### Note
- The live Wikidata search requires network access to www.wikidata.org.

## [0.7.5] - 2026-07-02

### Added
- Duplicate check when adding files: a file already in the table (matched by
  its normalized absolute source path) is skipped rather than added a second
  time. Works for both drag-and-drop and the file dialog; the status bar
  reports the number of duplicates skipped.
- The file table is sortable by clicking a column header (e.g. "Source file"
  or "Target filename"). Sorting is temporarily disabled while files are being
  inserted so rows are not reshuffled while only partially populated.

## [0.7.4] - 2026-07-02

### Fixed
- Dragging several files onto the table at once loaded only a single file.
  The `viewport().setAcceptDrops()` call introduced in 0.7.3 let Qt's
  built-in item-view drop handling intercept the drop and collapse it to one
  item. The drop-receiving configuration is restored to the 0.7.2 behaviour
  (widget-level `setAcceptDrops` only); the defensive per-file filtering from
  0.7.3 is kept, so a mixed drop of valid and invalid files adds every valid
  file and skips the rest.

## [0.7.3] - 2026-07-02

### Changed
- Creator (P170), Copyright (P6216) and License (P275) moved out of the base
  description into dedicated fields in the "Upload settings" section,
  positioned next to their `{{Information}}` counterparts. Copyright defaults
  to Q73566113, license to Q18199165. The license field is a plain text
  input again (the 0.7.2 dropdown is gone).
- All Wikidata QID fields (creator, copyright, license, depicts,
  created-during) have a light-blue background and a validator that only
  accepts `Q` followed by digits; depicts accepts a semicolon-separated
  list. The grey example labels next to each field are gone.
- On first start with an older profile, `creator=`, `copyright=` and
  `license=` lines are migrated from the saved base description into the new
  upload-settings fields.

### Fixed
- Drag-and-drop no longer breaks when the drop contains a mix of supported
  and unsupported files. Each URL and each file is processed independently:
  unsupported entries, non-existent paths and per-file errors are logged and
  skipped so the rest of the drop still succeeds.

## [0.7.2] - 2026-07-01

### Changed
- Creator (P170), Copyright (P6216), License (P275) and Created during
  (P10408) are shown only in the base editor. They apply to every file in
  the batch; the per-file editor keeps only captions, depicts, categories
  and free-text wikitext.
- Copyright (Q73566113) and license (Q18199165) are preset in the base
  editor instead of appearing as empty example placeholders.
- License is an editable dropdown offering the two most common choices —
  Cc-by-sa-4.0 (Q18199165) and Cc-zero (Q6938433). Any other QID can still
  be typed in.

### Added
- Drag-and-drop of one or many image files onto the file table. Dropping a
  folder adds the image files directly inside it (non-recursive).

## [0.7.1] - 2026-07-01

### Added
- Structured field "Created during (P10408)" for the event a file was
  produced during (e.g. Q124692383, 81st Venice International Film
  Festival).

### Changed
- Single-value Wikidata QID fields (creator, copyright, license, created
  during) use a fixed standard width instead of stretching across the panel.

## [0.7.0] - 2026-07-01

### Changed
- The mode toggle is now "Expert mode" (raw `description_all` text),
  disabled by default. What used to be "Beginner mode" is the standard
  structured editor.
- Multi-value separator for `depicts` and categories is now `;`; `,` is
  still tolerated when reading older data.
- The gallery-suffix field lives on the base editor only; the per-file
  editor drops it.
- The extra-wikitext box starts at two lines and can be drag-resized.
- Copyright (Q73566113) and license (Q18199165) are preset in the base via
  the default base text. Each Wikidata field carries an explanatory hint
  next to it (e.g. `Q73566113 (CC-licensed)`, `e.g. Q640 (Harald Krichel)`).
- Example placeholders now consistently use Harald Krichel / Q640.

### Added
- Dedicated "Categories" field in the structured editor
  (semicolon-separated, without the `[[Category:]]` wrapper).
- Import/export of settings to a plain text file, optionally including the
  currently selected file's description.

## [0.6.0]

### Added
- Beginner mode with structured single-line fields for both the per-file
  and the base description; multilingual captions via a language dropdown
  with "Add language".
- Right panel scrolls so input fields are never compressed; extra-wikitext
  box is multi-line and accepts `#` comment lines (stripped at upload).
- Copyright (Q73566113) and License (Q18199165) default into the base
  section.
- Login dialog: API URL hidden, with a link to Special:BotPasswords and the
  list of required grants.

## [0.5.1]

### Added
- BotPassword-first login, session verification, automatic re-login.
- Automatic maintenance category on uploaded files.
- Saved settings and base description across sessions.

### Fixed
- EXIF capture-date reading.
- Validation warnings for common description typos.

## [0.5.0]

### Changed
- Renamed from CommonsSDC to Cammello.
- Fully English user interface, comments and log messages.
