"""Translations: every language has the same keys and placeholders as English, every key used in the code exists."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
INTEGRATION = ROOT / "custom_components/viomi_local"
EN = json.loads((INTEGRATION / "translations/en.json").read_text(encoding="utf-8"))
LANGUAGES = sorted(p.stem for p in (INTEGRATION / "translations").glob("*.json") if p.stem != "en")
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def flatten(data: dict, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            out.update(flatten(value, path))
        else:
            out[path] = str(value)
    return out


@pytest.mark.parametrize("language", LANGUAGES)
def test_same_keys_and_placeholders(language: str) -> None:
    en = flatten(EN)
    other = flatten(json.loads((INTEGRATION / f"translations/{language}.json").read_text(encoding="utf-8")))
    assert sorted(set(en) - set(other)) == [], f"missing in {language}"
    assert sorted(set(other) - set(en)) == [], f"only in {language}"
    wrong = {k: (PLACEHOLDER.findall(en[k]), PLACEHOLDER.findall(other[k])) for k in en
             if sorted(PLACEHOLDER.findall(en[k])) != sorted(PLACEHOLDER.findall(other[k]))}
    assert wrong == {}, f"placeholders differ in {language}"


def test_keys_used_in_code_exist() -> None:
    """translation_key="..." in the code: as exception message or entity name."""
    entity_keys = {key for platform in EN["entity"].values() for key in platform}
    missing = []
    for file in INTEGRATION.glob("*.py"):
        for key in re.findall(r'translation_key\s*=\s*"(\w+)"', file.read_text(encoding="utf-8")):
            if key not in EN["exceptions"] and key not in entity_keys:
                missing.append(f"{file.name}: {key}")
    assert missing == []


def test_actions_and_fields_translated() -> None:
    services = yaml.safe_load((INTEGRATION / "services.yaml").read_text(encoding="utf-8"))
    for name, spec in services.items():
        assert name in EN["services"], name
        for field in (spec or {}).get("fields", {}):
            assert field in EN["services"][name]["fields"], f"{name}.{field}"
        for field in (spec or {}).get("fields", {}).values():
            key = ((field or {}).get("selector") or {}).get("select", {}).get("translation_key")
            if key:
                assert key in EN["selector"], key


@pytest.mark.skipif(shutil.which("node") is None, reason="node is needed to read the card texts")
def test_card_texts_complete() -> None:
    """Card texts (frontend/viomi-cards.js): every language has the English keys; functions take the same arguments."""
    script = r"""
      const src = require('fs').readFileSync(process.argv[1], 'utf8');
      const m = src.match(/const TEXT = (\{[\s\S]*?\n\});/);
      const TEXT = eval('(' + m[1] + ')');
      const out = {};
      for (const [lang, t] of Object.entries(TEXT))
        out[lang] = Object.fromEntries(Object.entries(t).map(([k, v]) => [k, typeof v === 'function' ? v.length : -1]));
      console.log(JSON.stringify(out));
    """
    res = subprocess.run(["node", "-e", script, str(INTEGRATION / "frontend/viomi-cards.js")],
                         capture_output=True, text=True, check=True)
    texts = json.loads(res.stdout)
    en = texts.pop("en")
    assert texts, "only English found"
    for lang, keys in texts.items():
        assert sorted(set(en) - set(keys)) == [], f"card texts missing in {lang}"
        assert sorted(set(keys) - set(en)) == [], f"card texts only in {lang}"
        assert {k: v for k, v in keys.items() if v != en[k]} == {}, f"card text type/arguments differ in {lang}"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is needed to run the cards")
@pytest.mark.parametrize(("language", "word", "error"), [("en", "Map with rooms", "Please"), ("de-DE", "Karte mit", "Bitte"),
                                                        ("fr", "Map with rooms", "Please")])
def test_card_texts_without_hass(language: str, word: str, error: str) -> None:
    """Card picker and configuration errors use the language of the page, not always German."""
    script = r"""
      const cards = {};
      globalThis.HTMLElement = class { attachShadow() { return {}; } };
      globalThis.window = globalThis;
      globalThis.customElements = { get: (n) => cards[n], define: (n, c) => { cards[n] = c; } };
      globalThis.document = { querySelector: () => null, documentElement: { lang: process.argv[2] } };
      console.info = () => {};
      (0, eval)(require('fs').readFileSync(process.argv[1], 'utf8'));
      const out = { descriptions: window.customCards.map((c) => c.description), errors: [] };
      for (const c of window.customCards)
        try { new cards[c.type]().setConfig({}); } catch (e) { out.errors.push(e.message); }
      console.log(JSON.stringify(out));
    """
    res = subprocess.run(["node", "-e", script, str(INTEGRATION / "frontend/viomi-cards.js"), language],
                         capture_output=True, text=True, check=True)
    out = json.loads(res.stdout)
    assert out["descriptions"][0].startswith(word) and len(out["descriptions"]) == 2
    assert len(out["errors"]) == 2 and all(e.startswith(error) for e in out["errors"])
