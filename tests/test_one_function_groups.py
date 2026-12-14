"""One-function groups get E-Sys Plus's name when every version shows a value the reference names (2026-12-14).

E-Sys Plus names functions by index and values by value (discussion #9). In a group with a single function the index
can't be shifted, so the only question is whether the field is the reference's field: every version of the layout
must show at least one value code the reference names. Measured against BMW's own names: 779 layouts, 0 wrong.
Counter-example kept out: 000026F7 group 3004 is one byte in every version, but 049_x codes 00/01 (no named value)
while 051_x codes 2B/2D/2E (named): the same layout, two different settings.

    python -m unittest discover -s tests -v

Synthetic data only."""
import contextlib
import io
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "ocm"))
import build_defdb as B  # noqa: E402
import untrimmed as U  # noqa: E402

K = (0, 251, "11111111b")


def quiet(fn, *a):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return fn(*a)


class Realign(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ocm-onefn-")
        self.saved = {n: getattr(U, n) for n in ("COMPAT_DIR", "PACK_DIR", "TRANSFERRED_DIR", "REJECTED_DIR",
                                                 "RAW_DIR", "BYINDEX_DIR")}
        U.COMPAT_DIR = self.tmp
        U.PACK_DIR = os.path.join(self.tmp, "bmw")
        U.TRANSFERRED_DIR = os.path.join(self.tmp, "transferred")
        U.REJECTED_DIR = os.path.join(U.TRANSFERRED_DIR, "rejected")
        U.RAW_DIR = os.path.join(U.TRANSFERRED_DIR, "raw")
        U.BYINDEX_DIR = os.path.join(U.RAW_DIR, "byindex")

    def tearDown(self):
        for n, v in self.saved.items():
            setattr(U, n, v)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _read(self, cid, ver, rows, ref="120_068_000"):
        """One E-Sys Plus read: rows = [(addr, group, index, function, value name or '.', value)]."""
        src = os.path.join(self.tmp, "esysplus", cid)
        os.makedirs(src, exist_ok=True)
        lines = ["GROUP_ADDR_HEX\tGROUP_NAME\tFUNC_INDEX\tFUNC_NAME\tPARAM_INDEX\tPARAM_NAME\tPARAM_VALUE"]
        lines += [f"{a}\t{g}\t{i}\t{f}\t{pi}\t{vn}\t{x}" for pi, (a, g, i, f, vn, x) in enumerate(rows)]
        with open(os.path.join(src, f"FLM2 (Reference_CAF_{cid}_{ref})_{cid}_{ver}.tsv"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")

    def _realign(self, cid, versions_codes, layout=(K,)):
        quiet(U.pack_esysplus, os.path.join(self.tmp, "esysplus"))
        h = U.layout_hash(list(layout))
        first = versions_codes[0]
        layouts = {"3004": {h: [(k, frozenset(first if i == 0 else ()), set()) for i, k in enumerate(layout)]}}
        one_fn = {("3004", h): [frozenset(c) for c in versions_codes]} if len(layout) == 1 else {}
        n = quiet(U.realign_cid, cid, layouts, one_fn)
        g, _ = U.load(cid, U.TRANSFERRED_DIR)
        return n, g.get(("3004", h))

    def test_a_data_table_with_a_named_value_in_every_version_is_named(self):
        self._read("000043AF", "016_020_000", [("3004", "Lmm2", 0, "Lmm2_Data", "Wert_1", "AA"),
                                               ("3004", "Lmm2", 0, "Lmm2_Data", ".", "BB")])
        n, e = self._realign("000043AF", [{"AA", "BB"}, {"AA", "CC"}])
        self.assertEqual(n["one-function layouts named by value evidence"], 1)
        self.assertEqual(e["F"][K], "Lmm2_Data")
        self.assertEqual(e["V"], {K + ("AA",): "Wert_1"})               # only what the reference names
        self.assertEqual(e["G"], "Lmm2")

    def test_a_data_table_of_the_references_shape_is_named_without_a_shared_value(self):
        # 000043AF 016_020_000 Lmm1: the reference names 252-byte presets this version doesn't have, but its group has
        # just this one 252-byte function: same field, other presets
        blob = lambda b: (b * 252)  # noqa: E731
        self._read("000043AF", "016_020_000", [("3003", "Lmm1", 0, "Lmm1_Data", "Wert_1", blob("AB")),
                                               ("3003", "Lmm1", 0, "Lmm1_Data", "Wert_2", blob("CD"))])
        quiet(U.pack_esysplus, os.path.join(self.tmp, "esysplus"))
        h = U.layout_hash([K])
        layouts = {"3003": {h: [(K, frozenset({blob("01")}), set())]}}
        n = quiet(U.realign_cid, "000043AF", layouts, {("3003", h): [frozenset({blob("01")}), frozenset({blob("02")})]})
        g, _ = U.load("000043AF", U.TRANSFERRED_DIR)
        self.assertEqual(n["one-function layouts named by value evidence"], 1)
        self.assertEqual(g[("3003", h)]["F"][K], "Lmm1_Data")

    def test_two_references_with_the_same_name_but_other_presets_agree(self):
        # 000017BC 3042: both references say CAH_SMO_DYN_PARAM_DATA, each names its own presets
        blob = lambda b: (b * 252)  # noqa: E731
        self._read("000043AF", "016_020_000", [("3003", "Lmm1", 0, "Lmm1_Data", "Wert_1", blob("AB")),
                                               ("3003", "Lmm1", 0, "Lmm1_Data", "Wert_9", blob("01"))], "120_068_000")
        self._read("000043AF", "016_020_000", [("3003", "Lmm1", 0, "Lmm1_Data", "Wert_2", blob("CD")),
                                               ("3003", "Lmm1", 0, "Lmm1_Data", "Wert_8", blob("01"))], "130_001_000")
        quiet(U.pack_esysplus, os.path.join(self.tmp, "esysplus"))
        h = U.layout_hash([K])
        layouts = {"3003": {h: [(K, frozenset({blob("01")}), set())]}}
        n = quiet(U.realign_cid, "000043AF", layouts, {("3003", h): [frozenset({blob("01")})]})
        g, _ = U.load("000043AF", U.TRANSFERRED_DIR)
        self.assertEqual(n["one-function layouts named by value evidence"], 1)
        self.assertEqual(g[("3003", h)]["F"][K], "Lmm1_Data")
        self.assertNotIn(K + (blob("01"),), g[("3003", h)]["V"])     # Wert_9 vs Wert_8: contradicting, left out

    def test_a_data_table_of_another_length_is_not_named_by_shape(self):
        blob = lambda b, n: (b * n)  # noqa: E731
        self._read("000043AF", "016_020_000", [("3003", "Lmm1", 0, "Lmm1_Data", "Wert_1", blob("AB", 200))])
        quiet(U.pack_esysplus, os.path.join(self.tmp, "esysplus"))
        h = U.layout_hash([K])
        layouts = {"3003": {h: [(K, frozenset({blob("01", 252)}), set())]}}
        n = quiet(U.realign_cid, "000043AF", layouts, {("3003", h): [frozenset({blob("01", 252)})]})
        self.assertEqual(n["one-function layouts named by value evidence"], 0)

    def test_a_version_without_a_named_value_keeps_the_layout_unnamed(self):
        k = (0, 0, "11111111b")
        self._read("000026F7", "051_012_005", [("3004", "OBD_MULTIPLEXER", 0, "MAX_MUX", "default", "2B"),
                                               ("3004", "OBD_MULTIPLEXER", 0, "MAX_MUX", "45", "2D"),
                                               ("3004", "OBD_MULTIPLEXER", 0, "MAX_MUX", ".", "2E")], "064_115_000")
        n, e = self._realign("000026F7", [{"00", "01"}, {"29"}, {"2B", "2D", "2E"}], layout=(k,))
        self.assertEqual(n["one-function layouts named by value evidence"], 0)
        self.assertTrue(e is None or k not in e["F"])

    def test_one_byte_fields_are_left_alone(self):
        # 00 or 01 matches any one-byte setting: a reused address borrowed another group's name that way
        k = (0, 0, "11111111b")
        self._read("00003860", "005_020_000", [("3004", "SIGNATURE", 0, "SIGNATURE", "Wert_1", "00"),
                                               ("3004", "SIGNATURE", 0, "SIGNATURE", ".", "01")])
        n, e = self._realign("00003860", [{"00", "01"}, {"00"}], layout=(k,))
        self.assertEqual(n["one-function layouts named by value evidence"], 0)
        self.assertTrue(e is None or (k not in e["F"] and e["G"] != "SIGNATURE"))

    def test_a_reference_with_more_than_one_function_there_is_not_used(self):
        self._read("000043AF", "016_020_000", [("3004", "Lmm2", 0, "Lmm2_Data", "Wert_1", "AA"),
                                               ("3004", "Lmm2", 1, "Lmm2_Extra", "Wert_1", "01")])
        n, e = self._realign("000043AF", [{"AA"}, {"AA", "CC"}])
        self.assertEqual(n["one-function layouts named by value evidence"], 0)
        self.assertTrue(e is None or K not in e["F"])


class Apply(unittest.TestCase):
    """build_defdb.apply_transferred: in a one-function group, one named value of this version is enough."""

    def _db(self, funcs):
        con = sqlite3.connect(":memory:")
        con.executescript(B.SCHEMA)
        con.execute("CREATE TEMP TABLE dg_hash(dg_pk INTEGER PRIMARY KEY, hash TEXT)")
        con.execute("INSERT INTO cafd(pk, cafd_id, main, sub, patch, version, series) "
                    "VALUES(1, '000043AF', 16, 20, 0, '016_020_000', 'G020')")
        fpk = vpk = 0
        for dg, (addr, fl) in enumerate(funcs.items(), 1):
            con.execute("INSERT INTO datagroup(pk, cafd_pk, address, dg_class) VALUES(?, 1, ?, 'USER')", (dg, addr))
            con.execute("INSERT INTO dg_hash VALUES(?, ?)", (dg, U.layout_hash([k for k, _c in fl])))
            for i, (k, codes) in enumerate(fl):
                fpk += 1
                con.execute("INSERT INTO func(pk, cafd_pk, dg_pk, address, idx, start, end, mask, name, name_source) "
                            "VALUES(?, 1, ?, ?, ?, ?, ?, ?, ?, 'derived')",
                            (fpk, dg, addr, i, k[0], k[1], k[2], f"{addr}_{k[0]}_{k[1]}_255"))
                for vi, x in enumerate(codes):
                    vpk += 1
                    con.execute("INSERT INTO val(pk, func_pk, idx, hex, is_default, label, label_source) "
                                "VALUES(?, ?, ?, ?, 0, ?, 'derived')", (vpk, fpk, vi, x, f"wert_{vi + 1:02d} [x]"))
        return con

    def _pack(self, addr, layout, fnames, vnames):
        e = U.entry()
        e["F"] = dict(fnames)
        e["V"] = dict(vnames)
        return {(addr, U.layout_hash(list(layout))): e}

    def test_one_named_value_names_a_one_function_group(self):
        con = self._db({"3004": [(K, ["AA", "BB"])]})
        quiet(B.apply_transferred, con, {"000043AF": self._pack("3004", [K], {K: "Lmm2_Data"}, {K + ("AA",): "Wert_1"})})
        name, src = con.execute("SELECT name, name_source FROM func WHERE pk=1").fetchone()
        self.assertEqual((name, src), ("Lmm2_Data" + U.UNVERIFIED, "transferred"))
        labels = [r[0] for r in con.execute("SELECT label FROM val ORDER BY idx")]
        self.assertEqual(labels, ["wert_01 Wert_1 [x]", "wert_02 [x]"])

    def test_a_one_function_data_table_takes_its_layouts_name_without_value_names(self):
        # realign named the layout (by value evidence or the field's shape): other presets in this version are fine
        con = self._db({"3004": [(K, ["CC", "DD"])]})
        quiet(B.apply_transferred, con, {"000043AF": self._pack("3004", [K], {K: "Lmm2_Data"}, {K + ("AA",): "Wert_1"})})
        self.assertEqual(con.execute("SELECT name, name_source FROM func WHERE pk=1").fetchone(),
                         ("Lmm2_Data" + U.UNVERIFIED, "transferred"))
        self.assertEqual([r[0] for r in con.execute("SELECT label FROM val ORDER BY idx")], ["wert_01 [x]", "wert_02 [x]"])

    def test_a_one_byte_one_function_group_still_needs_every_value_named(self):
        k = (0, 0, "11111111b")
        con = self._db({"3004": [(k, ["00", "01"])]})
        quiet(B.apply_transferred, con, {"000043AF": self._pack("3004", [k], {k: "MAX_MUX"}, {k + ("2B",): "default"})})
        self.assertEqual(con.execute("SELECT name_source FROM func WHERE pk=1").fetchone()[0], "derived")

    def test_groups_with_more_functions_still_need_every_value_named(self):
        k2 = (252, 252, "11111111b")
        con = self._db({"3004": [(K, ["AA", "BB"]), (k2, ["00"])]})
        quiet(B.apply_transferred, con, {"000043AF": self._pack("3004", [K, k2], {K: "Lmm2_Data"},
                                                                {K + ("AA",): "Wert_1"})})
        self.assertEqual(con.execute("SELECT name_source FROM func WHERE pk=1").fetchone()[0], "derived")


if __name__ == "__main__":
    unittest.main()
