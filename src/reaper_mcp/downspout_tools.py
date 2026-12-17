"""MCP tools for Downspout plugins, driven by the Downspout catalog (see downspout_catalog.py)."""

import logging
from typing import Optional

from reapy import reascript_api as RPR

from reaper_mcp.config import load_config
from reaper_mcp.connection import get_project
from reaper_mcp.downspout_catalog import (
    CatalogError, catalog_path, check_writable, find_plugins, from_normalized, get_parameter, get_plugin,
    load_catalog, plugin_for_fx, summary, to_normalized,
)

logger = logging.getLogger("reaper_mcp.downspout_tools")


def _catalog() -> dict:
    return load_catalog(catalog_path(load_config()))


def _fx_param_name(fx, host_index: int) -> str:
    return fx.params[host_index].name


def _resolve(track_index: int, fx_index: int, parameter: str):
    """The FX, its catalog plugin and parameter, after checking REAPER names that host index the same."""
    project = get_project()
    track = project.tracks[track_index]
    fx = track.fxs[fx_index]
    plugin = plugin_for_fx(_catalog(), fx.name)
    param = get_parameter(plugin, parameter)
    host_index = param.get("host_index")
    if host_index is None:
        raise CatalogError(f"The catalog has no host index for {plugin['label']} (its VST3 probe failed).")
    if host_index >= fx.n_params:
        raise CatalogError(f"{fx.name} has {fx.n_params} parameters; the catalog expects index {host_index}. "
                           "Is the installed plugin older than the catalog?")
    actual = _fx_param_name(fx, host_index)
    if actual != param["name"]:
        raise CatalogError(f"REAPER names parameter {host_index} {actual!r}, not {param['name']!r}: the installed "
                           f"{plugin['label']} does not match the catalog (rebuild/reinstall, or regenerate the catalog).")
    return track, fx, plugin, param, host_index


def register_tools(mcp):

    @mcp.tool()
    def find_downspout_plugins(query: str = "", role: str = "", accepts: str = "", produces: str = "") -> dict:
        """
        Find Downspout plugins in the catalog. All filters are optional and combine.
        query: text in the id, name or description (e.g. "growl", "reverb").
        role: MidiGenerator, MidiProcessor, Instrument, AudioEffect, Controller, Utility, AudioMixer,
              DrumInstrument, BassInstrument, PerformanceInstrument.
        accepts / produces: Audio, AudioSidechain, Midi, ControlMidi, DrumMidi, BassMidi, MelodyMidi,
              HarmonyMidi, MultiPartMidi.
        Each result gives fx_name (pass to add_fx), what goes before/after it, and cautions.
        """
        try:
            plugins = find_plugins(_catalog(), query, role, accepts, produces)
            return {"success": True, "count": len(plugins), "plugins": plugins}
        except Exception as e:
            return {"success": False, "error": str(e)}

    @mcp.tool()
    def describe_downspout_plugin(plugin: str, parameter_filter: str = "", include_outputs: bool = False) -> dict:
        """
        Full catalog entry for one Downspout plugin (by id, name or REAPER FX name): ports, CC map,
        state keys and parameters with symbol, range, default, unit, value names and notes.
        parameter_filter keeps parameters whose symbol or name contains the text. Read-only
        outputs (meters, status) are left out unless include_outputs is true.
        """
        try:
            entry = get_plugin(_catalog(), plugin)
            out = summary(entry)
            for key in ("reaper", "ports", "cc_map", "conductor", "state", "parameter_notes", "programs"):
                if entry.get(key):
                    out[key] = entry[key]
            f = parameter_filter.lower()
            out["parameters"] = [
                p for p in entry["parameters"]
                if (include_outputs or not p.get("output"))
                and (not f or f in p["symbol"].lower() or f in p["name"].lower())
            ]
            return {"success": True, "plugin": out}
        except Exception as e:
            return {"success": False, "error": str(e)}

    @mcp.tool()
    def set_downspout_parameter(track_index: int, fx_index: int, parameter: str, value: float | bool | str) -> dict:
        """
        Set a Downspout plugin parameter by symbol or name, in real units: "-6" (dB), "120",
        a value name such as "Sine" or "1/8", or "true"/"false" for switches. The tool finds the
        host index behind DPF's hidden parameters, checks REAPER's name for it, converts to the
        normalised value and reads the result back. Refuses read-only outputs and parameters the
        plugin keeps as state (those ignore host writes).
        """
        try:
            track, fx, plugin, param, host_index = _resolve(track_index, fx_index, parameter)
            check_writable(param)
            raw = value
            if isinstance(value, str) and value.strip().lower() in ("true", "false", "on", "off") and param.get("toggle"):
                raw = value.strip().lower() in ("true", "on")
            normalized, real = to_normalized(param, raw)
            ok = bool(RPR.TrackFX_SetParamNormalized(track.id, fx_index, host_index, normalized))
            if not ok:
                return {"success": False, "error": "REAPER rejected the parameter value"}
            now = fx.params[host_index]
            return {
                "success": True,
                "plugin": plugin["label"],
                "parameter": param["symbol"],
                "host_index": host_index,
                "requested": real,
                "normalized": normalized,
                "now": from_normalized(param, float(now.normalized)),
                "formatted": now.formatted,
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    @mcp.tool()
    def get_downspout_parameters(track_index: int, fx_index: int, parameters: Optional[list[str]] = None,
                                 include_outputs: bool = False) -> dict:
        """
        Read Downspout parameters in real units, by symbol or name; with no list, every control
        (and meters/status too if include_outputs). Reads only the parameters asked for, so it is
        quick even on plugins with thousands of hidden host parameters.
        """
        try:
            project = get_project()
            fx = project.tracks[track_index].fxs[fx_index]
            plugin = plugin_for_fx(_catalog(), fx.name)
            if parameters:
                params = [get_parameter(plugin, p) for p in parameters]
            else:
                params = [p for p in plugin["parameters"] if include_outputs or not p.get("output")]
            values = {}
            for p in params:
                if p.get("host_index") is None or p["host_index"] >= fx.n_params:
                    values[p["symbol"]] = {"error": "not reachable at the catalog's host index"}
                    continue
                values[p["symbol"]] = from_normalized(p, float(fx.params[p["host_index"]].normalized))
            return {"success": True, "plugin": plugin["label"], "fx_name": fx.name, "values": values}
        except Exception as e:
            return {"success": False, "error": str(e)}
