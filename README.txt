OMEGA DESIGN STUDIO 1.3.2   /   Windows x64

Install with Omega-Design-Studio-1.3.2-x64.exe. No separate Python install is needed.
Launch Omega Design Studio from Start or the desktop. Files are local. Keep all
projects outside the installation folder. Exit the app before reinstalling.
Windows Settings > Apps > Omega Design Studio removes the runtime.

The app installs alongside Stationery Studio. Open older projects via File > Open.
Projects containing business data open as unsaved design copies. Save under a new
name to keep the original file. Only artwork and design settings carry over.

1. Choose New project. Choose the product type, year or undated page count,
   trim, margins, gutter and bleed. Change units for trim and margin settings.
   Use the Cover tab for board sizes and spine settings. Zero spine estimates
   thickness from sheet count. Board width and height are per board. Confirm
   dimensions, spine, hinges and turn-ins with your binder.
2. Set languages and edit labels. A CSV can have a date,name,region header.
   Use ISO dates and UTF-8. Example: 2028-01-26,Republic Day,National
   Region is optional. Entries are merged by date. Supply your own holiday
   list. Check translations locally, especially Meitei Mayek, before printing.
3. Click Create project. Interior pages are individually editable. Use + Add
   for additional sections. Choose Master for repeating items such as logos,
   advertising and page numbers. Master items sit behind the page artwork.
   Choose Cover to edit the front, back or spread. A dot in Layers means
   locked. Unlock to edit. Inspect the spine again after changing page count.
4. Select an item, drag it or edit properties in mm. X on odd interiors is
   relative to the gutter. Double-click text or use Edit text. Enter a hex
   colour or e.g. cmyk 0 0 0 100. Use Ctrl+click for multiple selections,
   Edit for alignment/grouping and Ctrl+wheel to zoom. Guides do not print.
5. Ctrl+S saves a portable .omega project with embedded artwork and profile.
   Save template creates a reusable .otpl. A recovery copy is written every
   30 seconds while changed. Each tab has a recovery file. System fonts beyond
   the bundled Noto families need to be installed on the destination PC.
6. Choose Output > Printer ICC for the press's CMYK profile. Without it,
   conversions are generic. Run Preflight, inspect text and full bleed,
   then export separate cover and interior PDFs. Trim and bleed boxes and
   crop marks are included. Proof PDF places covers first and omits marks.
   PNG and JPEG export the current trimmed page at 300 dpi. PDF/X certification is external. Print a physical proof at 100%.

Development: Python 3.12, pip install -r requirements.txt, python main.py.
Tests: python tests.py (set QT_QPA_PLATFORM=offscreen for headless use).
For Windows packaging, extract the official CPython 3.12.10 embedded amd64
ZIP into a fresh runtime folder, then pip install --target <runtime> with
-r requirements.txt --platform win_amd64 --python-version 312 --only-binary=:all:
Create ../shared/downloads, then compile installer.nsi with NSIS 3.11 using
makensis -DRUNTIME=<absolute-runtime-path> installer.nsi (Linux host).

VERSION 1.3   /   PROOFING

Publishing > Compare calendar sources reads a second, approved UTF-8 CSV.
For holidays use date,name or a date column followed by language codes.
For traditional dates provide date,label for each day in the project.
Use ISO dates. Review missing, additional and conflicting entries. Save the
JSON comparison with the reference checksum. It compares project data only.
Check manually edited text on the page. The supplied dates are estimates.
Select Off when creating a project to work exclusively from a supplied list.

Output > 3D binding offers matte, woven linen, leather and gloss surfaces.
Choose a metallic shade for Foil-tagged art, adjust the light and select a
paper tone and background. Preview an open spread or rotate a closed book.
Save mock-up exports a PNG up to 3200 pixels on the long side. These visual
effects never alter the printable artwork.

Prepress > Create proof package makes a new local folder. Choose a screen
proof or a PDF/X candidate pair with an embedded printer CMYK profile.
Use the separate named plates export for foil or other spot work.
Review preflight.txt even after export. The package contains your design
and can include dates and personal text. Share it only with your printer.

1. Save actual press settings in Sheet imposition. Without them the trial
   uses a calculated sheet size and a thread-sewn 16-page maximum.
2. Print scale-and-register.pdf on both sides at 100%. Measure the square.
3. Print fold-test.pdf at actual size on the specified parent sheet.
   Use fold-map.csv with the sheet map and confirm reading order, grain,
   creep, side and head direction. The dummy uses one layout per sheet.
4. Wrap case-template.pdf around a bound sample and confirm the dimensions.
   Use Record physical measurements to enter the measured values, reviewer
   and a tolerance agreed with the binder. The initial value of 0.5 mm is
   editable. This dimensional check cannot judge appearance or fold quality.
5. Use an independent PDF/X validator for each print candidate. Archive
   reports using Attach proof reports. The reviewer records each outcome.
   No automated approval is inferred. The program only links the supplied
   evidence to the file checksums. External review records are private.
6. Verify proof package checks listed files and recorded review copies for
   changes. Keep the original manifest separately. SHA-256 comparisons
   detect changes but do not authenticate a reviewer. trial-record.txt
   stays editable. Generate a new package after changes to the design.

WORKSPACE AND PRINT CHECKS
Install over 1.1 or 1.2 after closing the editor and backing up projects.
Older daily or weekly projects with recognised date labels open as unsaved
copies when upgraded. Check legacy calendars and save under a new name.

F6 toggles a spread. Click the other page to switch editing sides. F8 hides
the panels and F9 restores them. Workspace > Keyboard shortcuts customises
commands. Drag guides from the top or left scales. Drag them off the page
to remove them. Edit > Baseline grid sets a nonprinting reference grid.
Drag the upper-right circle to rotate, holding Shift for 15 degree steps.
Use Ctrl+Shift+R to scale unlocked selections. Hidden layers do not print.

In Text properties, select Style selected words to apply a font and colour.
Editing the full story resets range formatting. Arcs support a single line
without range formatting. OpenType features depend on the selected font.
Shrink to fit has a minimum size. Check preflight and proof at final size.

Choose up to five languages and a numeral system. Short weekday labels in
mini calendars follow the primary language. Select adjacent months on the
Dates tab. Verify readability at final size. Holiday CSV also accepts a
language-coded header such as date,en,mni-Mtei,mni-Beng,hi,bn. Supply dates
in YYYY-MM-DD form and use approved translations. The included holiday
snapshot is partial. Reimport events and traditional dates for each year.
New yearly edition maps daily layouts by date and other layouts by folio.
Review added artwork, holidays, changed weekend pairs, manual text, moved
pages and leap days. Keep the old file. Date checks use page metadata and
cannot detect arbitrary changes to the text displayed on an existing page.

In Cover, automatic boards use trim plus 3 mm width and 6 mm height. These
are starting allowances. Disable the option for binder specifications.
Spine lettering requires at least 4 mm. Use Insert > Spine title to update
it. Recheck after pagination changes. A narrower spine hides the title.
Open 3D binding to simulate accessories or export a PNG. Foil, Emboss,
Deboss and Spot UV previews follow named plates on the cover. Mock-ups
do not model press behaviour or reproduce physical surface reflectance.

Choose a ruling type, select a preset and press Load. Save preset stores
custom patterns locally by type. In the editor open Ruling with a pattern
selected, enable batch changes and choose either side or both. Geometry
allows independent horizontal and vertical spacing. Four-line and double
ruling accept optional comma-separated colours, one per line.

Output > Preflight > Save report exports warnings. Output > Verify exported
PDF compares a separate cover or interior PDF with the project and renders
every page using PDFium. Printer ICC soft proof in CMYK and ink coverage
uses an RGB screen raster converted through the printer profile. Confirm
colours, plate names, safe margins and the binding with physical proofs.
PDF/X certification requires independent validation.

DESIGN SHORTCUTS
Press Ctrl+D to duplicate a selection with a 3 mm offset. Click the canvas
and use arrow keys to move selected objects by 1 mm. Hold Ctrl for 0.1 mm
or Shift for 5 mm. Locked objects stay in place.

Edit > Design colours (Ctrl+Shift+K) previews matching colour replacements.
Choose the range and lock setting first. Changing either resets the draft.
Select an original colour and click a theme swatch or Choose colour.
Use the page selector above the preview to inspect results. Apply colours
records one undo step. Spot plates and embedded images are excluded.
The screen picker supplies RGB colours. Recheck output with your printer ICC.

Select an image and choose Visual crop. Shift-drag to draw a crop and drag
inside to move it. Match frame ratio keeps proportions when filling the frame.
Full image restores the original. Use Crop by percentage for numeric control.

NOTEBOOK RULING
Choose a page template under New project, then Preview and customise ruling.
For grouped lines, group pitch is the distance between the first lines of
successive groups. Line gap is the distance between lines within one group.
A 10 mm graph square with 10 subdivisions gives 1 mm minor squares.
The margin offset is measured from the left edge of the ruling object.
Select any existing pattern and click Ruling on the toolbar to change it.
The optional checkbox applies the same settings to unlocked interior objects
of that pattern type. Ctrl+Z undoes the whole change. With no rule selected,
Ruling inserts a new pattern. Existing old projects retain their original
patterns until you explicitly edit them.

PRINT SECTIONS
New project > Sections shows page counts before you create the book.
The interior PDF contains, in order, 4 front fly pages, optional preface,
main pages in groups of 16, optional back matter and 4 back fly pages.
Choose 4 or 8 independently for each optional section. Enter zero to omit.
Extra pages in new undated books use the chosen template. Dated books and
later edits use blank pages for padding. Any added artwork is preserved.
The master and automatic numbering begin on main page 1. Front and back
matter, fly pages and automatic blanks start without master artwork.
Use the section dropdown to jump between sections. Click Sections to change
preface and back matter counts. Reducing a section requires moving or removing
any artwork on pages to be dropped. Fly pages accept artwork but their count
is fixed. Insertions and deletions recalculate padding within their section.
Auto spine uses all sections. Set individual calipers in Prepress > Paper thickness and spine. A manual spine overrides the calculation.
Earlier projects open as main content with automatic new fly and padding
pages. Save a separate copy. If the old design already included fly pages or
front/back matter, review the page order before sending the new PDF to press.

DESIGN TOOLS
File > Design collection opens 18 editable styles. The Cover tab selects the
style independently of page layout. Drag local image files onto the canvas.
Drag a layer to change stacking order, or drag page thumbnails within a
section. Use Insert > Vector path to click nodes, drag to move, right-click
to delete, and apply smoothing or fill. Text properties include tracking and
extra word spacing in points. The 3D binding view shows the closed book.
Drag to rotate, scroll to zoom. It is a visual mock-up, not a colour proof.

Holidays defaults to MN (India plus three fixed Manipur observances) for
2020–2035. IN is national only. Other state codes add available state dates
from the holidays 0.111 snapshot. Estimated and local dates need checking.
The snapshot is not a complete government list. Use Off to disable automatic
dates. CSV entries override automatic entries for the same date. Update before
creating the book. Existing projects retain their dates.

Prepress > Sheet imposition
Choose 4, 8, 16 or 32 pages maximum per duplex sheet. Enter actual sheet size,
edge allowance and binding settings. The sheet map
shows each side's positions, orientation and fold order. Export places vector
pages at actual size with bleed and trim ticks. Section boundaries are never
crossed. A smaller form is used for the remainder. The planner repeats each form on a parent sheet. Covers are supplied separately. Begin with BACK facing up. Trim stock to the planned block and check grain,
turn direction, fold sequence, gutters and binding against a folded dummy.
Select Save layout and then save the project.

Prepress > PDF/X export
Select a printer-supplied CMYK output ICC under Output. Export either the
cover or interior. PDF/X-1a:2003 requires opaque artwork, including image
files without alpha channels. PDF/X-4 permits transparency. Candidates are
checked for structural errors and output intent, not independently certified.
Validate with your printer's PDF/X preflight before release. Imposed PDFs and
CSV exports use the standard press PDF path, not the PDF/X conversion.

Prepress > Personalise from CSV
Add {{Name}} and other exact column names as editable text. Select Cover,
Interior or Both and a UTF-8 comma-separated customer list. Use a local
destination with sufficient space. Output files follow CSV order, starting
at 00001, inside a new timestamped folder. Missing fields and detected text
overflows stop the batch. Test with a small list and inspect before printing.

Verification
File > Run self-test exercises project persistence, calendar generation,
PDF generation and imposition maps. File > Print calibration PDF produces a
two-sided A5 proof with a 100 mm square. Print at actual size and compare
registration, stroke weights and colour. Check the final job on actual stock.
Development tests: python -m unittest tests pro_tests studio_tests upgrade_tests
Set OMEGA_TEST_ICC to a local CMYK press ICC to include the PDF/X tests.

WORKSPACE
Install alongside the previous edition. Keep separate project copies for
older software. Only open trusted artwork and projects. File > New and Open
use a new tab when a project is already open. Detach the page and layer
panels by dragging their title bars. Workspace brings back closed panels.
Smart align snaps edges and centres. Publishing includes equal spacing,
find and replace, reusable style snapshots, left/right or page master
assignment, and frame linking. Select text frames on one page, then Link
and flow frames. Editing the linked story redistributes words. Reapply after
resizing. Remaining text goes into the last frame. Check overflow there.
Duplicate a master through Publishing, then edit it in the Master view.

Choose a product in the gallery for 18 designs across 42 interior types.
These are combinations of theme and layout. Practical books start ruled
then alternate blank pages. Enter a school name to include student, teacher
and date fields. Custom rules take millimetre offsets separated with commas.
Use the Dates tab for fiscal (April), academic and inclusive custom ranges.
Daily options include approximate lunar age, not an authoritative lunar
calendar. Use Holidays > Load Meitei dates for a verified UTF-8 file with
date,label columns. One entry per ISO date. Import a separate holiday list
for state and national notices. Daily/weekly text uses the supplied labels.
New yearly edition rebuilds main pages in a fresh tab, retaining covers,
masters and front/back matter. Recheck holidays and import dates for the new
year. Matching page layouts and added artwork can transfer. Review each edition.

SVG placement uses Qt's supported SVG subset. PDF placement rasterises
pages to PNG at 300 dpi and fills existing page slots in the same section.
Use Publishing to create QR or Code 128 artwork, tables with merged cells,
gradient fills, hard shadows or ellipse clips. Cubic paths use one initial
node plus two controls and an endpoint per segment. Scan sample codes
before printing. Merging cells displays the upper-left value only.

SHEET LAYOUT
Sizes are directional, with height along grain. The planner centres repeats
of one signature per press form, with symmetric gripper and side allowances.
It does not mix different signatures on one sheet or rotate against grain.
Sheetwise produces front and reverse. Work and turn uses one form twice
around the vertical axis. Work and tumble uses a horizontal flip. In
either case separate the repeats before following the sheet map.
Thread sewn pages meet at the fold. Perfect uses the specified grind gap.
Saddle stitch uses nested four-page forms per section. Creep is a manual
increment per nested sheet. Spiral and Wire-O show non-printing punch
guides for 4:1 and 3:1 pitches. Check binding allowances and actual dies.
Print and fold a full-size dummy before any production run.

Prepress > Assign ink or finish tags unlocked vector or text objects.
Supply the exact spot name and use a consistent alternate process colour.
No licensed Pantone library is supplied. Named separations PDF is the
dedicated export for spot colours, foil, emboss and UV. Tagged plates are
placed above process art. Manual spread applies to lines, rectangles and
borders. Validate overprint and traps in the printer's RIP. Standard,
imposed, personalised and PDF/X exports use process artwork instead.
CMYK and TAC previews sample an RGB proof and are indicative only.

Windows acceptance check
On a Windows test PC run validate-windows.cmd from the installed runtime
folder under %LOCALAPPDATA%\Programs\OmegaDesignStudio. It uses bundled
Python, logs results to %TEMP%, and skips the ICC test unless OMEGA_TEST_ICC
points to a CMYK output profile. Also launch via the shortcut and check save,
reload, text shaping, drag/drop, PDF export and printing on Windows 10/11.

VERSION 1.3.1   /   SAVE SAFETY AND DATES

Opening the same project again in this workspace selects its tab. Templates still open as independent copies. Save As cannot replace another open tab. If another app changes your file, choose Save As with a new name to preserve both versions. Cancel keeps your current edits. Overwrite deliberately replaces the disk version. Recreate writes a missing file again. Recovery opens as an unsaved copy.

A daily custom range can span 1 through 732 days including both dates. Check the Dates tab if the total disappears. Set the end on or after the start. Academic and financial periods must start by 9998.

VERSION 1.3.2   /   PERFORMANCE AND EXPORTS

Navigating pages no longer snapshots the diary. Undo uses compressed snapshots. Undoing back to the saved state clears the unsaved indicator. Recovery checks still run every 30 seconds and skip unchanged copies.

PDF exports use temporary disk space while rendering and replacing the destination. Keep space free on the system drive and in the export folder. If export fails, check the error and free space before retrying. Batch personalisation now stops for missing glyphs, missing images and invalid artwork sizes.
