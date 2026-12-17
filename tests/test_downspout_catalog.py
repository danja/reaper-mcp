import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from reaper_mcp import downspout_catalog as dc

# A cut-down entry in the shape of Downspout's docs/catalog.json (Skream v0.2).
SKREAM = {
    "id": "skream", "label": "Skream", "bundle": "skream.vst3", "version": "0.2.0",
    "description": "Dubstep growl: a scream filter, then a tempo-synced talking mouth.",
    "reaper": {"fx_name": "VST3: Skream (danja)", "vst3_class_id": "2046504473616C636D726B5370536E44",
               "parameter_offset": 2082},
    "roles": ["AudioEffect"], "accepts": ["Audio", "ControlMidi"], "produces": ["Audio"],
    "parameters": [
        {"index": 0, "host_index": 2082, "symbol": "input_gain", "name": "Input Gain", "minimum": -24,
         "maximum": 24, "default": 0, "integer": False, "automatable": False, "output": False,
         "set_via_state": True},
        {"index": 14, "host_index": 2096, "symbol": "talk_rate", "name": "Talk Rate", "minimum": 0, "maximum": 9,
         "default": 6, "integer": True, "automatable": True, "output": False,
         "values": [{"value": 6, "label": "1/8"}, {"value": 8, "label": "1/16"}]},
        {"index": 16, "host_index": 2098, "symbol": "talk_per_note", "name": "Talk Per Note", "minimum": 0,
         "maximum": 1, "default": 1, "integer": True, "toggle": True, "automatable": True, "output": False},
        {"index": 19, "host_index": 2101, "symbol": "mouth_size", "name": "Mouth Size", "minimum": -12,
         "maximum": 12, "default": 0, "unit": "st", "integer": False, "automatable": True, "output": False},
        {"index": 21, "host_index": 2103, "symbol": "mouth", "name": "Mouth", "minimum": 0, "maximum": 100,
         "integer": False, "automatable": False, "output": True},
    ],
}
DRUMKIT = {
    "id": "drumkit", "label": "DrumKit", "bundle": "drumkit.vst3", "description": "Drum instrument.",
    "reaper": {"fx_name": "VST3: DrumKit (danja)"}, "roles": ["Instrument", "DrumInstrument"],
    "accepts": ["DrumMidi", "Midi"], "produces": ["Audio"], "parameters": [],
}
CATALOG = {"plugins": [SKREAM, DRUMKIT]}


class CatalogLookupTests(unittest.TestCase):
    def test_find_by_text_and_terms(self):
        self.assertEqual([p["id"] for p in dc.find_plugins(CATALOG, query="growl")], ["skream"])
        self.assertEqual([p["id"] for p in dc.find_plugins(CATALOG, accepts="DrumMidi")], ["drumkit"])
        self.assertEqual(dc.find_plugins(CATALOG, role="Instrument", query="growl"), [])
        hit = dc.find_plugins(CATALOG, query="skream")[0]
        self.assertEqual(hit["fx_name"], "VST3: Skream (danja)")
        self.assertNotIn("parameters", hit)

    def test_plugin_and_fx_names(self):
        for key in ("skream", "Skream", "skream.vst3", "VST3: Skream (danja)"):
            self.assertIs(dc.get_plugin(CATALOG, key), SKREAM)
        self.assertIs(dc.plugin_for_fx(CATALOG, "VST3: Skream (danja)"), SKREAM)
        self.assertIs(dc.plugin_for_fx(CATALOG, "VST3i: DrumKit (danja)"), DRUMKIT)
        with self.assertRaises(dc.CatalogError):
            dc.plugin_for_fx(CATALOG, "VST3: ReaEQ (Cockos)")

    def test_parameter_by_symbol_or_name(self):
        self.assertEqual(dc.get_parameter(SKREAM, "talk_rate")["host_index"], 2096)
        self.assertEqual(dc.get_parameter(SKREAM, "talk rate")["symbol"], "talk_rate")
        with self.assertRaises(dc.CatalogError):
            dc.get_parameter(SKREAM, "volume")


class ValueConversionTests(unittest.TestCase):
    def test_linear_normalisation_and_round_trip(self):
        p = dc.get_parameter(SKREAM, "mouth_size")
        self.assertEqual(dc.to_normalized(p, -6), (0.25, -6.0))
        self.assertEqual(dc.to_normalized(p, "6"), (0.75, 6.0))
        self.assertEqual(dc.from_normalized(p, 0.25), {"value": -6.0, "unit": "st"})

    def test_value_names_integers_and_toggles(self):
        rate = dc.get_parameter(SKREAM, "talk_rate")
        self.assertAlmostEqual(dc.to_normalized(rate, "1/16")[0], 8 / 9)
        self.assertEqual(dc.to_normalized(rate, 7.6)[1], 8.0)
        self.assertEqual(dc.from_normalized(rate, 6 / 9), {"value": 6, "label": "1/8"})
        toggle = dc.get_parameter(SKREAM, "talk_per_note")
        self.assertEqual(dc.to_normalized(toggle, False), (0.0, 0.0))
        self.assertEqual(dc.to_normalized(toggle, True), (1.0, 1.0))

    def test_rejections(self):
        with self.assertRaisesRegex(dc.CatalogError, "outside"):
            dc.to_normalized(dc.get_parameter(SKREAM, "mouth_size"), 13)
        with self.assertRaisesRegex(dc.CatalogError, "1/8, 1/16"):
            dc.to_normalized(dc.get_parameter(SKREAM, "talk_rate"), "1/7")
        with self.assertRaisesRegex(dc.CatalogError, "read-only"):
            dc.check_writable(dc.get_parameter(SKREAM, "mouth"))
        with self.assertRaisesRegex(dc.CatalogError, "state"):
            dc.check_writable(dc.get_parameter(SKREAM, "input_gain"))
        dc.check_writable(dc.get_parameter(SKREAM, "talk_rate"))


class CatalogFileTests(unittest.TestCase):
    def test_path_order_and_reload(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            path.write_text(json.dumps(CATALOG))
            with patch.dict(os.environ, {"DOWNSPOUT_CATALOG": str(path)}):
                self.assertEqual(dc.catalog_path({"downspout_catalog": "/elsewhere"}), path)
                self.assertEqual(len(dc.load_catalog(dc.catalog_path())["plugins"]), 2)
            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(dc.catalog_path({"downspout_catalog": "/elsewhere"}), Path("/elsewhere"))
            path.write_text(json.dumps({"plugins": [SKREAM]}))
            os.utime(path, (1, 1))
            self.assertEqual(len(dc.load_catalog(path)["plugins"]), 1)
        with self.assertRaisesRegex(dc.CatalogError, "not found"):
            dc.load_catalog(Path("/nonexistent/catalog.json"))

    def test_real_catalog_when_present(self):
        path = dc.DEFAULT_CATALOG
        if not path.exists():
            self.skipTest("no Downspout checkout")
        catalog = dc.load_catalog(path)
        skream = dc.get_plugin(catalog, "skream")
        self.assertEqual(dc.get_parameter(skream, "talk_rate")["host_index"],
                         skream["reaper"]["parameter_offset"] + dc.get_parameter(skream, "talk_rate")["index"])


class SetParameterToolTests(unittest.TestCase):
    """The tool's REAPER calls, with REAPER replaced by stand-ins."""

    def setUp(self):
        from reaper_mcp import downspout_tools

        self.tools = downspout_tools
        registered = {}

        class FakeMcp:
            def tool(self):
                def wrap(fn):
                    registered[fn.__name__] = fn
                    return fn
                return wrap

        downspout_tools.register_tools(FakeMcp())
        self.registered = registered
        names = {2096: "Talk Rate", 2082: "Input Gain", 2101: "Mouth Size"}
        self.params = {i: SimpleNamespace(name=names.get(i, f"MIDI Ch. 1 CC {i}"), normalized=0.0, formatted="")
                       for i in range(2110)}
        fx = SimpleNamespace(name="VST3: Skream (danja)", n_params=2110, params=self.params)
        track = SimpleNamespace(id="track-1", fxs=[fx])
        self.project = SimpleNamespace(tracks=[track])

    def call(self, name, *args):
        with patch.object(self.tools, "get_project", return_value=self.project), \
             patch.object(self.tools, "_catalog", return_value=CATALOG):
            return self.registered[name](*args)

    def test_sets_by_value_name_at_the_host_index(self):
        def fake_set(track_id, fx_index, index, value):
            self.params[index].normalized = value
            return True

        with patch.object(self.tools.RPR, "TrackFX_SetParamNormalized", side_effect=fake_set, create=True) as setp:
            result = self.call("set_downspout_parameter", 0, 0, "talk_rate", "1/16")
        self.assertTrue(result["success"], result)
        setp.assert_called_once()
        self.assertEqual(setp.call_args.args[:3], ("track-1", 0, 2096))
        self.assertAlmostEqual(setp.call_args.args[3], 8 / 9)
        self.assertEqual(result["now"], {"value": 8, "label": "1/16"})

    def test_refuses_state_parameters_and_wrong_names(self):
        with patch.object(self.tools.RPR, "TrackFX_SetParamNormalized", create=True) as setp:
            self.assertIn("state", self.call("set_downspout_parameter", 0, 0, "input_gain", 3)["error"])
            self.params[2096].name = "Something Else"
            self.assertIn("does not match", self.call("set_downspout_parameter", 0, 0, "talk_rate", 2)["error"])
        setp.assert_not_called()

    def test_reads_real_values(self):
        self.params[2101].normalized = 0.75
        result = self.call("get_downspout_parameters", 0, 0, ["mouth_size"])
        self.assertEqual(result["values"], {"mouth_size": {"value": 6.0, "unit": "st"}})


if __name__ == "__main__":
    unittest.main()
