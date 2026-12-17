"""Downspout plugin catalog: lookup and value conversion, with no REAPER dependency.

The catalog is `docs/catalog.json` in the Downspout repository, generated from the built plugins
(see `docs/catalog.md` there). It gives each plugin's REAPER name and, for every parameter, its
host index, range, value names and flags, so agents need not probe thousands of hidden DPF
parameters or work out normalised values by hand.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULT_CATALOG = Path.home() / "github" / "downspout" / "docs" / "catalog.json"

_cache: dict[str, tuple[float, dict]] = {}


class CatalogError(ValueError):
    """A request the catalog cannot satisfy: unknown plugin or parameter, or a value out of reach."""


def catalog_path(config: dict | None = None) -> Path:
    """DOWNSPOUT_CATALOG, then the config key `downspout_catalog`, then ~/github/downspout/docs/catalog.json."""
    if os.environ.get("DOWNSPOUT_CATALOG"):
        return Path(os.environ["DOWNSPOUT_CATALOG"]).expanduser()
    if config and config.get("downspout_catalog"):
        return Path(config["downspout_catalog"]).expanduser()
    return DEFAULT_CATALOG


def load_catalog(path: Path | str | None = None) -> dict:
    """The parsed catalog, reread when the file changes."""
    path = Path(path) if path else catalog_path()
    if not path.exists():
        raise CatalogError(
            f"Downspout catalog not found at {path}. Set DOWNSPOUT_CATALOG or run "
            "scripts/generate-catalog.sh in the Downspout repository."
        )
    mtime = path.stat().st_mtime
    cached = _cache.get(str(path))
    if cached and cached[0] == mtime:
        return cached[1]
    data = json.loads(path.read_text(encoding="utf-8"))
    _cache[str(path)] = (mtime, data)
    return data


def summary(plugin: dict) -> dict:
    """What an agent needs to choose a plugin, without its parameter list."""
    keys = ("id", "label", "version", "roles", "accepts", "produces", "requires", "genres",
            "recommended_before", "recommended_after", "companions", "cautions")
    out = {k: plugin[k] for k in keys if plugin.get(k)}
    out["fx_name"] = plugin["reaper"]["fx_name"]
    out["description"] = plugin.get("description", "")
    out["parameter_count"] = len(plugin.get("parameters", []))
    return out


def find_plugins(catalog: dict, query: str = "", role: str = "", accepts: str = "",
                 produces: str = "") -> list[dict]:
    """Plugins matching all given filters. query searches id, label and description (case ignored);
    role/accepts/produces match the profile terms, e.g. role="Instrument", produces="DrumMidi"."""
    q = query.lower().strip()
    found = []
    for plugin in catalog["plugins"]:
        text = " ".join([plugin["id"], plugin["label"], plugin.get("description", "")]).lower()
        if q and q not in text:
            continue
        if role and role not in plugin.get("roles", []):
            continue
        if accepts and accepts not in plugin.get("accepts", []):
            continue
        if produces and produces not in plugin.get("produces", []):
            continue
        found.append(summary(plugin))
    return found


def get_plugin(catalog: dict, key: str) -> dict:
    """A plugin by id, label, bundle or REAPER FX name (case ignored)."""
    k = key.strip().lower()
    for plugin in catalog["plugins"]:
        names = {plugin["id"], plugin["label"], plugin["bundle"], plugin["bundle"].removesuffix(".vst3"),
                 plugin["reaper"]["fx_name"]}
        if k in {n.lower() for n in names}:
            return plugin
    raise CatalogError(f"No Downspout plugin called {key!r}. Use find_downspout_plugins to list them.")


def plugin_for_fx(catalog: dict, fx_name: str) -> dict:
    """The plugin behind an FX instance as REAPER names it ("VST3: Skream (danja)"); a user-renamed
    instance is matched by its label if that is unambiguous."""
    name = fx_name.strip()
    for plugin in catalog["plugins"]:
        if name == plugin["reaper"]["fx_name"] or name.lower() == plugin["label"].lower():
            return plugin
    matches = [p for p in catalog["plugins"] if f"{p['label']} (" in name]
    if len(matches) == 1:
        return matches[0]
    raise CatalogError(f"FX {fx_name!r} is not a Downspout plugin known to the catalog.")


def get_parameter(plugin: dict, key: str) -> dict:
    """A parameter by symbol or by name (case ignored)."""
    k = key.strip().lower()
    for param in plugin["parameters"]:
        if param["symbol"].lower() == k or param["name"].lower() == k:
            return param
    raise CatalogError(f"{plugin['label']} has no parameter {key!r}.")


def to_normalized(param: dict, value) -> tuple[float, float]:
    """(normalised 0..1, real value) for a real value, a value name ("Sine"), or a bool for toggles.
    DPF's VST3 normalisation is linear in the parameter's range, also for log and integer parameters."""
    if isinstance(value, str):
        text = value.strip()
        for v in param.get("values", []):
            if v["label"].lower() == text.lower():
                value = v["value"]
                break
        else:
            try:
                value = float(text)
            except ValueError:
                names = ", ".join(v["label"] for v in param.get("values", [])) or "none"
                raise CatalogError(f"{param['name']}: {text!r} is not a number or a value name ({names}).") from None
    if isinstance(value, bool):
        value = 1.0 if value else 0.0
    real = float(value)
    lo, hi = float(param.get("minimum", 0.0)), float(param.get("maximum", 1.0))
    if not lo <= real <= hi:
        raise CatalogError(f"{param['name']}: {real:g} is outside {lo:g} to {hi:g}.")
    if param.get("integer"):
        real = float(round(real))
    return ((real - lo) / (hi - lo) if hi > lo else 0.0), real


def from_normalized(param: dict, normalized: float):
    """The real value for a normalised one, with its value name when the parameter has names."""
    lo, hi = float(param.get("minimum", 0.0)), float(param.get("maximum", 1.0))
    real = lo + float(normalized) * (hi - lo)
    if param.get("integer"):
        real = float(round(real))
    out = {"value": int(real) if param.get("integer") else round(real, 6)}
    for v in param.get("values", []):
        if abs(float(v["value"]) - real) < 1e-6:
            out["label"] = v["label"]
    if param.get("unit"):
        out["unit"] = param["unit"]
    return out


def check_writable(param: dict) -> None:
    """Raise for parameters a host write cannot change."""
    if param.get("output"):
        raise CatalogError(f"{param['name']} is a read-only output.")
    if param.get("set_via_state"):
        raise CatalogError(
            f"{param['name']} is saved as plugin state and ignores host writes: set it in the "
            "plugin's panel, or by writing the plugin's state."
        )
