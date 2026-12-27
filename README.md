# Omega Diary Studio

Windows desktop design software for printed diaries, school exercise books, journals, planners and notepads. The Windows shortcut is **Omega Design Studio**. The editor works locally and includes no inventory, costing or billing tools.

## Start the editor

Use 64-bit Python 3.12 on Windows. Run these commands in the project directory.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Choose **Browse all designs** for 18 cover themes and 42 interior layouts. Create a project, switch between Interior, Master and Cover, then save an editable .omega file. Read the [user guide](README.txt) for setup, language data, shortcuts, colour management and export options.

## Version 1.3.2 release candidate

The [performance audit](audit/REPORT.md) covers navigation, undo history, artwork memory, personalised covers, export integrity and remaining limits. The project format is unchanged.

Reopening a project selects its active tab. Saves check for external edits and missing files. Choose **Save As** with a new name to keep both versions. Date errors replace the page count and disable project creation until corrected.

The [Windows pilot guide](user-testing/Facilitator.txt) accompanies the [offline feedback form](user-testing/Feedback.html). Download the HTML and open it locally.

Start with **Prepress → Create proof package**. Choose a screen proof for a binding trial, or load a printer CMYK profile and export a pair of PDF/X candidates. The package includes a full-size case template, numbered folding dummy, signature map, registration target, date list for dated designs and a SHA-256 manifest. Inspect preflight warnings before printing.

- Compare imported calendar data against a separate approved reference under Publishing. Save missing or conflicting dates to a local review file.
- Measure a printed dummy against the exported geometry. Attach external reports to the exact files checked. Verify the package after transferring it.
- Use the 3D binding view to compare matte, gloss, leather and linen, three metallic foil shades, paper colours and curved open spreads. These are visual simulations.
- Inspect every exported page with PDFium and structural checks. Separate PDF/X conformance tests and physical proof approval remain external.

## Design tools

- Recalculate generated contents references after page changes. Check missing and duplicate dates, margin safety and hardcover fit.
- Use F6 for facing pages. Click the opposite page to edit it. Drag guides from the numbered margins. Use F8 for focus mode and F9 to restore the panels.
- Select up to five date labels, native digits and custom appointment hours. Style selected words, enable OpenType features, fit text or place a single line on an arc.
- Save ruling presets, apply a pattern to one side, design spine lettering and preview finishes and accessories.
- Export cover and interior separately. Main pages round to groups of 16, front and back matter use groups of 4 or 8, and each fly section has 4 pages.

## Testing and Windows packaging

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m unittest -v tests pro_tests studio_tests upgrade_tests
```

Set OMEGA_TEST_ICC to a printer-supplied CMYK profile to include the PDF/X exchange test. CI downloads a checksum-pinned Ghostscript CMYK fixture for tests only. The [Windows workflow](.github/workflows/windows.yml) assembles a bundled Python runtime, builds the NSIS installer, installs it in a disposable Windows runner runs the test suite there and checks uninstallation. Check the [Actions results](../../actions) before relying on a build. A successful run publishes an unsigned installer artifact. The [signing script](sign-windows.ps1) requires a local Authenticode certificate with a private key. Keep credentials and customer projects outside this repository.

## Signing a Windows build

Run the following on the publisher's workstation. Compare the artifact with the digest shown in the successful Actions job summary. Replace the placeholders with the trusted signing certificate thumbprint and the independent build digest.

```powershell
.\sign-windows.ps1 -Installer .\Omega-Design-Studio-1.3.2-x64.exe -Thumbprint '<thumbprint>' -ExpectedSHA256 '<build digest>'
```

The script checks the incoming file, signs a new copy with a local Windows certificate, requests a timestamp and verifies the signed copy. The private key stays in the certificate store. Unsigned builds remain clearly labelled.

## Before production

Review every date and translation against approved sources. The holiday snapshot contains estimates. Supply verified traditional dates in UTF-8 CSV. Recheck annual editions, especially added pages, leap days, changing weekend groups and custom text. Mock-ups simulate finishes. Confirm final board, hinge, spine and turn-in dimensions with the binder. Check separations and PDF/X conformance independently, print a calibration sheet at 100% and fold a physical dummy.

See [third-party notices](NOTICE.txt), [font terms](fonts/LICENSE.txt) and [library licenses](licenses/).
