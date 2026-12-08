# This code logs the lock-in reading and the cryostat temperature at a fixed interval.
# It is meant to run while the cryostat is cooling down: nothing is set, the iTC setpoint and
# heater are left alone, and one row is appended every t_interval seconds until Ctrl+C.

import time
import matplotlib.pyplot as plt
import os
import shutil
import datetime

import sys
# The libraries live in the repository's Libraries folder rather than next to this
# template, so that folder goes on the import path before they are imported.
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(_here, '..', '..', 'Libraries')))

from SR830 import *
from MercuryITC import *
from VgSweep import PointLogger

# Instrument addresses for this cryostat. The Mercury iTC address is site-specific, so it
# lives in config.py (git-ignored); the address below is a local bus name.
lockin1_address = 'lockin1 address'
CRYOSTAT = 'Optistat' # key in config.py: selects the iTC address
UID_sample = 'HE4' # iTC device UID of the sample thermometer on this iTC

# Measurement options. With T_meas = False the script never connects to the iTC and records
# T_fixed instead, which is only useful for testing the lock-in side on its own.
T_meas = True    # sample temperature from the Mercury iTC
T_fixed = 0.01   # temperature used throughout when T_meas = False (unit: K)

t_interval = 5 # s between readings

# Auto-gain pauses the log for as long as the SR830 takes to change range, so a long run may
# prefer to fix the sensitivity and set autorange = False.
autorange = True

# Initialise communication with the instruments
lockin1 = SR830_config(lockin1_address) # Measure Vxx
if T_meas:
    itc = ITC_from_config(CRYOSTAT) # Mercury iTC: one connection for the whole run

# Setting up paths to data folder
date_str = datetime.datetime.now().strftime("%d%m%y")
time_str = datetime.datetime.now().strftime("%H%M%S")
script_dir = os.path.dirname(os.path.abspath(__file__)) # Path to the folder where your main.py lives
data_folder = os.path.join(script_dir, date_str) # Path to your manually created 'data' folder
os.makedirs(data_folder, exist_ok=True) # Make sure data folder exists
script_basename = os.path.splitext(os.path.basename(__file__))[0]
script_copy_name = f"{script_basename}_{date_str}_{time_str}.py"
shutil.copy(__file__, os.path.join(data_folder, script_copy_name))
txt_filename = f"T_monitor_{date_str}_{time_str}.txt"
txt_path = os.path.join(data_folder, txt_filename)
fig_path_1 = os.path.join(data_folder, f"T_monitor_Vxx_{date_str}_{time_str}.png")

plt.ion()  # turn on interactive mode

# Plot 1 : Vxx over T
fig1, ax1 = plt.subplots()
ax1.set_xlabel("T (K)")
ax1.set_ylabel("Vxx (V)")
ax1.set_title('Vxx vs T')
line1, = ax1.plot([], [], 'o', c='b', markersize=3)

# One row per reading, appended and flushed as it is measured; the live plot is throttled
# so that drawing cannot slow the logging down.
log = PointLogger(txt_path,
                  columns = [('T (K)', 12, 4), ('time (s)', 10, 1),
                             ('Vxx (V)', 15, 9), ('Phase (degree)', 15, 6)],
                  curves = [(fig1, ax1, line1, 2)],
                  meta = [f'# Logging started on {date_str} at {time_str}'])

print(f'Logging every {t_interval} s; press Ctrl+C to stop.')

t_start = time.perf_counter()
t_next = t_start

try:
    while True:

        if T_meas:
            T_now = ITC_read_temp(itc, UID_sample)
        else:
            T_now = T_fixed

        Vxx = SR830_meas(lockin1, 'X', autorange = autorange)
        phase = SR830_meas(lockin1, 'phase', autorange = False)

        elapsed = time.perf_counter() - t_start
        log.add(T_now, elapsed, Vxx, phase)
        print(f'T = {T_now:.3f} K, Vxx = {Vxx:.4e} V, t = {elapsed/3600:.2f} h')

        # Pace against the start of the run rather than the previous reading, so slow reads
        # do not make the interval drift.
        t_next = t_next + t_interval
        remaining = t_next - time.perf_counter()
        if remaining > 0:
            time.sleep(remaining)
        else:
            print(f'WARNING: a reading took {-remaining:.1f} s longer than the {t_interval} s interval.')
            t_next = time.perf_counter()

except (KeyboardInterrupt, Exception) as stop:
    print('\nLogging stopped.')
    if not isinstance(stop, KeyboardInterrupt):
        print(f'  (stopped by {type(stop).__name__}: {stop})')
    try:
        log.close() # draws the final point before the figure is saved
        plt.ioff()
        fig1.savefig(fig_path_1, dpi=300)
        print(f"Figure saved: {fig_path_1}")
    except Exception as err:
        print(f"Could not save the figure after the stop: {err}")
    print(f'Data saved: {txt_path}')
    if T_meas:
        itc.close()
    SR830_close(lockin1)
    raise SystemExit
