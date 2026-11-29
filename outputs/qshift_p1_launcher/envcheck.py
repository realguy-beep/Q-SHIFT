"""P1 (Codex v11 review NEW-3): fresh interpreter, declared import roots, no stale bytecode, checked module origins.

Every function returns a list of problems; an empty list means the check passed. Nothing here repairs anything.

  interpreter_problems()                    -B, -E, -s and no pycache prefix
  path_problems(repo, roots)                every sys.path entry is a declared root or inside the interpreter's install
  stale_bytecode(repo, files)               no cached bytecode next to any frozen source (-B stops writing, not reading)
  origin_problems(repo, files, dists)       every loaded module file is (a) a frozen repository file with the frozen
                                            bytes, (b) part of the interpreter's standard library, or (c) a file of a
                                            frozen distribution at its frozen version whose bytes match the
                                            distribution's RECORD hash
  loaded_dists(repo)                        {name: version} owning the loaded non-repository, non-stdlib files (freeze)

Limits: the standard library is trusted by location and Python version, not hashed. A distribution whose RECORD
lists no hash for a loaded file fails. Files a module reads without importing are not covered here (frozen inputs are
hash-checked where they are read)."""
from __future__ import annotations

import base64
import hashlib
import importlib.metadata as md
import importlib.util
import os
import sys
import sysconfig
from pathlib import Path

TEXT = {".py", ".json", ".md", ".txt", ".csv", ".toml", ".cfg"}


def norm(rel, data):
    """The freeze's hash: text files with LF line endings."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n") if Path(rel).suffix in TEXT else data).hexdigest()


def _under(p, root):
    try:
        return Path(p).resolve().is_relative_to(Path(root).resolve())
    except (OSError, ValueError):
        return False


def _install_roots():
    return {Path(sys.base_prefix).resolve(), Path(sys.prefix).resolve()}


def _site_dirs():
    paths = sysconfig.get_paths()
    return {Path(paths[k]).resolve() for k in ("purelib", "platlib")}


def _stdlib_dirs():
    paths = sysconfig.get_paths()
    return {Path(paths[k]).resolve() for k in ("stdlib", "platstdlib")}


def interpreter_problems(flags=None, prefix=None):
    f = flags if flags is not None else sys.flags
    pre = prefix if prefix is not None else sys.pycache_prefix
    out = []
    if not f.dont_write_bytecode:
        out.append("bytecode writing is on (run with -B)")
    if not f.ignore_environment:
        out.append("PYTHON* environment variables are honoured (run with -E)")
    if not f.no_user_site:
        out.append("the user site-packages folder is enabled (run with -s)")
    if pre is not None:
        out.append("a pycache prefix is set")
    return out


def path_problems(repo, roots, path=None):
    """roots: repository-relative folders. Install folders (stdlib, DLLs, the zip, site-packages) are allowed;
    anything else, including '' and the current folder, is not."""
    repo = Path(repo).resolve()
    allowed = {(repo / r).resolve() for r in roots}
    inst = _install_roots()
    out = []
    for e in (sys.path if path is None else path):
        if e == "":
            out.append("sys.path contains '' (the current folder)")
            continue
        p = Path(e).resolve()
        if p in allowed:
            continue
        if any(p == r or p.is_relative_to(r) for r in inst) and not p.is_relative_to(repo):
            continue
        out.append(f"sys.path entry is not declared: {e}")
    missing = [r for r in roots if (repo / r).resolve() not in {Path(e).resolve() for e in (sys.path if path is None else path) if e}]
    out += [f"declared import root is not on sys.path: {r}" for r in missing]
    return out


def stale_bytecode(repo, files):
    repo, out = Path(repo), []
    for rel in sorted(files):
        if rel.endswith(".py"):
            c = Path(importlib.util.cache_from_source(str(repo / rel)))
            if c.exists():
                out.append(f"cached bytecode exists: {c.relative_to(repo).as_posix()}")
    return out


def _module_files():
    out = set()
    for m in list(sys.modules.values()):
        f = getattr(m, "__file__", None)
        if f:
            out.add(Path(f).resolve())
    return out


class _Owners:
    """Finds the distribution that owns a site-packages file, scanning only the distributions of its top-level name."""

    def __init__(self):
        self.top = md.packages_distributions()
        self.files = {}

    def _files(self, name):
        if name not in self.files:
            d = md.distribution(name)
            self.files[name] = (d, {os.path.normcase(os.path.abspath(d.locate_file(f))): f for f in d.files or ()})
        return self.files[name]

    def owner(self, p):
        key = os.path.normcase(str(p))
        for s in _site_dirs():
            if p.is_relative_to(s):
                first = p.relative_to(s).parts[0]
                break
        else:
            return None
        top = first.split(".")[0] if not first.endswith((".dist-info", ".data")) else first
        for name in dict.fromkeys(self.top.get(top, ()) + self.top.get(first, ())):
            d, fs = self._files(name)
            if key in fs:
                return d, fs[key]
        return None


def _dist_name(d):
    return d.metadata["Name"].lower().replace("_", "-")


def loaded_dists(repo):
    repo, std, own, out = Path(repo).resolve(), _stdlib_dirs(), _Owners(), {}
    for p in _module_files():
        if p.is_relative_to(repo) or _is_stdlib(p, std):
            continue
        hit = own.owner(p)
        if hit:
            out[_dist_name(hit[0])] = hit[0].version
    return dict(sorted(out.items()))


def _is_stdlib(p, std):
    site = _site_dirs()
    if any(p.is_relative_to(s) for s in site):
        return False
    if any(p.is_relative_to(s) for s in std):
        return True
    # built-in extension modules live in <base_prefix>/DLLs on Windows
    return p.parent == Path(sys.base_prefix).resolve() / "DLLs"


def _record_ok(d, f, p):
    h = f.hash
    if h is None or h.mode != "sha256":
        return False
    want = base64.urlsafe_b64decode(h.value + "=" * (-len(h.value) % 4))
    return hashlib.sha256(p.read_bytes()).digest() == want


_VERIFIED = {}     # per process: site-packages files already matched to RECORD, with size and mtime at the time


def origin_problems(repo, files, dists, modules=None):
    """files: {repo-relative path: sha256} of the freeze. dists: {name: version} of the freeze."""
    repo, std = Path(repo).resolve(), _stdlib_dirs()
    own, out = None, []
    for p in sorted(modules if modules is not None else _module_files()):
        if p.is_relative_to(repo):
            rel = p.relative_to(repo).as_posix()
            if rel not in files:
                out.append(f"module is not frozen: {rel}")
            elif norm(rel, p.read_bytes()) != files[rel]:
                out.append(f"module differs from the freeze: {rel}")
            continue
        if _is_stdlib(p, std):
            continue
        own = own if own is not None else _Owners()
        hit = own.owner(p)
        if hit is None:
            out.append(f"module file belongs to no installed distribution: {p.name}")
            continue
        d, f = hit
        name = _dist_name(d)
        st = p.stat()
        stamp = (name, d.version, st.st_size, st.st_mtime_ns)
        if dists.get(name) != d.version:
            out.append(f"distribution not frozen at this version: {name} {d.version}")
        elif _VERIFIED.get(p) == stamp:
            continue
        elif not _record_ok(d, f, p):
            out.append(f"file differs from its distribution's RECORD: {name}/{f}")
        else:
            _VERIFIED[p] = stamp
    return out
