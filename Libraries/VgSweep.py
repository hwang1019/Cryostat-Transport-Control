# Shared sweep planning and point logging for the Vg sweep templates.
#
# The templates are near-copies of each other and differ only in which instruments are
# wired in. The parts that have to stay identical live here: the step/rate/settle maths
# (make_vsg_sweep), the interactive conflict policy (choose_conflict_policy) and the
# append-only log with its throttled live plot (PointLogger).

import time
from collections import namedtuple

import matplotlib.pyplot as plt
import numpy as np


def dwell_needed(rate, step):
    '''Per-point dwell (s) required to satisfy both the step and the rate.'''
    return abs(step) / (abs(rate) / 3600)


def make_vsg_sweep(start, end, rate, step, tc, mode, settle_floor = 0, quiet = False):
    '''
    Build a staircase grid with ~step spacing plus the dwell (s) and settle (s) per point.

    The requested step, rate and lock-in settle (5 x TC) cannot always all be met. The
    conflict is resolved by `mode`:
        'rate'     -> widen the step  (rate exact, coarser sampling)
        'interval' -> keep the step   (rate slows below the request)
        'settle'   -> keep both       (shorten the settle, down to settle_floor if needed)

    Args:
        start: start voltage (unit: V)
        end: end voltage (unit: V)
        rate: sweep rate (unit: V/hr)
        step: target sampling step (unit: V)
        tc: lock-in time constant (unit: s)
        mode: conflict policy, see above
        settle_floor: shortest settle the 'settle' policy may use (unit: s)
        quiet: do not print the per-sweep summary

    Return:
        (grid, dwell, settle_use), in V and s.
    '''
    settle_full = 5 * tc
    rate_vs = abs(rate) / 3600
    d_req = abs(step) / rate_vs # dwell the requested step and rate need together

    if mode == 'interval': # hold the step; the rate gives way
        step_eff, settle_use = abs(step), settle_full
    else: # hold the rate; 'settle' shortens the settle to fit (no minimum), 'rate' widens the step
        settle_use = settle_full if mode == 'rate' else min(max(d_req, settle_floor), settle_full)
        step_eff = max(abs(step), rate_vs * settle_use)

    n = max(1, int(round(abs(end - start) / step_eff)))
    grid = np.linspace(start, end, n + 1) # linspace snaps onto both endpoints
    actual_step = abs(end - start) / n
    dwell = max(actual_step / rate_vs, settle_use) # the rate gives way only in 'interval' mode
    rate_use = actual_step / dwell * 3600

    if mode == 'rate' and actual_step > abs(step):
        note = '  [step widened to hold the rate]'
    elif mode == 'interval' and rate_use < abs(rate) - 1e-9:
        note = '  [rate slowed to hold the step]'
    elif mode == 'settle' and settle_use < settle_full:
        note = '  [settle shortened]'
    else:
        note = ''
    if not quiet:
        print(f'Vsg {start:.3f} -> {end:.3f} V  [{mode}]:  step {actual_step*1e3:.3f} mV, '
              f'rate {rate_use:.2f} V/hr, settle {settle_use*1e3:.0f} ms ({settle_use/tc:.1f} x TC), '
              f'{n + 1} points, {dwell*1e3:.0f} ms/point{note}')

    return grid, dwell, settle_use


def choose_conflict_policy(rate_down, rate_up, step, tc):
    '''
    Pick how to resolve a step/rate/settle conflict, asking only when there is one.

    Return:
        'rate', 'interval' or 'settle' (see make_vsg_sweep).
    '''
    settle_full = 5 * tc
    if min(dwell_needed(rate_down, step), dwell_needed(rate_up, step)) >= settle_full:
        return 'rate'

    print(f'Conflict: a {abs(step)*1e3:.2f} mV step needs {dwell_needed(rate_down, step)*1e3:.0f} ms/point '
          f'at {rate_down:.1f} V/hr, but the lock-in settle is {settle_full*1e3:.0f} ms (5 x TC).')
    print('  [1] prioritise sweep rate     (widen the step; coarser sampling)')
    print('  [2] prioritise sampling step  (keep the step; the rate slows below the request)')
    print('  [3] lower settling time       (keep both; shorten the settle, down to 0 if needed)')
    choice = input('Conflict policy [1/2/3]: ').strip()
    mode = {'1': 'rate', '2': 'interval', '3': 'settle'}.get(choice, 'rate')
    print('Vsg conflict policy:', mode)
    return mode


VsgPlan = namedtuple('VsgPlan', 'grid dwell settle rate')


def build_vsg_plan(start_down, end_down, rate_down,
                   start_up, end_up, rate_up,
                   step, tc, mode, quiet = False):
    '''
    Build both sweep directions and return them keyed by 'down' and 'up'.

    Return:
        VsgPlan with the attributes grid, dwell, settle and rate, each a dict.
    '''
    down = make_vsg_sweep(start_down, end_down, rate_down, step, tc, mode, quiet = quiet)
    up = make_vsg_sweep(start_up, end_up, rate_up, step, tc, mode, quiet = quiet)
    return VsgPlan(grid = {'down': down[0], 'up': up[0]},
                   dwell = {'down': down[1], 'up': up[1]},
                   settle = {'down': down[2], 'up': up[2]},
                   rate = {'down': rate_down, 'up': rate_up})


class PointLogger:
    '''
    Append-only measurement log with a throttled live plot.

    One row is appended and flushed per point, so the file stays complete if the run is
    interrupted and the cost of writing does not grow with the number of points. The live
    plot is refreshed often enough to follow the sweep but is capped at a small fraction
    of the wall time, so drawing cannot drag the sweep rate down.

    Args:
        path: text file to write (created or truncated)
        columns: sequence of (header, width, precision) for the numeric columns
        curves: sequence of (figure, axes, line, column) to draw against column 0
        meta: comment lines written above the column header
        period: minimum time between redraws (unit: s)
    '''

    def __init__(self, path, columns, curves = (), meta = (), period = 1.0):
        self.columns = list(columns)
        self.curves = list(curves)
        self.data = [[] for _ in self.columns]
        self.count = 0
        self.period = period
        self._last_draw = -1e9
        self._log = open(path, mode = 'w')
        for line in meta:
            self._log.write(f'{line}\n')
        self._log.write('# Columns: ' + ', '.join(header for header, _, _ in self.columns) + '\n')
        self._log.write(' '.join(f'{header:>{width}}' for header, width, _ in self.columns) + '\n')

    def add(self, *values):
        '''Append one point and refresh the plot when it is due.'''
        if len(values) != len(self.columns):
            raise ValueError(f'expected {len(self.columns)} values, got {len(values)}')
        for column, value in zip(self.data, values):
            column.append(value)
        self._log.write(' '.join(f'{value:{width}.{precision}f}'
                                 for value, (_, width, precision) in zip(values, self.columns)) + '\n')
        self._log.flush()
        self.count += 1
        if time.perf_counter() - self._last_draw >= self.period:
            self._draw()

    def _draw(self):
        t_draw = time.perf_counter()
        x = self.data[0]
        for fig, ax, line, column in self.curves:
            line.set_data(x, self.data[column])
            ax.relim()
            ax.autoscale_view() # auto-adjust axes
            fig.canvas.draw()
            fig.canvas.flush_events()
        plt.pause(0.01) # GUI events + Ctrl+C only
        self.period = max(1.0, 12 * (time.perf_counter() - t_draw)) # <= ~8% drawing
        self._last_draw = time.perf_counter()

    def close(self):
        '''Draw the final point and close the file.'''
        if self.count:
            self._draw()
        self._log.close()
