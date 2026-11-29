# Automated tests

`bash tests/run_all.sh` runs 11 suites against fake connectors (`tests/fake2.py`), on a temporary
copy of the project, so no real email or Telegram message is sent and no real data is touched.
The browser suites drive the real dashboard in headless Chromium (Playwright).

Development machine run (Linux, Python 3, Playwright Chromium):

```
OK    run_content_test: 22 checks
OK    run_dash2_test: 28 checks
OK    run_diet_potluck_test: 17 checks
OK    run_extras_test: 66 checks
OK    run_friday_test: 29 checks
OK    run_gate_test: 30 checks
OK    run_groups_test: 26 checks
OK    run_import_test: 12 checks
OK    run_memory_test: 10 checks
OK    run_multihost_test: 65 checks
OK    run_potluck_test: 7 checks

2026-11-29 22:54 UTC  312 checks passed, 0 failed
```

To run them yourself:

```bash
pip install -r tests/requirements-dev.txt && python3 -m playwright install chromium
bash tests/run_all.sh
```

`docs/evidence/tests-sprite.txt` is the same command run on the live agent Sprite (where the
browser suites are skipped, because the Sprite has no Playwright).
