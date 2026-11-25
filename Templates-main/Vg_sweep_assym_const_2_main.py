# This code is for measurements involving sweeping/stepping voltage output from NI DAQ
# Preferbaly for split gate devices
# For assymetrical split gate sweeping where the offset voltage remains constant during each sweep
# Second lock-in (lockin2) records Vm alongside the Ixx current from lockin1

import numpy as np
import time
import matplotlib.pyplot as plt
import os
import shutil
import datetime
import sys
from SR7265 import *
from DAQ import *
#from MercuryIPS import *
from LakeShore import LakeShore

# Instrument addresses for this cryostat. The 370 AC bridge address is site-specific, so
# it lives in config.py (git-ignored); the addresses below are local bus names.
lockin1_address = 'GPIB0::12::INSTR'
lockin2_address = 'GPIB0::11::INSTR'
#IPS_address = 'ASRL10::INSTR'

# Initialise communication with the instruments
lockin1 = SR7265_config(lockin1_address) # Measure Vxx
lockin2 = SR7265_config(lockin2_address) # Measure Vm
#IPS = IPS_config(IPS_address)
lakeshore = LakeShore.from_config() # 370 bridge: host, port and channel from config.py
lakeshore.test()
lakeshore.close()

# Defining the sensitivity of pre-amp
Sens1 = 1e-6 # when current pre-amp has a sensitivity of 1uA/V
Sens2 = 100 # lockin2 voltage-amplifier gain; true Vm = lockin2 reading / Sens2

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
fig_path_2 = os.path.join(data_folder, f"Vsg_sweep_Vm_{date_str}_{time_str}.png")

# Setting sweep parameters
repeats = 20 # number of repeats
Vsd = 1e-5 # source-drain voltage in Volts
depletion = True # enable the ensure-depletion nudge at the sweep turnaround

Vsg_start_down = 0 # V
Vsg_end_down = -6 # V
Vsg_start_up = Vsg_end_down
Vsg_end_up = Vsg_start_down
Vsg_rate_down = 50 # V/hr
Vsg_rate_up = 50 # V/hr
Vsg_step = 1e-3 # V per measurement (target sampling step)

Vsg_1_chan = 650
Vsg_2_chan = 653

Vsg_offset_start = 0
Vsg_offset_end = 0
Vsg_offset_step = 0.025
Vsg_offset_arr = Vsg_offset_start + np.arange(int(round((Vsg_offset_end - Vsg_offset_start) / Vsg_offset_step)) + 1) * Vsg_offset_step

Vtg_start = 0
Vtg_end = 0
Vtg_step = -0.025
Vtg = Vtg_start + np.arange(int(round((Vtg_end - Vtg_start) / Vtg_step)) + 1) * Vtg_step
Vtg_chan = 652

Vdc_start = 0
Vdc_end = 0
Vdc_step = 0.025
Vdc = Vdc_start + np.arange(int(round((Vdc_end - Vdc_start) / Vdc_step)) + 1) * Vdc_step
Vdc_chan = 654

# 5 x TC is the nominal settle wait, but there is no minimum: in 'settle' mode the wait
# may be shortened as far as the requested step/rate allow (down to 0).
tc = SR7265_meas_TC(lockin1)
settle_full = 5 * tc
settle_floor = 0

def make_vsg_sweep(start, end, rate, step):

    '''
    Build a staircase grid with ~step spacing plus the dwell (s) and settle (s) per point.

    When the requested step is too fine to reach `rate` within the settle time, the
    conflict is resolved by Vsg_conflict (chosen interactively below):
        'rate'     -> widen the step  (rate exact, coarser sampling)
        'interval' -> keep the step   (rate slows below the request)
        'settle'   -> keep both       (shorten the settle, down to 0 if needed)

    Args:
        start: start voltage (unit: V)
        end: end voltage (unit: V)
        rate: sweep rate (unit: V/hr)
        step: target sampling step (unit: V)

    Return:
        (grid, dwell, settle_use), in V and s.
    '''

    rate_vs = abs(rate) / 3600
    mode = Vsg_conflict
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
    print(f'Vsg {start:.3f} -> {end:.3f} V  [{mode}]:  step {actual_step*1e3:.3f} mV, '
          f'rate {rate_use:.2f} V/hr, settle {settle_use*1e3:.0f} ms ({settle_use/tc:.1f} x TC), '
          f'{n + 1} points, {dwell*1e3:.0f} ms/point{note}')

    return grid, dwell, settle_use

def dwell_needed(rate, step):
    '''Per-point dwell (s) required to satisfy both the step and the rate.'''
    return abs(step) / (abs(rate) / 3600)

# Conflict policy: only prompt when the fixed step and the dedicated rate actually disagree.
if dwell_needed(Vsg_rate_down, Vsg_step) < settle_full or dwell_needed(Vsg_rate_up, Vsg_step) < settle_full:
    print(f'Conflict: a {abs(Vsg_step)*1e3:.2f} mV step needs {dwell_needed(Vsg_rate_down, Vsg_step)*1e3:.0f} ms/point '
          f'at {Vsg_rate_down:.1f} V/hr, but the lock-in settle is {settle_full*1e3:.0f} ms (5 x TC).')
    print('  [1] prioritise sweep rate     (widen the step; coarser sampling)')
    print('  [2] prioritise sampling step  (keep the step; the rate slows below the request)')
    print('  [3] lower settling time       (keep both; shorten the settle, down to 0 if needed)')
    choice = input('Conflict policy [1/2/3]: ').strip()
    Vsg_conflict = {'1': 'rate', '2': 'interval', '3': 'settle'}.get(choice, 'rate')
else:
    Vsg_conflict = 'rate'
print('Vsg conflict policy:', Vsg_conflict)

Vsg_down, Vsg_dwell_down, Vsg_settle_down = make_vsg_sweep(Vsg_start_down, Vsg_end_down, Vsg_rate_down, Vsg_step)
Vsg_up, Vsg_dwell_up, Vsg_settle_up = make_vsg_sweep(Vsg_start_up, Vsg_end_up, Vsg_rate_up, Vsg_step)

Vsg_map = {
    "up": Vsg_up,
    "down": Vsg_down,
}
Vsg_dwell = {
    "up": Vsg_dwell_up,
    "down": Vsg_dwell_down,
}
Vsg_rate = {
    "up": Vsg_rate_up,
    "down": Vsg_rate_down,
}
Vsg_settle = {
    "up": Vsg_settle_up,
    "down": Vsg_settle_down,
}

# IPS is unavailable at the moment, so the magnetic field is assumed to be zero
#B_start = 0
#B_end = 0
#B_step = 0.05
#B = B_start + np.arange(int(round((B_end - B_start) / B_step)) + 1) * B_step
#B_rate = 1
B = np.array([0.0])
print('B array is',B)

T_start = 0
T_end = 0
T_step = 0.1
T = T_start + np.arange(int(round((T_end - T_start) / T_step)) + 1) * T_step
print('T array is',T)

# Initialise and zero all DAQ channels being used
#DAQsweep(Vsg_chan, start = -1.02, end = 0, rate = 100)
#DAQsweep(Vtg_chan, start = 0, end = 0, rate = 100)
#DAQsweep(Vdc_chan, start = 1.375, end = 0, rate = 100)
#IPS_set_B(IPS,target_rate = B_rate, target_B = 0)
DAQset(Vsg_1_chan,0)
DAQset(Vsg_2_chan,0)
DAQset(Vtg_chan,0)
DAQset(Vdc_chan,0)

# Program paused for users to build their circuits
t = repeats * (len(Vsg_up) * Vsg_dwell_up + len(Vsg_down) * Vsg_dwell_down) * len(Vtg) * len(Vdc) * len(B) * len(Vsg_offset_arr) / 3600
t_sweep = repeats * (abs((np.max(Vtg) - np.min(Vtg)))/100 + abs((np.max(B)) - np.min(B))/1 + abs(np.max(Vsg_offset_arr) - np.min(Vsg_offset_arr))/100)
n_vsg = repeats * (len(Vsg_up) + len(Vsg_down)) * len(Vtg) * len(Vdc) * len(B) * len(Vsg_offset_arr)
print(f'Vsg: {n_vsg} points total ({repeats} repeat(s)), {t:.3f} h;  other ramps: {t_sweep:.3f} h')
print(f'This measurement takes about {(t + t_sweep):.3f} hours.')
answer = input("Continue? [Y/N]: ")

if answer.strip().upper() != "Y":
    print("Stopping script.")
    #IPS.close()
    lockin1.close()
    lockin2.close()
    sys.exit()

print("Continuing...")

DAQsweep(Vsg_1_chan, start = 0, end = Vsg_start_down, rate = 100)
DAQsweep(Vsg_2_chan, start = 0, end = Vsg_start_down, rate = 100)
DAQsweep(Vtg_chan, start = 0, end = Vtg_start, rate = 100)
DAQsweep(Vdc_chan, start = 0, end = Vdc_start, rate = 100)
#IPS_set_B(IPS,target_rate = B_rate, target_B = B_start)
time.sleep(10)

def Vsg_sweep_assym(sweep, vsg_offset, offset_dir, ar = False):

    '''
    Measuring current through the device while sweeping the split gate voltage.
    Plot the graph and save the data.

    Args:
        sweep: upsweep or downsweep; type:string
        vsg_offset: difference between voltage on each split gate (unit: V)
        offset_dir: direction of offset (p or n); positive when applied on Vsg_1 and vice cersa; type: string
        ar: turn autorange on or off; type: Boolean
    '''

    global vsg, vsg_incre, offset_dir_global

    offset_dir_global = offset_dir

    if offset_dir in ('p', 'P'):
        txt_filename = f"Vsg_sweep_{date_str}_{time_str}_{sweep}_Vtg={vtg:.3f}V_Vdc={vdc:.3f}mV_B={b:.3f}T_Voff={vsg_offset:.3f}V_pos_{counter}.txt"
    else:
        txt_filename = f"Vsg_sweep_{date_str}_{time_str}_{sweep}_Vtg={vtg:.3f}V_Vdc={vdc:.3f}mV_B={b:.3f}T_Voff={vsg_offset:.3f}V_neg_{counter}.txt"
    txt_path = os.path.join(data_folder, txt_filename)

    # New line per vtg
    if sweep == 'up':
        line1, = ax1.plot([], [], 'o', c='r', markersize=3, ls='')
        line2, = ax2.plot([], [], 'o', c='r', markersize=3, ls='')
    if sweep == 'down':
        line1, = ax1.plot([], [], 'o', c='b', markersize=3, ls='')
        line2, = ax2.plot([], [], 'o', c='b', markersize=3, ls='')

    # Initialise data to be recorded
    Vsg_data = []
    Ixx_data = []
    Vm_data = []
    Phase1_data = []
    Phase2_data = []
    Temp_data = []

    if offset_dir in ('p', 'P'):
        DAQsweep(Vsg_1_chan, Vsg_map[sweep][0], Vsg_map[sweep][0] + vsg_offset, 100)
    else:
        DAQsweep(Vsg_2_chan, Vsg_map[sweep][0], Vsg_map[sweep][0] + vsg_offset, 100)

    dwell = Vsg_dwell[sweep]
    settle = Vsg_settle[sweep]
    sweep_start = time.perf_counter()
    last_plot = -1e9
    plot_period = 1.0

    # Log once and append one row per point, so writing does not grow with the point count.
    log = open(txt_path, mode='w')
    log.write(f"# Measurement taken on {date_str} at {time_str}\n")
    log.write(f"# Columns: Vsg (V), Ixx (nA), Vm(muV), Phase1 (degree), Phase2 (degree), Temperature (K) \n")
    log.write(f"{'Vsg (V)':>15} {'Ixx (nA)':>15} {'Vm(muV)':>15} {'Phase1 (degree)':>15} {'Phase2 (degree)':>15} {'Temperature (K)':>15}\n")

    def record(vsg_r, ixx_r, vm_r, phase1_r, phase2_r, temp_r):
        '''Finish one point: append to the arrays, log one row, refresh the plots (throttled).'''
        nonlocal last_plot, plot_period
        Vsg_data.append(vsg_r)
        Ixx_data.append(ixx_r)
        Vm_data.append(vm_r)
        Phase1_data.append(phase1_r)
        Phase2_data.append(phase2_r)
        Temp_data.append(temp_r)
        log.write(f"{vsg_r:15.6f} {ixx_r:15.8f} {vm_r:15.6f} {phase1_r:15.6f} {phase2_r:15.6f} {temp_r:15.6f}\n")
        log.flush()
        now = time.perf_counter()
        if now - last_plot >= plot_period or len(Vsg_data) == len(Vsg_map[sweep]):
            line1.set_data(Vsg_data, Ixx_data)
            ax1.relim()
            ax1.autoscale_view()  # auto-adjust axes
            line2.set_data(Vsg_data, Vm_data)
            ax2.relim()
            ax2.autoscale_view()  # auto-adjust axes
            t_plot = time.perf_counter()
            fig1.canvas.draw()
            fig2.canvas.draw()
            fig1.canvas.flush_events()
            fig2.canvas.flush_events()
            plt.pause(0.01)  # GUI events + Ctrl+C only
            plot_period = max(1.0, 12 * (time.perf_counter() - t_plot)) # <= ~8% drawing
            last_plot = time.perf_counter()

    pending = None

    for vsg in Vsg_map[sweep]:

        vsg_incre = vsg + vsg_offset
        if offset_dir in ('p', 'P'):
            DAQset(channel = Vsg_1_chan, voltage = vsg_incre)
            DAQset(channel = Vsg_2_chan, voltage = vsg)
        else:
            DAQset(channel = Vsg_1_chan, voltage = vsg)
            DAQset(channel = Vsg_2_chan, voltage = vsg_incre)
        t_set = time.perf_counter() # the gate voltages are now applied

        if ar:
            if len(Vsg_data) % 20 == 0:
                curr_sens_1, target_sens_1, mr1 = SR7265_manualrange(lockin1)
                if mr1 == True:
                    time.sleep(10 * SR7265_meas_TC(lockin1))
                    print(f'Current lockin_1 sensitivity was {curr_sens_1} and is now set to {target_sens_1}.')
                curr_sens_2, target_sens_2, mr2 = SR7265_manualrange(lockin2)
                if mr2 == True:
                    time.sleep(10 * SR7265_meas_TC(lockin2))
                    print(f'Current lockin_2 sensitivity was {curr_sens_2} and is now set to {target_sens_2}.')

        # Everything up to the sleep below runs while the lock-in settles: finish the
        # previous point (append + one log row + throttled plots) and read this point's
        # temperature, so that work no longer lengthens the point period.
        if pending is not None:
            record(*pending)

        lakeshore = LakeShore.from_config()
        T_samp_meas = lakeshore.read_thermometer()
        lakeshore.close()

        # settle is a minimum: the time already spent above counts towards it.
        remaining = settle - (time.perf_counter() - t_set)
        if remaining > 0:
            time.sleep(remaining)

        Ixx_meas = SR7265_meas_X(lockin1) * Sens1

        # Ensure depletion (toggle `depletion` at the top), but only at the sweep
        # turnaround: the last point of Vsg_down or the first point of Vsg_up.
        is_endpoint = (sweep == 'down' and vsg == Vsg_map['down'][-1]) or (sweep == 'up' and vsg == Vsg_map['up'][0])
        if depletion and is_endpoint and 0 < Ixx_meas / Vsd < 3e-6:
            vsg = vsg - 0.1
            vsg_incre = vsg + vsg_offset
            if offset_dir in ('p', 'P'):
                DAQset(channel = Vsg_1_chan, voltage = vsg_incre)
                DAQset(channel = Vsg_2_chan, voltage = vsg)
            else:
                DAQset(channel = Vsg_1_chan, voltage = vsg)
                DAQset(channel = Vsg_2_chan, voltage = vsg_incre)
            time.sleep(settle)  # let the lock-in settle before re-reading
            Ixx_meas = SR7265_meas_X(lockin1) * Sens1
            Vsg_meas = vsg
        else:
            Vsg_meas = vsg

        Phase1_meas = SR7265_meas_Phase(lockin1)
        Vm_meas = SR7265_meas_X(lockin2) / Sens2 * 1e+6 # uV, corrected for the x100 amplifier
        Phase2_meas = SR7265_meas_Phase(lockin2)
        pending = (Vsg_meas, Ixx_meas * 1e+9, Vm_meas, Phase1_meas, Phase2_meas, T_samp_meas) # nA, uV

        # Pace the point to the requested dwell (measured set-to-set).
        remaining = dwell - (time.perf_counter() - t_set)
        if remaining > 0:
            time.sleep(remaining)

    if pending is not None:
        record(*pending) # flush the final point (this also draws it)
    log.close()

    sweep_elapsed = time.perf_counter() - sweep_start
    achieved_rate = abs(Vsg_map[sweep][-1] - Vsg_map[sweep][0]) / sweep_elapsed * 3600
    print(f"Average Vsg rate ({sweep}): {achieved_rate:.2f} V/hr (requested {Vsg_rate[sweep]:.2f} V/hr)")

    fig1.canvas.draw()
    fig1.savefig(fig_path_1, dpi=300)
    print(f"Figure saved: {fig_path_1}")
    fig2.canvas.draw()
    fig2.savefig(fig_path_2, dpi=300)
    print(f"Figure saved: {fig_path_2}")
    return vsg

counter = 1
vsg = None
vsg_incre = None
offset_dir_global = None
vdc = vtg = b = None

plt.ion()  # turn on interactive mode

# Plot 1 : Ixx over Vsg
fig1, ax1 = plt.subplots()
ax1.set_xlabel("Vsg (V)")
ax1.set_ylabel("Ixx (nA)")
ax1.set_title('Ixx vs Vsg')

# Plot 2 : Vm over Vsg
fig2, ax2 = plt.subplots()
ax2.set_xlabel("Vsg (V)")
ax2.set_ylabel("Vm (muV)")
ax2.set_title('Vm vs Vsg')

try:
    while counter <= repeats:

        for b in B:

            print('B is set to: ',b,'T')
            #IPS_set_B(IPS,target_rate = B_rate, target_B = b) # ramp to desired field
            if len(B) > 1:
                print('Stabilising B...')
                time.sleep(10)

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

                    for vsg_offset in Vsg_offset_arr:

                        vsg_final = Vsg_sweep_assym(sweep = 'down', vsg_offset = vsg_offset, offset_dir = 'p')
                        vsg_final = Vsg_sweep_assym(sweep = 'up', vsg_offset = vsg_offset, offset_dir = 'p')
                        DAQsweep(Vsg_1_chan, vsg_final + vsg_offset, Vsg_start_down, 100)
                        DAQsweep(Vsg_2_chan, vsg_final, Vsg_start_down, 100)

                        #vsg_final = Vsg_sweep_assym(sweep = 'down', vsg_offset = vsg_offset, offset_dir = 'n')
                        #vsg_final = Vsg_sweep_assym(sweep = 'up', vsg_offset = vsg_offset, offset_dir = 'n')
                        #DAQsweep(Vsg_1_chan, vsg_final, Vsg_start_down, 100)
                        #DAQsweep(Vsg_2_chan, vsg_final + vsg_offset, Vsg_start_down, 100)

                DAQsweep(Vdc_chan, start = vdc, end = Vdc_start, rate = 100)

            DAQsweep(Vtg_chan, start = vtg, end = Vtg_start, rate = 100)

        #IPS_set_B(IPS,target_rate = B_rate,target_B = B_start)

        counter = counter + 1

except (KeyboardInterrupt, Exception) as stop:
    if offset_dir_global in ('p', 'P'):
        vsg_1_val, vsg_2_val = vsg_incre, vsg
    else:
        vsg_1_val, vsg_2_val = vsg, vsg_incre

    print(f"\nInterrupted at Vsg_1={vsg_1_val:.3f}V, Vsg_2={vsg_2_val:.3f}V, Vtg={vtg:.3f}V, Vdc={vdc:.3f}V, B={b:.3f}T, repeat={counter}")
    if not isinstance(stop, KeyboardInterrupt):
        print(f"  (stopped by {type(stop).__name__}: {stop})")
    answer = input("Zero all outputs? [Y/N]: ")
    if answer.strip().upper() == "Y":
        try:
            plt.ioff()
            fig1.savefig(fig_path_1, dpi=300)
            print(f"Figure saved: {fig_path_1}")
            fig2.savefig(fig_path_2, dpi=300)
            print(f"Figure saved: {fig_path_2}")
        except Exception as err:
            print(f"Could not save the figures after the stop: {err}")
        #IPS_set_B(IPS, target_rate=1, target_B=0)
        DAQsweep(Vdc_chan, start=vdc, end=0, rate=100)
        DAQsweep(Vtg_chan, start=vtg, end=0, rate=100)
        DAQsweep(Vsg_1_chan, start=vsg_1_val, end=0, rate=100)
        DAQsweep(Vsg_2_chan, start=vsg_2_val, end=0, rate=100)
    #IPS.close()
    lockin1.close()
    lockin2.close()
    sys.exit()

plt.ioff()
#IPS_set_B(IPS,target_rate = 1,target_B = 0)
DAQsweep(Vdc_chan, start = Vdc_start, end = 0, rate = 100)
DAQsweep(Vtg_chan, start = Vtg_start, end = 0, rate = 100)
DAQsweep(Vsg_1_chan, start = Vsg_start_down, end = 0, rate = 100)
DAQsweep(Vsg_2_chan, start = Vsg_start_down, end = 0, rate = 100)
#IPS.close()
lockin1.close()
lockin2.close()
