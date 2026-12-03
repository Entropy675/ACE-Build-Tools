"""ace patchset -- what is not upstream yet, cut for its owner to read and apply.

    ace patchset <dir> [--head <branch>] [--scan <word>[,<word>...]]

For each repo of the tree -- the ETCS root, its modules, and this tool's own repo -- everything from
the branch's upstream to the head, as

    <dir>/<repo>.bundle            git fetch <dir>/<repo>.bundle <head>:<name>   (the exact commits)
    <dir>/patches/<repo>/*.patch   git am                                       (rebasable)
    <dir>/README.txt               the ranges, the commits by subject, how to apply

The head is --head if given, else <current branch>-public when such a branch exists (the copy whose
history is fit to publish), else the current branch. The base is the head's upstream (git's
@{upstream}), else origin/<the remote's default branch>: what is already public, so the set is
exactly what is not.

--scan names words that must not leave: each is looked for, case folded, in the commit messages and in
the lines the patches add. A hit is listed in the README and on the terminal, and the command exits 1:
a scan is a check, so a set that fails it is cut but said to fail, never quietly passed.

The set is cut into a NEW directory (one that exists is refused: a set is a record, not overwritten).
Nothing is pushed or rewritten: what to publish, and when, stays with the owner.
"""
import subprocess
from pathlib import Path

from .ace_common import CYAN, YELLOW, GREEN, RED, RESET, DIM


def _git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} in {repo}: {r.stderr.strip()}")
    return r.stdout.strip()


class PatchsetMixin:
    def _patchset_repos(self):
        root = self.ace_root
        return [("etcs", root), ("modules", root / "modules"), ("ace", self.tool_root)]

    def _patchset_ends(self, repo, head_opt):
        branch = _git(repo, "branch", "--show-current")
        head = head_opt
        if not head:
            pub = f"{branch}-public"
            has_pub = _git(repo, "rev-parse", "--verify", "--quiet", pub, check=False)
            head = pub if has_pub else branch
        base = _git(repo, "rev-parse", "--abbrev-ref", f"{head}@{{upstream}}", check=False)
        if not base:
            default = _git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False)
            base = default or "origin/main"
        return base, head

    def patchset(self, args):
        if not args or args[0].startswith("--"):
            print(f"{RED}usage:{RESET} ace patchset <dir> [--head <branch>] [--scan <word>[,<word>...]]")
            return 2
        out = Path(args[0]).expanduser().resolve()
        head_opt, words = None, []
        rest = args[1:]
        while rest:
            if rest[0] == "--head" and len(rest) > 1:
                head_opt, rest = rest[1], rest[2:]
            elif rest[0] == "--scan" and len(rest) > 1:
                words, rest = [w.lower() for w in rest[1].split(",") if w], rest[2:]
            else:
                print(f"{RED}ace patchset:{RESET} not an option: {rest[0]}")
                return 2
        if out.exists():
            print(f"{RED}ace patchset:{RESET} {out} exists; a set is cut into a new directory")
            return 2
        (out / "patches").mkdir(parents=True)

        readme = [f"PATCH SET -- what is not upstream yet, cut by ace patchset", ""]
        hits = []
        for name, repo in self._patchset_repos():
            base, head = self._patchset_ends(repo, head_opt)
            count = int(_git(repo, "rev-list", "--count", "--no-merges", f"{base}..{head}") or 0)
            if count == 0:
                readme.append(f"{name}: nothing beyond {base}")
                continue
            _git(repo, "bundle", "create", str(out / f"{name}.bundle"), f"{base}..{head}")
            pdir = out / "patches" / name
            pdir.mkdir()
            _git(repo, "format-patch", "-q", "-o", str(pdir), f"{base}..{head}")
            b, h = _git(repo, "rev-parse", "--short", base), _git(repo, "rev-parse", "--short", head)
            readme += [f"{name}: {count} commit(s), {base} [{b}] .. {head} [{h}]",
                       f"    git fetch {out / (name + '.bundle')} {head}:<name>    or    git am {pdir}/*.patch"]
            for subject in _git(repo, "log", "--reverse", "--no-merges", "--format=%s", f"{base}..{head}").splitlines():
                readme.append(f"      - {subject}")
            if words:
                messages = _git(repo, "log", "--no-merges", "--format=%h %s%n%b", f"{base}..{head}").lower()
                added = [l for l in _git(repo, "log", "-p", "--no-merges", "--format=", f"{base}..{head}").splitlines()
                         if l.startswith("+") and not l.startswith("+++")]
                for w in words:
                    if w in messages:
                        hits.append(f"{name}: '{w}' in a commit message")
                    n = sum(1 for l in added if w in l.lower())
                    if n:
                        hits.append(f"{name}: '{w}' in {n} added line(s)")
            readme.append("")
        if words:
            readme.append("SCAN [" + ", ".join(words) + "]: " + ("clean" if not hits else "FOUND"))
            readme += [f"    {h}" for h in hits]
        (out / "README.txt").write_text("\n".join(readme) + "\n")

        print(f"{CYAN}ace patchset:{RESET} {out}")
        for line in readme[2:]:
            if line and not line.startswith("      -"):
                print("  " + line)
        if hits:
            print(f"{RED}scan found what must not leave:{RESET}")
            for h in hits:
                print(f"  {YELLOW}{h}{RESET}")
            return 1
        return 0
