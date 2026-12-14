"""Skyrim's Papyrus scripts compiled for Starfield (2026-12-14, docs/quests/README.md).

    python -I scripts\\quests\\build_scripts.py --skyrim-source "<Skyrim>\\Data\\Source\\Scripts" --starfield "<Starfield>"
        --script QF_FreeformRiverwood01_00074A83 [--scripts names.txt] --work <work folder> --out <mod folder>\\Scripts

Takes the scripts named and every one they need, converts them (fo4sf.papyrus), compiles them in one batch into
<work>\\pex and copies the .pex to --out only when ALL of them compiled (--keep-going: copies what did). A script that
does not compile leaves its object doing nothing, with no error in game, so a partial result is never silent: the
report (<work>\\report.json, and printed) names each failure and what each script still lacks.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))

from fo4sf import papyrus  # noqa: E402

ERROR = re.compile(r"^.*[\\/](\w+)\.psc\((\d+),(\d+)\): (.*)$")


def write_sources(names, lib, folder, extra_sources=()):
    """Converted sources into <folder>\\Skyrim\\; (script names written, notes)."""
    ns = os.path.join(folder, papyrus.NAMESPACE)
    shutil.rmtree(ns, ignore_errors=True)
    os.makedirs(ns)
    notes, missing = [], lib.missing()
    todo = papyrus.closure(names, lib)
    for n in todo:
        text = papyrus.convert(n, lib, missing, notes)
        with open(os.path.join(ns, os.path.basename(lib.sky[n])), "w", encoding="latin-1", newline="\r\n") as fh:
            fh.write(text)
    with open(os.path.join(ns, "Compat.psc"), "w", encoding="latin-1", newline="\r\n") as fh:
        fh.write(papyrus.compat_source(missing, lib))
    for p in extra_sources:
        shutil.copyfile(p, os.path.join(ns, os.path.basename(p)))
    return todo, notes


def compile_all(starfield, src, pex):
    """({script: [errors]}, the compiler's output) of every source under src."""
    tool = os.path.join(starfield, "Tools", "Papyrus Compiler", "PapyrusCompiler.exe")
    base = os.path.join(starfield, "Data", "Scripts", "Source")
    flags = os.path.join(base, "Starfield_Papyrus_Flags.flg")
    for p in (tool, flags):
        if not os.path.isfile(p):
            raise SystemExit(f"missing {p} (install the Starfield Creation Kit and its script sources)")
    shutil.rmtree(pex, ignore_errors=True)
    os.makedirs(pex)
    # Debug.Trace stays in (no -release): the compat lines are how a missing function shows up in the Papyrus log
    r = subprocess.run([tool, src, "-all", "-q", "-op", f"-f={flags}", f"-i={src};{base}", f"-o={pex}"],
                       capture_output=True, text=True, encoding="latin-1", errors="replace")
    errors = {}
    for line in (r.stdout + r.stderr).splitlines():
        m = ERROR.match(line)
        if m:
            # the compiler repeats a script's errors for every script that needs it
            mine, text = errors.setdefault(m.group(1).lower(), []), f"({m.group(2)}) {m.group(4)}"
            if text not in mine:
                mine.append(text)
    return errors, r.stdout + r.stderr


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-source", required=True)
    ap.add_argument("--starfield", required=True)
    ap.add_argument("--script", action="append", default=[])
    ap.add_argument("--scripts", help="a file of script names, one per line")
    ap.add_argument("--extra", action="append", default=[], help="a source of ours in the Skyrim: namespace (.psc)")
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", help="copy the compiled scripts here (the Data\\Scripts of a mod)")
    ap.add_argument("--keep-going", action="store_true")
    a = ap.parse_args(argv)
    names = list(a.script)
    if a.scripts:
        with open(a.scripts, encoding="utf-8") as fh:
            names += [x.strip() for x in fh if x.strip()]
    lib = papyrus.Library(a.skyrim_source, os.path.join(a.starfield, "Data", "Scripts", "Source"))
    absent = sorted({n for n in names if n.lower() not in lib.sky})
    src, pex = os.path.join(a.work, "src"), os.path.join(a.work, "pex")
    os.makedirs(src, exist_ok=True)
    done, notes = write_sources(names, lib, src, a.extra)
    errors, log = compile_all(a.starfield, src, pex)
    built = {f[:-4].lower() for _r, _d, fs in os.walk(pex) for f in fs if f.lower().endswith(".pex")}
    expect = set(done) | {"compat"} | {os.path.basename(p)[:-4].lower() for p in a.extra}
    failed = sorted(expect - built)
    with open(os.path.join(a.work, "compiler.log"), "w", encoding="utf-8") as fh:
        fh.write(log)
    report = {"asked": len(names), "converted": len(done), "compiled": len(expect) - len(failed), "no_source": absent,
              "failed": {n: errors.get(n, ["no .pex and no message: see compiler.log"]) for n in failed}, "notes": notes}
    with open(os.path.join(a.work, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    print(f"scripts: {len(names)} asked, {len(done)} with what they need, {report['compiled']} of {len(expect)} compiled")
    for n in failed[:20]:
        print(f"  FAILED {n}: {report['failed'][n][0]}")
    if absent:
        print(f"  no source: {', '.join(absent[:20])}")
    for n in notes[:40]:
        print("  " + n)
    if failed and not a.keep_going:
        print("nothing copied")
        return 1
    if a.out:
        dst = os.path.join(a.out, papyrus.NAMESPACE)
        os.makedirs(dst, exist_ok=True)
        got = os.path.join(pex, papyrus.NAMESPACE)
        for f in os.listdir(got):
            shutil.copyfile(os.path.join(got, f), os.path.join(dst, f))
        print(f"copied {len(os.listdir(got))} scripts to {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
