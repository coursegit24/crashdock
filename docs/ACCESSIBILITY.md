# Accessibility

Target: WCAG 2.2 level AA. An automated check on 28 December 2026 found no open faults on the eight play pages and the results
page, at desktop and phone width.

**This is not a claim of full conformance.** Automated tools find only some faults. No one has yet tested CrashDock with a screen
reader or with disabled users, and that is the next step.

* Every page works with a keyboard, has a visible focus ring and reflows at 360 pixels.
* Results are announced, and never shown by colour alone.
* Motion stops when the system asks for less.
* The freight release page works in English, Spanish and French, and marks the language of each part.

CI plays every case in a real browser and repeats the audit on each change. Run it yourself:

```bash
pip install playwright && playwright install chromium
npm pack axe-core && tar xzf axe-core-*.tgz
python scripts/check_pages.py package/axe.min.js
```
