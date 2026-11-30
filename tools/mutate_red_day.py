"""Mutation testing of the lines added by the red-day policy (offline).

Every line added or changed against a git revision (default HEAD) in
apps/pool_manager is altered ONE operator at a time (comparison, and/or, not,
arithmetic, numeric constant, True/False, max/min, string literal, statement
deletion). A mutant is "killed" when any layer notices:

  1. tests/test_red_day_policy.py            (fast, targeted)
  2. the decision-level campaign: properties, then a differential against the
     recorded previous release (``--baseline`` JSONL from tools/red_day_campaign.py
     record, run on the previous release with the same seed)
  3. the rest of the pytest suite (only for the survivors of 1 and 2)

Survivors are printed with the changed line so they can be reviewed: a mutant
may be equivalent (same behavior) or reveal a missing test.

Usage:
    python tools/mutate_red_day.py --baseline old.jsonl --n 30000 --workers 13
"""
import argparse
import ast
import json
import multiprocessing as mp
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
SRC_DIR = "apps/pool_manager"

OPS = [
    (re.compile(r" == "), " != ", "== -> !="),
    (re.compile(r" != "), " == ", "!= -> =="),
    (re.compile(r" >= "), " < ", ">= -> <"),
    (re.compile(r" <= "), " > ", "<= -> >"),
    (re.compile(r" > (?!=)"), " >= ", "> -> >="),
    (re.compile(r" < (?!=)"), " <= ", "< -> <="),
    (re.compile(r" and "), " or ", "and -> or"),
    (re.compile(r" or "), " and ", "or -> and"),
    (re.compile(r"\bnot "), "", "remove not"),
    (re.compile(r"\bTrue\b"), "False", "True -> False"),
    (re.compile(r"\bFalse\b"), "True", "False -> True"),
    (re.compile(r"\bmax\("), "min(", "max -> min"),
    (re.compile(r"\bmin\("), "max(", "min -> max"),
    (re.compile(r" \+ "), " - ", "+ -> -"),
    (re.compile(r" - "), " + ", "- -> +"),
    (re.compile(r" \* "), " + ", "* -> +"),
    (re.compile(r" / "), " * ", "/ -> *"),
    (re.compile(r"\bis None\b"), "is not None", "is None -> is not None"),
    (re.compile(r"\bis not None\b"), "is None", "is not None -> is None"),
    (re.compile(r"\bTrue\)"), "False)", "default True -> False"),
]
NUMBER = re.compile(r"(?<![\w.\"'])(\d+(?:\.\d+)?)(?![\w\"'])")
STRING = re.compile(r"""(["'])((?:(?!\1).)+)\1""")


def added_lines(revision):
    """{relative path: set of 1-based line numbers added or changed}."""
    out = subprocess.run(["git", "diff", "-U0", revision, "--", SRC_DIR], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout
    result, path = {}, None
    for line in out.splitlines():
        if line.startswith("+++ b/"):
            path = line[6:]
            result[path] = set()
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            start, count = int(m.group(1)), int(m.group(2) or 1)
            result[path].update(range(start, start + count))
    return result


def docstring_lines(source):
    lines = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Module)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(getattr(first, "value", None), ast.Constant) \
                    and isinstance(first.value.value, str):
                lines.update(range(first.lineno, first.end_lineno + 1))
    return lines


def mutants(path, wanted):
    source = (ROOT / path).read_text()
    skip = docstring_lines(source)
    lines = source.splitlines(keepends=True)
    for number in sorted(wanted):
        original = lines[number - 1]
        code = original.rstrip("\n")
        stripped = code.strip()
        if not stripped or stripped.startswith("#") or number in skip:
            continue
        variants = []
        for rx, rep, label in OPS:
            for m in rx.finditer(code):
                variants.append((code[:m.start()] + rep + code[m.end():], label))
        for m in NUMBER.finditer(code):
            value = float(m.group(1))
            for new in sorted({value + 1, value - 1, 0.0, value * 2} - {value}):
                text = ("%d" % new) if "." not in m.group(1) and float(int(new)) == new else ("%g" % new)
                variants.append((code[:m.start()] + text + code[m.end():], f"const {m.group(1)} -> {text}"))
        for m in STRING.finditer(code):
            if len(m.group(2)) >= 3 and "{" not in m.group(2):
                variants.append((code[:m.start(2)] + "x" + m.group(2) + code[m.end(2):], f"string {m.group(2)[:24]!r}"))
        if not stripped.endswith((":", ",", "(", "[", "{", "\\")) and not stripped.startswith(("else", "elif", "except", "return")):
            indent = code[: len(code) - len(code.lstrip())]
            variants.append((indent + "pass", "delete statement"))
        seen = set()
        for new_code, label in variants:
            if new_code == code or new_code in seen:
                continue
            seen.add(new_code)
            mutated = lines[:]
            mutated[number - 1] = new_code + "\n"
            text = "".join(mutated)
            try:
                compile(text, path, "exec")
            except SyntaxError:
                continue
            yield path, number, label, code.strip(), text


WORK = {}


def prepare(worker_dir):
    if worker_dir in WORK:
        return WORK[worker_dir]
    tree = Path(worker_dir)
    if tree.exists():
        shutil.rmtree(tree)
    for sub in ("apps", "tools", "tests", "examples"):
        shutil.copytree(ROOT / sub, tree / sub, ignore=shutil.ignore_patterns("__pycache__", "outputs"))
    for name in ("ruff.toml", "requirements-dev.txt"):
        if (ROOT / name).exists():
            shutil.copy(ROOT / name, tree / name)
    WORK[worker_dir] = tree
    return tree


def run(cmd, tree, timeout):
    try:
        done = subprocess.run(cmd, cwd=tree, capture_output=True, text=True, timeout=timeout)
        return done.returncode, done.stdout[-400:]
    except subprocess.TimeoutExpired:
        return 124, "timeout"


def test_mutant(job):
    (path, number, label, original, text), baseline, n, parent = job
    worker = mp.current_process().name.replace("/", "_")
    tree = prepare(f"{parent}/{worker}")
    target = tree / path
    saved = target.read_text()
    try:
        target.write_text(text)
        code, out = run([PY, "-m", "pytest", "tests/test_red_day_policy.py", "-x", "-q", "-p", "no:homeassistant"], tree, 600)
        if code != 0:
            return path, number, label, original, "killed:tests"
        rec = Path(parent) / f"{worker}.jsonl"
        code, out = run([PY, "tools/red_day_campaign.py", "record", "--out", str(rec), "--n", str(n), "--workers", "1"], tree, 1200)
        if code != 0:
            return path, number, label, original, "killed:properties"
        if baseline:
            cut = Path(parent) / f"{worker}.base.jsonl"
            with open(baseline) as src, open(cut, "w") as dst:
                for _ in range(n):
                    dst.write(src.readline())
            code, out = run([PY, "tools/red_day_campaign.py", "diff", str(cut), str(rec)], tree, 600)
            if code != 0:
                return path, number, label, original, "killed:differential"
        code, out = run([PY, "-m", "pytest", "tests", "-x", "-q", "-p", "no:homeassistant",
                         "--deselect", "tests/test_red_day_policy.py"], tree, 1800)
        if code != 0:
            return path, number, label, original, "killed:suite"
        return path, number, label, original, "SURVIVED"
    finally:
        target.write_text(saved)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--revision", default="HEAD")
    parser.add_argument("--baseline", default=None, help="JSONL of the previous release (same seed)")
    parser.add_argument("--n", type=int, default=20000)
    parser.add_argument("--workers", type=int, default=max(1, mp.cpu_count() - 1))
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--out", default=str(ROOT / "outputs" / "mutation-red-day.json"))
    a = parser.parse_args()
    jobs_src = []
    for path, wanted in added_lines(a.revision).items():
        jobs_src.extend(mutants(path, wanted))
    if a.limit:
        import random
        random.Random(5).shuffle(jobs_src)
        jobs_src = jobs_src[: a.limit]
    print(f"{len(jobs_src)} mutants on {len({j[0] for j in jobs_src})} files", flush=True)
    parent = tempfile.mkdtemp(prefix="mut-red-day-")
    results = []
    with mp.get_context("spawn").Pool(a.workers) as pool:
        for k, res in enumerate(pool.imap_unordered(test_mutant, [(j, a.baseline, a.n, parent) for j in jobs_src]), 1):
            results.append(res)
            if k % 25 == 0:
                print(f"  ... {k}/{len(jobs_src)} killed {sum(r[4] != 'SURVIVED' for r in results)}", flush=True)
    killed = [r for r in results if r[4] != "SURVIVED"]
    survivors = sorted((r for r in results if r[4] == "SURVIVED"), key=lambda r: (r[0], r[1]))
    layers = {}
    for r in killed:
        layers[r[4]] = layers.get(r[4], 0) + 1
    print(f"killed {len(killed)}/{len(results)} {layers}")
    for path, number, label, original, _ in survivors:
        print(f"  SURVIVOR {path}:{number} [{label}] {original}")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"results": results, "layers": layers}, ensure_ascii=False, indent=1))
    shutil.rmtree(parent, ignore_errors=True)
    return 0 if not survivors else 2


if __name__ == "__main__":
    raise SystemExit(main())
