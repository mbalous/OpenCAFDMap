"""Definitions made on demand are relabelled after a definitions update, with or without a definition DB (issue #7)."""
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ocm"))
import pipeline  # noqa: E402


class Workspace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.P = types.SimpleNamespace(workspace=self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _cafd(self, series, name="cafd_00002660_007_003_075.xml.gz"):
        d = os.path.join(self.tmp.name, "runtime_cafd", series)
        os.makedirs(d, exist_ok=True)
        if name:
            open(os.path.join(d, name), "wb").close()

    def _P(self, series="G020"):
        return types.SimpleNamespace(workspace=self.tmp.name, db=os.path.join(self.tmp.name, f"cafd_defs_{series}.sqlite"),
                                     cfg={"series": series, "cheat_sheets_dir": ""},
                                     contributed_xmls=lambda _kind: [])

    def _run(self, fn, series="G020", on_py=None):
        lines = []
        with mock.patch.object(pipeline.config, "paths", return_value=self._P(series)), \
                mock.patch.object(pipeline, "_py", side_effect=on_py) as py:
            fn(lines.append)
        return [c.args[:2] for c in py.call_args_list], lines


class OnDemandRelabel(Workspace):
    def test_no_runtime_folder(self):
        self.assertEqual(pipeline.on_demand_series(self.P), [])

    def test_only_series_with_cafds(self):
        self._cafd("G020")
        self._cafd("G001")
        self._cafd("F030", name=None)          # empty folder
        self._cafd("F056", name="notes.txt")   # nothing E-Sys saved
        self.assertEqual(pipeline.on_demand_series(self.P), ["G001", "G020"])

    def test_relabel_runs_runtime_defs_per_series(self):
        with mock.patch.object(pipeline, "_py") as py:
            pipeline.relabel_on_demand(lambda _l: None, ["G001", "G020"])
        self.assertEqual([c.args[:2] for c in py.call_args_list],
                         [("runtime_defs.py", ["--all", "--series", "G001"]),
                          ("runtime_defs.py", ["--all", "--series", "G020"])])

    def _apply_names(self):
        return self._run(lambda out: pipeline.build(out, full=False))

    def test_apply_names_without_db_relabels_on_demand(self):
        self._cafd("G001")
        calls, _ = self._apply_names()
        self.assertEqual(calls, [("runtime_defs.py", ["--all", "--series", "G001"])])

    def test_apply_names_without_db_or_on_demand_cafds(self):
        calls, lines = self._apply_names()
        self.assertEqual(calls, [])
        self.assertTrue(any(ln.startswith("Nothing to apply names to yet") for ln in lines))

    def test_apply_names_with_db_relabels_every_on_demand_series(self):
        open(self._P().db, "wb").close()
        self._cafd("G001")
        self._cafd("G020")
        calls, _ = self._apply_names()
        self.assertEqual(calls, [("build_defdb.py", ["--relabel"]), ("export_defs.py", []),
                                 ("runtime_defs.py", ["--all", "--series", "G001"]),
                                 ("runtime_defs.py", ["--all", "--series", "G020"])])


class RefreshAfterUpdate(Workspace):
    """The launcher applies the installed names by itself on the first start after a launcher or definitions update."""

    def _stamp(self, launcher="3.0.1", definitions="2026.12.10.4"):
        return mock.patch.object(pipeline, "current_stamp",
                                 return_value={"launcher": launcher, "definitions": definitions})

    def test_nothing_to_refresh_without_definitions(self):
        with self._stamp():
            self.assertFalse(pipeline.needs_refresh(self._P()))
            calls, _ = self._run(pipeline.refresh)
        self.assertEqual(calls, [])
        self.assertFalse(pipeline.needs_refresh(self._P()))

    def test_definitions_from_before_the_stamp_are_refreshed_once(self):
        self._cafd("G001")
        with self._stamp():
            self.assertTrue(pipeline.needs_refresh(self._P()))      # made by 3.0.0: no stamp yet
            calls, _ = self._run(pipeline.refresh)
            self.assertEqual(calls, [("runtime_defs.py", ["--all", "--series", "G001"])])
            self.assertFalse(pipeline.needs_refresh(self._P()))

    def test_launcher_or_definitions_update_needs_refresh(self):
        self._cafd("G001")
        with self._stamp():
            pipeline.save_stamp(self._P())
        with self._stamp(launcher="3.0.2"):
            self.assertTrue(pipeline.needs_refresh(self._P()))
        with self._stamp(definitions="2026.12.11.1"):
            self.assertTrue(pipeline.needs_refresh(self._P()))


class PerSeriesRefresh(Workspace):
    """Apply names relabels only the configured series' DB; each series' definitions are tracked on their own
    (found 2026-12-14: a G020 DB kept pre-realign names after a refresh that ran while G001 was configured)."""

    def _stamp(self, definitions="2026.12.10.4"):
        return mock.patch.object(pipeline, "current_stamp", return_value={"launcher": "3.0.1", "definitions": definitions})

    def _fafp(self, series):
        d = os.path.join(self.tmp.name, "cafd_cache")
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, f"fafp_{series}.xml"), "w").close()

    def _fp(self, series):
        return os.path.join(self.tmp.name, "definitions", series, f"FP_{series}.xml")

    def test_a_db_skipped_while_another_series_was_configured_is_refreshed_when_it_is_back(self):
        open(self._P("G020").db, "wb").close()
        self._cafd("G001")
        with self._stamp():
            self._run(pipeline.refresh)                                   # G020 configured: DB relabelled
            self.assertFalse(pipeline.needs_refresh(self._P("G020")))
        with self._stamp(definitions="2026.12.14.1"):                     # names update while G001 is configured
            calls, _ = self._run(pipeline.refresh, series="G001")
            self.assertEqual(calls, [("runtime_defs.py", ["--all", "--series", "G001"])])
            self.assertFalse(pipeline.needs_refresh(self._P("G001")))
            self.assertTrue(pipeline.needs_refresh(self._P("G020")))     # back on G020: its DB has old names
            calls, _ = self._run(pipeline.refresh)
            self.assertEqual(calls[:2], [("build_defdb.py", ["--relabel"]), ("export_defs.py", [])])
            self.assertFalse(pipeline.needs_refresh(self._P("G020")))

    def test_definitions_made_before_the_fafp_existed_are_remade_once(self):
        self._cafd("G020")
        os.makedirs(os.path.dirname(self._fp("G020")))
        open(self._fp("G020"), "w").close()                               # FP labels without option codes
        with self._stamp():
            self._run(pipeline.refresh)
            self.assertFalse(pipeline.needs_refresh(self._P()))
            self.assertTrue(os.path.exists(self._fp("G020")))             # no mapping yet: nothing better to make
            self._fafp("G020")                                            # the mapping appears (e.g. decrypt.js fix)
            self.assertTrue(pipeline.needs_refresh(self._P()))
            seen = []
            calls, _ = self._run(pipeline.refresh, on_py=lambda *a, **k: seen.append(os.path.exists(self._fp("G020"))))
            self.assertEqual(calls, [("runtime_defs.py", ["--all", "--series", "G020"])])
            self.assertEqual(seen, [False])                               # FP removed so runtime_defs.py remakes it
            self.assertFalse(pipeline.needs_refresh(self._P()))
            open(self._fp("G020"), "w").close()                           # (runtime_defs.py is mocked: stand in for it)
            seen.clear()
            self._run(pipeline.refresh, on_py=lambda *a, **k: seen.append(os.path.exists(self._fp("G020"))))
            self.assertEqual(seen, [True])                                # recorded: not removed again

    def test_old_launchers_still_read_their_stamp(self):
        self._cafd("G020")
        with self._stamp():
            self._run(pipeline.refresh)
            self.assertEqual(pipeline.load_stamp(self._P()), {"launcher": "3.0.1", "definitions": "2026.12.10.4"})
            self.assertIn("G020", pipeline.load_series_stamp(self._P()))

    def test_unreadable_series_stamp_means_refresh_once(self):
        self._cafd("G020")
        with self._stamp():
            self._run(pipeline.refresh)
            with open(os.path.join(self.tmp.name, pipeline.SERIES_STAMP), "w") as f:
                f.write("not json")
            self.assertTrue(pipeline.needs_refresh(self._P()))
            self._run(pipeline.refresh)
            self.assertFalse(pipeline.needs_refresh(self._P()))

if __name__ == "__main__":
    unittest.main()
