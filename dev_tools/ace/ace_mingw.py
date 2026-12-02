"""ace mingw: Windows binaries from a Linux host, through the MinGW-w64 toolchain.

    ace mingw make { all | modules | loaders | module <n> | loader <n> } [FLAGS...] [--force]

NAMED FOR THE TOOLCHAIN, NOT THE PLATFORM. The platform a module declares is
still "Win" (module.platforms); what this verb runs is MinGW-w64's gcc, and a
later MSVC path would be its own verb beside it. `ace wasm make` is the same
shape for emscripten, whose name already says its lineage.

What it does is `ace make ... MINGW=1` over the set of modules that declare
Win: the generated Makefiles read MINGW as "cross-build for Windows with MinGW"
(UNAME_S := Windows_NT, the -posix compilers, vendored CMake and autotools
dependencies configured for the same host), and the master Makefile lands the
artifacts in bin/mingw/ instead of bin/, so a tree that builds every target
for witnessing never mixes a Windows binary with a native one.

MINGW_TRIPLE (default x86_64-w64-mingw32) names the toolchain; the -posix
variants are the ones with std::thread.
"""
import os
import shutil

from .ace_common import CYAN, YELLOW, RED, RESET, DIM


class MingwMixin:
    MINGW_TRIPLE_DEFAULT = "x86_64-w64-mingw32"

    def mingw(self, args):
        if not args or args[0] != "make":
            print("    Usage: ace mingw make { all | modules | loaders | module <n> "
                  "| loader <n> } [FLAGS...] [--force]")
            return 0 if not args else 1
        return self.mingw_make(args[1:])

    def _mingw_triple(self):
        return os.environ.get("MINGW_TRIPLE", self.MINGW_TRIPLE_DEFAULT)

    def _mingw_toolchain_ok(self):
        t = self._mingw_triple()
        missing = [c for c in (f"{t}-g++-posix", f"{t}-gcc-posix") if not shutil.which(c)]
        if missing:
            print(f"{RED}[-] MinGW build requested but {', '.join(missing)} not on PATH.{RESET}")
            print(f"{DIM}    Debian: apt install g++-mingw-w64-x86-64-posix "
                  f"(the -posix variant: std::thread needs it){RESET}")
            return False
        return True

    def _mingw_modules(self):
        """Modules whose manifest declares Win, in manifest order (as _web_modules)."""
        out = []
        for name in self._all_manifests():
            try:
                m = self.load_manifest(name, silent=True)
            except Exception:
                continue
            if "Win" in m.get("module", {}).get("platforms", ["Linux"]):
                out.append(name)
        return out

    def mingw_make(self, args):
        if not args:
            return self.mingw([])
        if not self._mingw_toolchain_ok():
            return 1
        force = any(a in ("--force", "-B") for a in args)
        args = [a for a in args if a not in ("--force", "-B")]
        target, rest = args[0], args[1:]
        flag = ["MINGW=1", f"MINGW_TRIPLE={self._mingw_triple()}"]
        extras = list(rest) + flag

        if target in ("module", "loader"):
            if not rest:
                print(f"{RED}[-] ace mingw make {target} needs a name.{RESET}")
                return 1
            name, tail = rest[0], rest[1:]
            return self.make([target, name] + list(tail) + flag
                             + (["--force"] if force else [])) or 0

        if target == "loaders":
            return self.make(["loaders"] + extras) or 0

        if target in ("modules", "all"):
            mods = self._mingw_modules()
            if not mods:
                print(f"{YELLOW}[!] No manifest declares the Win platform.{RESET}")
                return 1
            print(f"\n--- MinGW build: {len(mods)} module(s) declaring Win "
                  f"[{self._mingw_triple()}] ---")
            print(f"  {DIM}{', '.join(mods)}{RESET}\n")
            for name in mods:
                self.ensure_makefile(name)
            if not self._ensure_generated():
                return 1
            if self._run_root_make("generate_hashes"):
                os.environ["ACE_HASHES_READY"] = "1"
            failed = False
            try:
                if self.make(["module"] + mods + list(rest) + flag
                             + (["--force"] if force else [])):
                    failed = True
            except Exception as ex:
                print(f"{RED}[-] {ex}{RESET}")
                failed = True
            rc = 0
            if target == "all":
                rc = self.make(["loaders"] + extras) or 0
            if failed:
                print(f"{YELLOW}[!] some modules did not build for MinGW (listed above){RESET}")
                return 1
            return rc

        print(f"{RED}[-] ace mingw make: unknown target '{target}'{RESET}")
        return 1
