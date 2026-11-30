# This code is for measurements involving sweeping/stepping voltage output from NI DAQ 
# Preferbaly for split gate devices
# For assymetrical split gate sweeping where G is varied with the offset voltage during each sweep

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
from DAQ import * 
from MercuryITC import *
from VgSweep import build_vsg_plan, choose_conflict_policy, PointLogger

# Instrument addresses for this cryostat. The Mercury iTC address is site-specific, so it
# lives in config.py (git-ignored); the address below is a local bus name.
lockin1_address = 'lockin1 address'
CRYOSTAT = 'Optistat' # key in config.py: selects the iTC address
UID_sample = 'MB1.T1' # iTC device UID of the sample thermometer, check it on the front panel

# Measurement options. With T_meas = False the script never connects to the iTC and uses
# T_fixed throughout, which saves time and cannot fail if the iTC is unavailable.
T_meas = True    # sample temperature from the Mercury iTC
T_fixed = 0.01   # temperature used throughout when T_meas = False (unit: K)

# Initialise communication with the instruments
lockin1 = SR830_config(lockin1_address) # Measure Vxx
if T_meas:
    itc = ITC_from_config(CRYOSTAT) # Mercury iTC: one connection for the whole run

# Defining the sensitivity of pre-amp
Sens1 = 1e-6 # when current pre-amp has a sensitivity of 1uA/V

# Setting up paths to data folder
date_str = datetime.datetime.now().strftime("%d%m%y")
time_str = datetime.datetime.now().strftime("%H%M%S")
script_dir = os.path.dirname(os.path.abspath(__file__)) # Path to the folder where your main.py lives
data_folder = os.path.join(script_dir, date_str) # Path to your manually created 'data' folder
os.makedirs(data_folder, exist_ok=True) # Make sure data folder exists
script_basename = os.path.splitext(os.path.basename(__file__))[0]
script_copy_name = f"{script_basename}_{date_str}_{time_str}.py"
shutil.copy(__file__, os.path.join(data_folder, script_copy_name))
fig_path_1 = os.path.join(data_folder, f"Vsg_sweep_Ixx_{date_str}_{time_str}.png")

# Setting sweep parameters
repeats = 1 # number of repeats
Vsd = 1e-5 # source-drain voltage in Volts
depletion = True # enable the ensure-depletion nudge at the sweep turnaround

Vsg_rate_down = 20 # V/hr
Vsg_rate_up = 20 # V/hr
Vsg_step = 1e-3 # V per measurement (target sampling step)
Vsg_chan = 650

Vsg_2_start = -1.2
Vsg_2_end = -2.5
Vsg_2_step = -0.025 
Vsg_2 = Vsg_2_start + np.arange(int(round((Vsg_2_end - Vsg_2_start) / Vsg_2_step)) + 1) * Vsg_2_step
Vsg_2_chan = 654

Vtg_start = -1.850
Vtg_end = -2.000
Vtg_step = -0.025
Vtg = Vtg_start + np.arange(int(round((Vtg_end - Vtg_start) / Vtg_step)) + 1) * Vtg_step
Vtg_chan = 652

Vdc_start = 0
Vdc_end = 0
Vdc_step = 0.025
Vdc = Vdc_start + np.arange(int(round((Vdc_end - Vdc_start) / Vdc_step)) + 1) * Vdc_step
Vdc_chan = 653

# Initialise and zero all DAQ channels being used
#DAQsweep(Vsg_chan, start = -1.02, end = 0, rate = 100)
#DAQsweep(Vtg_chan, start = 0, end = 0, rate = 100)
#DAQsweep(Vdc_chan, start = 1.375, end = 0, rate = 100)
DAQset(Vsg_chan,0)
DAQset(Vtg_chan,0)
DAQset(Vdc_chan,0)

# The offset gate Vsg_2 is stepped, so each of its values gets its own sweep plan: Vsg is
# swept from that value down to the end of the Vsg_2 range, then back.
tc = SR830_meas_TC(lockin1)
Vsg_conflict = choose_conflict_policy(Vsg_rate_down, Vsg_rate_up, Vsg_step, tc)
Vsg_plans = {vsg_2: build_vsg_plan(vsg_2, Vsg_2[-1], Vsg_rate_down,
                                   Vsg_2[-1], vsg_2, Vsg_rate_up,
                                   Vsg_step, tc, Vsg_conflict, quiet = True)
             for vsg_2 in Vsg_2}

# Program paused for users to build their circuits
t = repeats * sum(len(plan.grid['down']) * plan.dwell['down'] + len(plan.grid['up']) * plan.dwell['up']
                  for plan in Vsg_plans.values()) * len(Vtg) * len(Vdc) / 3600
t_sweep = repeats * (abs((np.max(Vtg) - np.min(Vtg)))/100 + abs(np.max(Vsg_2) - np.min(Vsg_2))/100)
n_vsg = repeats * sum(len(plan.grid['down']) + len(plan.grid['up']) for plan in Vsg_plans.values()) * len(Vtg) * len(Vdc)
print(f'Vsg: {n_vsg} points total ({repeats} repeat(s)), {t:.3f} h;  other ramps: {t_sweep:.3f} h')
print(f'This measurement takes about {(t + t_sweep):.3f} hours.')
answer = input("Continue? [Y/N]: ")

if answer.strip().upper() != "Y":
    print("Stopping script.")
    if T_meas:
        itc.close()
    SR830_close(lockin1)
    raise SystemExit

print("Continuing...")

DAQsweep(Vsg_chan, start = 0, end = Vsg_2_start, rate = 100)
DAQsweep(Vsg_2_chan, start = 0, end = Vsg_2_start, rate = 100)
DAQsweep(Vtg_chan, start = 0, end = Vtg_start, rate = 100)
DAQsweep(Vdc_chan, start = 0, end = Vdc_start, rate = 100)
time.sleep(10)

def Vsg_sweep(sweep):
        
    '''
    Measuring current through the device while sweeping the split gate voltage. 
    Plot the graph and save the data.

    Args:
        sweep: upsweep or downsweep; type:string
    '''

    global vsg

    txt_filename = f"Vsg_sweep_{date_str}_{time_str}_{sweep}_Vtg={vtg:.3f}V_Vdc={vdc:.3f}mV_Vsg={vsg_2:.3f}V_{counter}.txt"
    txt_path = os.path.join(data_folder, txt_filename)

    # New line per vtg
    if sweep == 'up':
        line1, = ax1.plot([], [], 'o', c='r', markersize=3, ls='')
    if sweep == 'down':
        line1, = ax1.plot([], [], 'o', c='b', markersize=3, ls='')

    dwell = Vsg_dwell[sweep]
    settle = Vsg_settle[sweep]
    sweep_start = time.perf_counter()

    # One row per point, appended and flushed as it is measured; the live plot is throttled
    # so that drawing cannot drag the sweep rate down.
    log = PointLogger(txt_path,
                      columns = [('Vsg (V)', 15, 6), ('Ixx (nA)', 15, 8),
                                 ('Phase1 (degree)', 15, 6), ('Temperature (K)', 15, 6)],
                      curves = [(fig1, ax1, line1, 1)],
                      meta = [f'# Measurement taken on {date_str} at {time_str}'])

    pending = None

    for vsg in Vsg_map[sweep]:

        DAQset(channel = Vsg_chan, voltage = vsg)
        t_set = time.perf_counter() # the gate voltage is now applied

        # Everything up to the sleep below runs while the lock-in settles: finish the
        # previous point (one log row + throttled plot) and read this point's temperature,
        # so that work no longer lengthens the point period.
        if pending is not None:
            log.add(*pending)

        if T_meas:
            T_samp_meas = ITC_read_temp(itc, UID_sample)
        else:
            T_samp_meas = T_fixed

        # settle is a minimum: the time already spent above counts towards it.
        remaining = settle - (time.perf_counter() - t_set)
        if remaining > 0:
            time.sleep(remaining)

        Ixx_meas = SR830_meas(lockin1, 'X') * Sens1

        # Ensure depletion (toggle `depletion` at the top), but only at the sweep
        # turnaround: the last point of Vsg_down or the first point of Vsg_up.
        is_endpoint = (sweep == 'down' and vsg == Vsg_map['down'][-1]) or (sweep == 'up' and vsg == Vsg_map['up'][0])
        if depletion and is_endpoint and 0 < Ixx_meas / Vsd < 3e-6:
            vsg = vsg - 0.1
            DAQset(channel = Vsg_chan, voltage = vsg)
            time.sleep(settle)  # let the lock-in settle before re-reading
            Ixx_meas = SR830_meas(lockin1, 'X') * Sens1
            Vsg_meas = vsg
        else:
            Vsg_meas = vsg

        Phase1_meas = SR830_meas(lockin1, 'phase')
        pending = (Vsg_meas, Ixx_meas * 1e+9, Phase1_meas, T_samp_meas) # nA

        # Pace the point to the requested dwell (measured set-to-set).
        remaining = dwell - (time.perf_counter() - t_set)
        if remaining > 0:
            time.sleep(remaining)

    if pending is not None:
        log.add(*pending) # flush the final point
    log.close()

    sweep_elapsed = time.perf_counter() - sweep_start
    achieved_rate = abs(Vsg_map[sweep][-1] - Vsg_map[sweep][0]) / sweep_elapsed * 3600
    print(f"Average Vsg rate ({sweep}): {achieved_rate:.2f} V/hr (requested {Vsg_rate[sweep]:.2f} V/hr)")

    fig1.savefig(fig_path_1, dpi=300)
    print(f"Figure saved: {fig_path_1}")
    return vsg

counter = 1
vsg = None

plt.ion()  # turn on interactive mode

# Plot 1 : Ixx over Vsg
fig1, ax1 = plt.subplots()
ax1.set_xlabel("Vsg (V)")
ax1.set_ylabel("Ixx (nA)")
ax1.set_title('Ixx vs Vsg')

try:
    while counter <= repeats:

        for vtg in Vtg:

            print('Vtg is set to: ',vtg,'V')
            DAQset(Vtg_chan, vtg)
            if len(Vtg) > 1:
                print('Stabilising Vtg...')
                time.sleep(10)

            for vdc in Vdc:

                print('Vdc is set to: ',vdc,'V')
                DAQset(Vdc_chan, vdc)
                if len(Vdc) > 1:
                    print('Stabilising Vdc...')
                    time.sleep(10)

                for vsg_2 in Vsg_2:

                    print('Vsg_2 is set to: ',vsg_2,'V')
                    DAQset(Vsg_2_chan, vsg_2)
                    if len(Vsg_2) > 1:
                        print('Stabilising Vsg_2 ...')
                        time.sleep(10)

                    plan = Vsg_plans[vsg_2]
                    Vsg_map, Vsg_dwell, Vsg_settle, Vsg_rate = plan.grid, plan.dwell, plan.settle, plan.rate

                    vsg_final = Vsg_sweep(sweep = 'down')
                    vsg_final = Vsg_sweep(sweep = 'up')

                DAQsweep(Vsg_2_chan, start = vsg_2, end = Vsg_2_start, rate = 100)

            DAQsweep(Vdc_chan, start = vdc, end = Vdc_start, rate = 100)

        DAQsweep(Vtg_chan, start = vtg, end = Vtg_start, rate = 100)

        counter = counter + 1

except (KeyboardInterrupt, Exception) as stop:
    print(f"\nInterrupted at Vsg={vsg:.3f}V, Vtg={vtg:.3f}V, Vdc={vdc:.3f}V, repeat={counter}")
    if not isinstance(stop, KeyboardInterrupt):
        print(f"  (stopped by {type(stop).__name__}: {stop})")
    answer = input("Zero all outputs? [Y/N]: ")
    if answer.strip().upper() == "Y":
        try:
            plt.ioff()
            fig1.savefig(fig_path_1, dpi=300)
            print(f"Figure saved: {fig_path_1}")
        except Exception as err:
            print(f"Could not save the figure after the stop: {err}")
        DAQsweep(Vdc_chan, start=vdc, end=0, rate=100)
        DAQsweep(Vtg_chan, start=vtg, end=0, rate=100)
        DAQsweep(Vsg_chan, start=vsg, end=0, rate=100)
        DAQsweep(Vsg_2_chan, start=vsg_2, end=0, rate=100)
    if T_meas:
        itc.close()
    SR830_close(lockin1)
    raise SystemExit 

plt.ioff()
DAQsweep(Vdc_chan, start = Vdc_start, end = 0, rate = 100)
DAQsweep(Vtg_chan, start = Vtg_start, end = 0, rate = 100)
DAQsweep(Vsg_chan, start = vsg_final, end = 0, rate = 100)
DAQsweep(Vsg_2_chan, start = Vsg_2_start, end = 0, rate = 100)
if T_meas:
    itc.close()
SR830_close(lockin1)
