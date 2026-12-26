import json
import os

from aus_evals.site_data import OUT, cases_json, languages_json, results


def _saved(name: str) -> list[dict]:
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def test_the_site_shows_the_cases_we_have():
    shown = [{k: v for k, v in c.items() if k != "tested"} for c in _saved("cases.json")]
    assert shown == cases_json({}), "run: uv run poe site-data"


def test_the_site_shows_the_sentences_the_bank_says():
    assert _saved("languages.json") == languages_json(), "run: uv run poe site-data"


def test_the_latest_run_decides(tmp_path):
    old, new = tmp_path / "old.jsonl", tmp_path / "new.jsonl"
    row = '{"id": "%s", "passed": %s}\n'
    old.write_text(row % ("a", "false") + row % ("b", "true"))
    new.write_text(row % ("a", "true") + row % ("b", "true") + row % ("b", "false"))
    os.utime(old, (1_000_000, 1_000_000))
    out = results([new, old])
    assert out["a"]["passed"] is True
    assert out["b"]["passed"] is False  # repeated in one run: every repeat must pass
