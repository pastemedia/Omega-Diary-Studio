# Omega Diary Studio 1.3.2 performance audit

Compared with 1.3.1 commit 5409eeccfdbe4a001001347e32d17d0757bd192e. The project archive format, binding rules and design-only scope are unchanged.

## Measurements

The workload is a 392-page 2028 English and Meitei Mayek daily diary with monthly dividers. The table gives the median of three alternating runs per revision in the same Linux environment, with Qt offscreen. Each run reports the median of repeated operations. The offscreen widget does not include display or human response time.

| Operation | 1.3.1 | 1.3.2 |
|---|---:|---:|
| Navigate 20 pages | 100.86 ms | 8.48 ms |
| Commit a title edit | 5.02 ms | 5.27 ms |
| Eleven undo snapshot payloads | 12,307,856 bytes | 219,780 bytes |
| Undo and redo together | 102.08 ms | 36.87 ms |
| Preflight | 95.04 ms | 89.72 ms |
| Expand ten personalised cover records | 153.76 ms | 0.06 ms |

History payload size excludes assets, profiles, Qt objects and application overhead. Compression adds about 0.25 ms per title commit in this sample. Preflight varied enough to make its improvement uncertain. The cover measurement excludes rendering, preflight and writing PDFs.

Run the same script from each checkout using the same Python environment. For the old version use an absolute path to the new benchmark script and set PYTHONPATH to the old checkout.

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
$env:PYTHONPATH = (Get-Location).Path
python audit/benchmark.py
python -m unittest tests pro_tests studio_tests upgrade_tests
```

Set OMEGA_TEST_ICC to a CMYK printer profile for the profile-dependent tests. The Windows workflow obtains a verified fixture.

## Findings and changes

- Editor and recovery. Navigation previously serialized the entire document. The editor now updates the page position separately from edit history, creates thumbnails around the viewport and compresses undo snapshots. Returning to the saved revision clears the dirty flag. The recovery timer skips unchanged backups and recreates missing copies.
- Design tools and templates. Full-frame images use Qt implicit sharing. The recent-image cache is limited to 32 entries and 128 MiB of encoded and decoded payload. The open-book preview evicts a single page when full. Regeneration skips copying the main section before replacing it.
- Personalisation, separations and physical proofs. Render-only views share unmodified data. Edited page and object containers are copied before substitution. Treat merge results as read-only. A completed batch is published by moving one folder. Missing glyphs, missing images and invalid dimensions block batch publication.
- Project and PDF I/O. Already compressed JPEG and PNG artwork uses stored ZIP entries. PDF placement releases document, page and bitmap handles even on cancellation or error. PDF creation uses a disk intermediate and reuses an ICC transform within the export. Standard, imposed, separation and PDF/X outputs use staged replacement. Invalid image geometry is reported before resolution arithmetic.
- Validation. Static checks covered all 17 original Python files. Review also covered setup, calendar calculations, multilingual labels, cover geometry, page rules, packaging, dependency pins, installation, signing scripts and workflow configuration. The automated suite exercises those design workflows, including 16-page main sections, 4/8-page extras and four fly pages at each end. Static analysis cannot fully resolve wildcard imports.

## Output comparison and limits

Re-exported a saved 1.3.1 bilingual hardcover test project. PDFium renders at 72 dpi matched byte for byte for the full cover spread and all 408 interior pages. MediaBox, TrimBox and BleedBox values matched throughout. Both files passed pikepdf syntax checks. This comparison covers one fixture and does not certify PDF/X, colour accuracy or physical binding.

Large saves, preflight and rendering still perform synchronous work. Full project archives and embedded artwork still consume memory, and the image cache limit does not cap total process memory. Staged exports require temporary disk space. Dependencies are version-pinned but installation does not verify per-wheel hashes. The installer remains unsigned. Native Windows timing, human script review and physical print tests remain separate checks.
