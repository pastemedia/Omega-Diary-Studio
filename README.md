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

## Version 1.2 release candidate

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

Set OMEGA_TEST_ICC to a printer-supplied CMYK profile to include the PDF/X exchange test. The [Windows workflow](.github/workflows/windows.yml) assembles a bundled Python runtime, builds the NSIS installer, installs it in a disposable Windows runner and runs tests there. Check the [Actions results](../../actions) before relying on a build. A successful run publishes an unsigned installer artifact. The [signing script](sign-windows.ps1) requires a local Authenticode certificate with a private key. Keep credentials and customer projects outside this repository.

## Before production

Review every date and translation against approved sources. The holiday snapshot contains estimates. Supply verified traditional dates in UTF-8 CSV. Recheck annual editions, especially added pages, leap days, changing weekend groups and custom text. Mock-ups simulate finishes. Confirm final board, hinge, spine and turn-in dimensions with the binder. Check separations and PDF/X conformance independently, print a calibration sheet at 100% and fold a physical dummy.

See [third-party notices](NOTICE.txt), [font terms](fonts/LICENSE.txt) and [library licenses](licenses/).
