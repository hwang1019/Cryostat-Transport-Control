# This code records the lock-in voltage (Vxx) while stepping the temperature.
# It is the temperature-series template with no gates or DAQ channels: the Mercury iTC is
# given each setpoint in turn and, once the sample thermometer has settled, the SR830
# reading is recorded and plotted against temperature.

import numpy as np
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

# Measurement options. With T_meas = False the script never connects to the iTC: it takes a
# single reading at T_fixed instead of stepping the temperature.
T_meas = True    # sample temperature from the Mercury iTC
T_fixed = 0.01   # temperature used throughout when T_meas = False (unit: K)

# Auto-gain pauses the measurement for as long as the SR830 takes to change range, so a long
# run may prefer to fix the sensitivity and set autorange = False.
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
fig_path_1 = os.path.join(data_folder, f"T_step_Vxx_{date_str}_{time_str}.png")

# Temperature steps. Each setpoint is written to the iTC, then the script waits until the
# sample thermometer has stayed within T_tol for T_stable_reads consecutive readings.
repeats = 1 # number of sweeps through the temperature list
T_start = 0.3 # K
T_end = 1.0 # K
T_step = 0.1 # K
T_tol = 0.01 # K
T_stable_reads = 5 # consecutive readings within T_tol
T_poll = 5 # s between thermometer readings
T_timeout = 3600 # s before giving up on a setpoint

if T_meas:
    T_arr = T_start + np.arange(int(round((T_end - T_start) / T_step)) + 1) * T_step
else:
    T_arr = np.array([T_fixed])
print('T array is',T_arr)

# Program paused for users to build their circuits
T_wait_est = 600 # s per temperature step, for the time estimate only
t = repeats * len(T_arr) * T_wait_est / 3600
print(f'{repeats * len(T_arr)} points total ({repeats} repeat(s) of {len(T_arr)} temperature step(s)).')
print(f'This measurement takes about {t:.3f} hours, including up to {T_wait_est/60:.0f} min of settling per temperature.')
answer = input("Continue? [Y/N]: ")

if answer.strip().upper() != "Y":
    print("Stopping script.")
    if T_meas:
        itc.close()
    SR830_close(lockin1)
    raise SystemExit

print("Continuing...")

def wait_for_temperature(T_set):
    '''
    Set the iTC to T_set and wait until the sample thermometer has settled.

    Return the last measured temperature (unit: K).
    '''
    ITC_set_temp(itc, UID_sample, T_set)
    print('T is set to: ',T_set,'K')

    t_wait = time.time()
    stable = 0
    while stable < T_stable_reads:
        T_now = ITC_read_temp(itc, UID_sample)
        print(f'T = {T_now:.3f} K')
        if abs(T_now - T_set) <= T_tol:
            stable = stable + 1
        else:
            stable = 0
        if time.time() - t_wait > T_timeout:
            print('Temperature did not settle within the timeout; continuing.')
            break
        time.sleep(T_poll)

    return ITC_read_temp(itc, UID_sample)

def measure(T_set):
    '''
    Measure Vxx and the phase once at the current temperature.

    Return (T, Vxx, phase), in K, V and degrees.
    '''
    if T_meas:
        T_now = wait_for_temperature(T_set)
    else:
        T_now = T_fixed

    Vxx = SR830_meas(lockin1, 'X', autorange = autorange)
    phase = SR830_meas(lockin1, 'phase', autorange = False)

    return T_now, Vxx, phase

counter = 1
T_set = None

plt.ion()  # turn on interactive mode

# Plot 1 : Vxx over T
fig1, ax1 = plt.subplots()
ax1.set_xlabel("T (K)")
ax1.set_ylabel("Vxx (V)")
ax1.set_title('Vxx vs T')
line1, = ax1.plot([], [], 'o-', c='b', markersize=4)

try:
    for counter in range(1, repeats + 1):

        txt_filename = f"T_step_{date_str}_{time_str}_{counter}.txt"
        txt_path = os.path.join(data_folder, txt_filename)

        # One row per temperature, appended and flushed as it is measured; the live plot is
        # throttled so that drawing cannot slow the temperature steps down.
        log = PointLogger(txt_path,
                          columns = [('T (K)', 12, 4), ('T set (K)', 12, 4),
                                     ('Vxx (V)', 15, 9), ('Phase (degree)', 15, 6)],
                          curves = [(fig1, ax1, line1, 2)],
                          meta = [f'# Measurement taken on {date_str} at {time_str}, repeat {counter}'])

        for T_set in T_arr:
            T_now, Vxx, phase = measure(T_set)
            log.add(T_now, T_set, Vxx, phase)

        log.close()

except (KeyboardInterrupt, Exception) as stop:
    print(f"\nInterrupted at T={T_set} K, repeat={counter}")
    if not isinstance(stop, KeyboardInterrupt):
        print(f"  (stopped by {type(stop).__name__}: {stop})")
    try:
        plt.ioff()
        fig1.savefig(fig_path_1, dpi=300)
        print(f"Figure saved: {fig_path_1}")
    except Exception as err:
        print(f"Could not save the figure after the stop: {err}")
    print('The iTC keeps its last setpoint.')
    if T_meas:
        itc.close()
    SR830_close(lockin1)
    raise SystemExit

plt.ioff()
fig1.savefig(fig_path_1, dpi=300)
print(f"Figure saved: {fig_path_1}")
if T_meas:
    itc.close()
SR830_close(lockin1)
