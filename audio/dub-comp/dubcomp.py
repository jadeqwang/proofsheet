#!/usr/bin/env python
"""dub-comp: compare several human-dub vocal takes against a reference lead stem, line by line, and comp the best.

    PY=/home/jade/Documents/video-toolkit/.venv/bin/python
    $PY dubcomp.py <config.json> prep|asr|locate|f0|align|score|report|clips|comp|all [options]

See README.md for the process and config format.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Cfg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('config')
    ap.add_argument('cmd', choices=['prep', 'asr', 'locate', 'f0', 'align', 'score', 'report', 'clips', 'comp', 'auto', 'ab', 'plots', 'all'])
    ap.add_argument('--decisions', help='comp: decisions JSON (default <work>/decisions_provisional.json, written by report)')
    ap.add_argument('--out', help='comp: output name stem (default comp_provisional)')
    ap.add_argument('--a'); ap.add_argument('--b')
    ap.add_argument('--lines', help='plots: comma-separated line indices')
    a = ap.parse_args()
    cfg = Cfg(a.config)
    steps = ['prep', 'asr', 'locate', 'f0', 'align', 'score', 'report', 'clips', 'comp', 'report'] if a.cmd == 'all' else [a.cmd]
    for s in steps:
        print(f'== {s} ==', flush=True)
        if s == 'prep':
            import prep; prep.prep(cfg)
        elif s == 'asr':
            import prep; prep.asr(cfg)
        elif s == 'locate':
            import locate; locate.locate(cfg)
        elif s == 'f0':
            import pitch; pitch.f0_all(cfg)
        elif s == 'align':
            import falign; falign.align_all(cfg)
        elif s == 'score':
            import score; score.score_all(cfg)
        elif s == 'report':
            import report
            if a.decisions:                                                  # keepers table for a decisions file (does not regenerate report.md)
                import keepers; keepers.keepers(cfg, a.decisions)
            else:
                report.report(cfg)
        elif s == 'clips':
            import clips; clips.clips(cfg)
        elif s == 'plots':
            import score; score.plots(cfg, [int(x) for x in a.lines.split(',')] if a.lines else None)
        elif s == 'auto':
            import comp; comp.comp(cfg, a.decisions, a.out, dry=True)      # resolve + print the automation table, render nothing
        elif s == 'ab':
            import tune; tune.ab(cfg, a.a, a.b)                              # A/B excerpts of the most-corrected units: --a comp_v7 --b comp_v7_tune60
        elif s == 'comp':
            import comp; comp.comp(cfg, a.decisions, a.out)


if __name__ == '__main__':
    main()
