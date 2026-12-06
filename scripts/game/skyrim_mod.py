"""Install a Skyrim SE mod into the game's Data folder so it can be taken out again exactly (2026-12-02, owner: "It
should become Skyrims Lux but let's make it reversible"; first use: Lux as the reference for the converted interiors).

  install   --data <Skyrim Data> --plugins-txt <plugins.txt> --manifest <name.json> --src <folder>... --plugin <name>...
  uninstall --manifest <name.json>
  status    --manifest <name.json>

install copies every file under each --src folder into Data (later folders win), keeping a byte copy of every Data file
it replaces next to the manifest, and appends the --plugin names (active, in the given order) to plugins.txt. The
manifest lists each file written with its size and SHA-256, every backup and the plugin lines added. uninstall reverses
that: a file still as installed is deleted (or its backup put back), folders left empty that install created are removed,
and the added plugin lines are taken out of plugins.txt. A file changed since install is left where it is and reported.
The manifest lives outside Data; nothing is installed twice under one manifest."""
import argparse
import hashlib
import json
import os
import shutil
import sys


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def plan(srcs) -> dict:
    """{relative path (as in Data, "/"-separated): source file}; a later source folder wins."""
    files = {}
    for s in srcs:
        for root, _dirs, names in os.walk(s):
            for n in names:
                p = os.path.join(root, n)
                files[os.path.relpath(p, s).replace("\\", "/")] = p
    return files


def read_lines(path: str) -> list:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig") as f:
        return f.read().splitlines()


def write_lines(path: str, lines) -> None:
    with open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write("\n".join(lines) + "\n")


def install(data: str, plugins_txt: str, manifest: str, srcs, plugins) -> dict:
    if os.path.exists(manifest):
        raise SystemExit(f"{manifest} exists: already installed (uninstall first)")
    backup_dir = os.path.splitext(manifest)[0] + "_backup"
    files = plan(srcs)
    m = {"schema": 1, "data": os.path.abspath(data), "plugins_txt": os.path.abspath(plugins_txt),
         "sources": [os.path.abspath(s) for s in srcs], "files": [], "dirs_created": [], "plugins_added": [],
         "plugins_txt_before": read_lines(plugins_txt)}
    lower_existing = {}
    for rel in sorted(files):
        dst = os.path.join(data, *rel.split("/"))
        d = os.path.dirname(dst)
        created = []
        while not os.path.isdir(d):
            created.append(d)
            d = os.path.dirname(d)
        for c in reversed(created):
            os.makedirs(c, exist_ok=True)
            m["dirs_created"].append(os.path.relpath(c, data).replace("\\", "/"))
        entry = {"path": rel}
        if os.path.exists(dst):
            bk = os.path.join(backup_dir, *rel.split("/"))
            os.makedirs(os.path.dirname(bk), exist_ok=True)
            shutil.copy2(dst, bk)
            entry["backup"] = os.path.relpath(bk, os.path.dirname(manifest)).replace("\\", "/")
            lower_existing[rel] = True
        shutil.copy2(files[rel], dst)
        entry["size"] = os.path.getsize(dst)
        entry["sha256"] = sha256(dst)
        m["files"].append(entry)
    lines = m["plugins_txt_before"]
    have = {ln.lstrip("*").strip().lower() for ln in lines if ln.strip() and not ln.startswith("#")}
    for p in plugins:
        if p.lower() not in have:
            lines.append("*" + p)
            m["plugins_added"].append("*" + p)
    write_lines(plugins_txt, lines)
    os.makedirs(os.path.dirname(os.path.abspath(manifest)), exist_ok=True)
    with open(manifest, "w", encoding="utf-8") as f:
        json.dump(m, f, indent=1)
    return {"files": len(m["files"]), "replaced": len(lower_existing), "dirs_created": len(m["dirs_created"]),
            "plugins_added": m["plugins_added"]}


def uninstall(manifest: str) -> dict:
    with open(manifest, encoding="utf-8") as f:
        m = json.load(f)
    data, base = m["data"], os.path.dirname(os.path.abspath(manifest))
    removed = restored = 0
    kept = []
    for e in m["files"]:
        dst = os.path.join(data, *e["path"].split("/"))
        if not os.path.exists(dst):
            continue
        if os.path.getsize(dst) != e["size"] or sha256(dst) != e["sha256"]:
            kept.append(e["path"])
            continue
        if e.get("backup"):
            shutil.copy2(os.path.join(base, *e["backup"].split("/")), dst)
            restored += 1
        else:
            os.remove(dst)
            removed += 1
    dirs_removed = 0
    for rel in sorted(m["dirs_created"], key=lambda r: -r.count("/")):
        d = os.path.join(data, *rel.split("/"))
        if os.path.isdir(d) and not os.listdir(d):
            os.rmdir(d)
            dirs_removed += 1
    added = {p.lower() for p in m["plugins_added"]}
    lines = read_lines(m["plugins_txt"])
    write_lines(m["plugins_txt"], [ln for ln in lines if ln.strip().lower() not in added])
    done = os.path.splitext(manifest)[0] + ".uninstalled.json"
    if os.path.exists(done):
        os.remove(done)
    os.replace(manifest, done)
    return {"removed": removed, "restored": restored, "kept_changed": kept, "dirs_removed": dirs_removed,
            "plugins_removed": m["plugins_added"]}


def status(manifest: str) -> dict:
    with open(manifest, encoding="utf-8") as f:
        m = json.load(f)
    present = changed = 0
    for e in m["files"]:
        dst = os.path.join(m["data"], *e["path"].split("/"))
        if os.path.exists(dst):
            present += 1
            changed += os.path.getsize(dst) != e["size"]
    active = [ln for ln in read_lines(m["plugins_txt"]) if ln in m["plugins_added"]]
    return {"files": len(m["files"]), "present": present, "size_changed": changed, "plugins_active": active}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("install")
    i.add_argument("--data", required=True)
    i.add_argument("--plugins-txt", required=True)
    i.add_argument("--manifest", required=True)
    i.add_argument("--src", action="append", required=True)
    i.add_argument("--plugin", action="append", default=[])
    for n in ("uninstall", "status"):
        sub.add_parser(n).add_argument("--manifest", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "install":
        for p in a.plugin:
            if not any(os.path.exists(os.path.join(s, p)) for s in a.src) and \
                    not os.path.exists(os.path.join(a.data, p)):
                raise SystemExit(f"plugin {p} is in no --src folder")
        r = install(a.data, a.plugins_txt, a.manifest, a.src, a.plugin)
    elif a.cmd == "uninstall":
        r = uninstall(a.manifest)
    else:
        r = status(a.manifest)
    print(json.dumps(r, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
