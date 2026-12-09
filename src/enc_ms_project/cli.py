"""Command line: enc-ms-project [fetch|run|docs]."""
import argparse
import pickle
import sys
import time

from .config import MC_RUNS, OUT, SEED


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="enc-ms-project", description="Traffic noise digital twin of Brno.")
    sub = ap.add_subparsers(dest="cmd")
    f = sub.add_parser("fetch", help="download the open data into data/")
    f.add_argument("--refresh", action="store_true", help="download again even if cached")
    for name, hlp in (("run", "fetch if needed, simulate, write out/ and the docs figures"),
                      ("docs", "simulate and write only the docs figures and tables")):
        p = sub.add_parser(name, help=hlp)
        p.add_argument("--runs", type=int, default=MC_RUNS, help=f"Monte Carlo runs (default {MC_RUNS}, 0 = off)")
        p.add_argument("--seed", type=int, default=SEED)
        p.add_argument("--no-docs", action="store_true", help="skip the docs figures (run only)")
        p.add_argument("--cache", action="store_true",
                       help="reuse the results of the last run (out/state.pkl) instead of simulating again")
    args = ap.parse_args(argv)
    cmd = args.cmd or "run"

    from .fetch import fetch_all
    if cmd == "fetch":
        fetch_all(refresh=args.refresh)
        return
    runs = getattr(args, "runs", MC_RUNS)
    seed = getattr(args, "seed", SEED)
    t0 = time.time()
    cache = OUT / "state.pkl"
    if getattr(args, "cache", False) and cache.exists():
        with open(cache, "rb") as fh:
            st = pickle.load(fh)
        print(f"Loaded the results of the last run from {cache}.")
    else:
        fetch_all()
        from . import pipeline
        st = pipeline.run(runs=runs, seed=seed)
        OUT.mkdir(exist_ok=True)
        with open(cache, "wb") as fh:
            pickle.dump(st, fh, protocol=pickle.HIGHEST_PROTOCOL)
    if cmd == "run":
        from . import report, twin
        twins, rels = twin.write(st)
        print(f"Twin: {len(twins):,} twins, {len(rels):,} relationships -> {OUT / 'adt'}")
        print(f"Twin view: {report.write(st)}")
    if cmd == "docs" or not getattr(args, "no_docs", False):
        from . import figures
        figures.write_all(st)
    b = st.results["baseline"]
    print(f"Done in {time.time() - t0:.0f} s. Current state: {int(b.over_any.sum())} of "
          f"{int(st.inp.assessed.sum())} assessed segments over the limit "
          f"({int(b.over_day.sum())} by day, {int(b.over_night.sum())} by night).")
