#!/usr/bin/env python3
r"""Open CAFD Map build steps (OpenLauncher's buttons, also usable from a terminal).

    python ocm\pipeline.py build      decrypt your psdzdata, build the DB, apply names, export definitions
    python ocm\pipeline.py names      re-apply names (after editing names\*.tsv or my_names.tsv) + export
    python ocm\pipeline.py check      check the names files

Paths come from config.json (edit them in OpenLauncher).
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config  # noqa: E402
import esys  # noqa: E402


class StepFailed(Exception):
    pass


def _py(script, args, out):
    """Run one of our Python tools as a child process, streaming its output to out()."""
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe"):
        exe = exe[:-len("pythonw.exe")] + "python.exe"
    cmd = [exe, "-u", os.path.join(HERE, script)] + list(args)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                          text=True, encoding="utf-8", errors="replace", env=env,
                          creationflags=esys.NO_WINDOW)
    for line in pr.stdout:
        out(line.rstrip())
    if pr.wait() != 0:
        raise StepFailed(f"{script} failed (exit {pr.returncode})")


def decrypt(P, out):
    out(f"== Decrypting {P.cfg['series']} CAFDs from your psdzdata with E-Sys's PsdZ (first run: can take a while)")
    os.makedirs(P.logs, exist_ok=True)
    rc = esys.run_script(os.path.join(config.ESYS_SCRIPTS, "decrypt.js"), [P.cache, P.cfg["series"], P.fafp],
                         cfg=P.cfg, log=os.path.join(P.logs, "decrypt.log"), on_line=out)
    log = os.path.join(P.logs, "decrypt.log")
    if rc == esys.DECRYPT_SOME_FAILED:
        out(f"Some CAFD files could not be decrypted (ERR lines in {log}); building with the rest. "
            "The next build tries them again.")
    elif rc != 0:
        raise StepFailed(f"decrypt failed (exit {rc}); see {log}")


def has_cheats(P):
    return bool(P.cfg.get("cheat_sheets_dir")) or bool(P.contributed_xmls("cheatsheet"))


def cheats(P, out):
    if has_cheats(P):
        out("== Importing cheat sheets (contributed + your local folder)")
        _py("cheat_import.py", [P.cfg.get("cheat_sheets_dir") or ""], out)


def build(out, full=True):
    """Build definitions (full) or Apply names: the DB's definitions, if there is a DB, and then every definition E-Sys
    made on demand, so all of them carry the installed names."""
    P = config.paths()
    if full or os.path.exists(P.db):
        if full:
            decrypt(P, out)
            out("== Building the definition DB (includes the names files)")
            _py("build_defdb.py", [], out)
        if not full or has_cheats(P):
            cheats(P, out)  # needs the DB: cheat-sheet entries are checked against it
            out("== Applying names")
            _py("build_defdb.py", ["--relabel"], out)
        out("== Exporting E-Sys definitions")
        _py("export_defs.py", [], out)
        record_series(P, P.cfg["series"], "db")
    elif not on_demand_series(P):
        # Apply names without a full build: only definitions E-Sys made on demand can exist, and there are none yet
        out("Nothing to apply names to yet: open a CAFD in E-Sys started by OpenLauncher first.")
        out("Done.")
        return
    relabel_on_demand(out, on_demand_series(P), P)
    save_stamp(P)
    out("Done.")


# ------------------------------------------------------------------ definitions vs. the installed names
# Definitions keep the names they were made with. Which launcher and definitions version made them is kept in
# workspace\definitions_made_with.json, so OpenLauncher can apply the installed names by itself after a launcher or
# definitions update instead of relying on someone pressing Apply names.
STAMP = "definitions_made_with.json"


def current_stamp():
    import defs_manifest  # noqa: E402  (only needed here)
    return {"launcher": config.app_version() or "", "definitions": defs_manifest.load().get("version") or ""}


def load_stamp(P):
    try:
        with open(os.path.join(P.workspace, STAMP), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save_stamp(P):
    os.makedirs(P.workspace, exist_ok=True)
    with open(os.path.join(P.workspace, STAMP), "w", encoding="utf-8") as f:
        json.dump(current_stamp(), f)


# What each main series' definitions were made with, kept apart from STAMP (launchers up to 3.0.1 compare STAMP as a
# whole, so extra keys there would make them refresh on every start). Apply names relabels the DB of the configured
# series only, so a DB of another series stayed on its old names for good once STAMP was current (found 2026-12-14:
# a G020 DB from before the realign rework survived a refresh run while G001 was configured). Definitions made before
# the series' FA->FP mapping existed have no option codes in their labels; they are remade once it exists.
SERIES_STAMP = "definitions_by_series.json"


def fafp_path(P, series):
    return os.path.join(P.workspace, "cafd_cache", f"fafp_{series}.xml")


def load_series_stamp(P):
    try:
        with open(os.path.join(P.workspace, SERIES_STAMP), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def record_series(P, series, part):
    """Note that `part` ("db" or "on_demand") of `series` was just made with the installed launcher and definitions."""
    data = load_series_stamp(P)
    entry = data.get(series) if isinstance(data.get(series), dict) else {}
    entry[part] = dict(current_stamp(), fafp=os.path.exists(fafp_path(P, series)))
    data[series] = entry
    os.makedirs(P.workspace, exist_ok=True)
    with open(os.path.join(P.workspace, SERIES_STAMP), "w", encoding="utf-8") as f:
        json.dump(data, f, sort_keys=True)


def _made_with(rec, cur, fafp_exists):
    return (isinstance(rec, dict) and rec.get("launcher") == cur["launcher"]
            and rec.get("definitions") == cur["definitions"] and (bool(rec.get("fafp")) or not fafp_exists))


def stale_series(P):
    """[(series, "db" | "on_demand")] not made with the installed launcher and definitions, or made before the
    series' FA->FP mapping existed. Only the configured series' DB counts: Apply names can relabel only that one."""
    cur, data, out = current_stamp(), load_series_stamp(P), []
    s = P.cfg["series"]
    if os.path.exists(P.db) and not _made_with((data.get(s) or {}).get("db"), cur, os.path.exists(fafp_path(P, s))):
        out.append((s, "db"))
    for t in on_demand_series(P):
        if not _made_with((data.get(t) or {}).get("on_demand"), cur, os.path.exists(fafp_path(P, t))):
            out.append((t, "on_demand"))
    return out


def has_definitions(P):
    return os.path.exists(P.db) or bool(on_demand_series(P))


def needs_refresh(P=None):
    """True when there are definitions and they were made by another launcher or definitions version (or before
    OpenLauncher kept track: 3.0.0 and older), or some series' definitions are stale (see SERIES_STAMP)."""
    P = P or config.paths()
    return has_definitions(P) and (load_stamp(P) != current_stamp() or bool(stale_series(P)))


def refresh(out):
    """Apply the installed names to the definitions you already have (after a launcher or definitions update)."""
    P = config.paths()
    if has_definitions(P):
        out("== Applying the installed names to your definitions")
        build(out, full=False)
    else:
        save_stamp(P)


def on_demand_series(P=None):
    """The main series with CAFDs E-Sys labelled on demand (workspace\\runtime_cafd\\<series>\\*.xml.gz)."""
    P = P or config.paths()
    root = os.path.join(P.workspace, "runtime_cafd")
    if not os.path.isdir(root):
        return []
    return sorted(s for s in os.listdir(root)
                  if os.path.isdir(os.path.join(root, s))
                  and any(n.endswith(".xml.gz") for n in os.listdir(os.path.join(root, s))))


def relabel_on_demand(out, series, P=None):
    """Rebuild the definitions E-Sys made on demand (runtime_defs.py) for these main series. They are only made when a
    CAFD has none yet, so without this they keep the names they were first made with, also after a names update
    without a definition DB (issue #7). With P: an FP_<series>.xml made before the series' FA->FP mapping existed is
    remade too (runtime_defs.py writes it when it is missing), and the series is recorded in SERIES_STAMP."""
    for s in series:
        out(f"== Relabelling the {s} CAFDs E-Sys labelled on demand")
        if P is not None and os.path.exists(fafp_path(P, s)):
            rec = (load_series_stamp(P).get(s) or {}).get("on_demand") or {}
            fp = os.path.join(P.workspace, "definitions", s, f"FP_{s}.xml")
            if not rec.get("fafp") and os.path.exists(fp):
                os.remove(fp)
        _py("runtime_defs.py", ["--all", "--series", s], out)
        if P is not None:
            record_series(P, s, "on_demand")


def check(out):
    _py("check_names.py", [], out)


def main():
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        if step == "build":
            build(print, full=True)
        elif step == "names":
            build(print, full=False)
        elif step == "check":
            check(print)
        else:
            sys.exit(__doc__)
    except StepFailed as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
