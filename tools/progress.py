"""Machine-readable progress for the launcher.

  @@step <n> <total> <label>     a phase starts
  @@progress <percent>           overall progress (0-100)
  @@done <seconds>               the whole run finished

Lines without @@ are normal log output.  Detail chatter from the rebuild ("record kept raw")
is routed through detail() and only shown with --verbose.
"""
import sys, time

STEPS = []
_t0 = time.time()
_cur = 0
VERBOSE = False


def plan(labels):
    STEPS[:] = labels


def step(label):
    global _cur
    _cur = STEPS.index(label) + 1 if label in STEPS else _cur + 1
    print('@@step %d %d %s' % (_cur, len(STEPS), label), flush=True)
    print('@@progress %d' % int(100 * (_cur - 1) / max(1, len(STEPS))), flush=True)


def done():
    print('@@progress 100', flush=True)
    print('@@done %.1f' % (time.time() - _t0), flush=True)


def detail(msg):
    if VERBOSE:
        print(msg, flush=True)
