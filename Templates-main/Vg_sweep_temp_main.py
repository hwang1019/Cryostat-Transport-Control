# This code is for measurements involving sweeping/stepping voltage output from NI DAQ 
# Preferbaly for split gate devices
# The cryostat has a severe sensor delay problem when PID loop is closed 
# and the automatic set_temp() function does not work well.
# Therefore temperature is changed and monitored manually.

import numpy as np
import time
import matplotlib.pyplot as plt
import os
import shutil
import datetime
from SR7265 import * 
from DAQ import * 
from MercuryIPS import *
from LakeShore import LakeShore

# Instrument addresses for this cryostat. The 370 AC bridge address is site-specific, so
# it lives in config.py (git-ignored); the addresses below are local bus names.
lockin1_address = 'lockin1 address'
IPS_address = 'IPS address'

# Initialise communication with the instruments
lockin1 = SR7265_config(lockin1_address) # Measure Vxx
IPS = IPS_config(IPS_address)
lakeshore = LakeShore.from_config() # 370 bridge: host, port and channel from config.py
lakeshore.test()
lakeshore.close()

# Defining the sensitivity of pre-amp
Sens1 = 1e-6 # when current pre-amp has a sensitivity of 1uA/V

# Setting up paths to data folder
date_str = datetime.datetime.now().strftime("%d%m%y")
time_str = datetime.datetime.now().strftime("%H%M%S")
date_str = 'fixed date string' # Using same date_str and time_str for data files' names when temp is changed manually
time_str = 'fixed time string'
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
Vsg_start_down = -1.2
Vsg_end_down = -1.9
Vsg_start_up = Vsg_end_down
Vsg_end_up = Vsg_start_down
Vsg_rate_down = 20 # V/hr
Vsg_rate_up = 20 # V/hr
Vsg_step = 1e-3 # V per measurement (target sampling step)
Vsg_chan = 650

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

Vtg_start = -1.825
Vtg_end = -2.025
Vtg_step = -0.025
Vtg = Vtg_start + np.arange(int(round((Vtg_end - Vtg_start) / Vtg_step)) + 1) * Vtg_step
Vtg_chan = 652
print('Vtg array is',Vtg)

Vdc_start = 0
Vdc_end = 0
Vdc_step = 0.025
Vdc = Vdc_start + np.arange(int(round((Vdc_end - Vdc_start) / Vdc_step)) + 1) * Vdc_step
Vdc_chan = 653
print('Vdc array is',Vdc)

B_start = 0
B_end = 0
B_step = 0.05
B = B_start + np.arange(int(round((B_end - B_start) / B_step)) + 1) * B_step
B_rate = 1
print('B array is',B)

T_start = 0
T_end = 1
T_step = 0.1
T = T_start + np.arange(int(round((T_end - T_start) / T_step)) + 1) * T_step
print('T array is',T)
temp = 0.1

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

# Initialise and zero all DAQ channels being used
#DAQsweep(Vsg_chan, start = -1.02, end = 0, rate = 100)
#DAQsweep(Vtg_chan, start = 0, end = 0, rate = 100)
#DAQsweep(Vdc_chan, start = 1.375, end = 0, rate = 100)
IPS_set_B(IPS,target_rate = B_rate, target_B = 0)
DAQset(Vsg_chan,0)
DAQset(Vtg_chan,0)
DAQset(Vdc_chan,0)

# Program paused for users to build their circuits
t = repeats * (len(Vsg_up) * Vsg_dwell_up + len(Vsg_down) * Vsg_dwell_down) * len(Vtg) * len(Vdc) * len(B) / 3600
t_sweep = repeats * (abs((np.max(Vtg) - np.min(Vtg)))/100 + abs((np.max(B)) - np.min(B))/1)
n_vsg = repeats * (len(Vsg_up) + len(Vsg_down)) * len(Vtg) * len(Vdc) * len(B)
print(f'Vsg: {n_vsg} points total ({repeats} repeat(s)), {t:.3f} h;  other ramps: {t_sweep:.3f} h')
print(f'This measurement takes about {(t + t_sweep):.3f} hours.')
answer = input("Continue? [Y/N]: ")

if answer.strip().upper() != "Y":
    print("Stopping script.")
    IPS.close()
    lockin1.close()
    raise SystemExit

print("Continuing...")

DAQsweep(Vsg_chan, start = 0, end = Vsg_start_down, rate = 100)
DAQsweep(Vtg_chan, start = 0, end = Vtg_start, rate = 100)
DAQsweep(Vdc_chan, start = 0, end = Vdc_start, rate = 100)
IPS_set_B(IPS,target_rate = B_rate, target_B = B_start)
time.sleep(10)

def Vsg_sweep(sweep, ar = False):
        
    '''
    Measuring current through the device while sweeping the split gate voltage. 
    Plot the graph and save the data.

    Args:
        sweep: upsweep or downsweep; type:string
        ar: turn autorange on or off; type: Boolean
    '''

    global vsg

    txt_filename = f"Vsg_sweep_{date_str}_{time_str}_{sweep}_Vtg={vtg:.3f}V_Vdc={vdc:.3f}mV_B={b:.3f}T_T={temp:.3f}K_{counter}.txt"
    txt_path = os.path.join(data_folder, txt_filename)

    # New line per vtg
    if sweep == 'up':
        line1, = ax1.plot([], [], 'o', c='r', markersize=3, ls='')
    if sweep == 'down':
        line1, = ax1.plot([], [], 'o', c='b', markersize=3, ls='')

    # Initialise data to be recorded
    Vsg_data = []
    Ixx_data = []
    Temp_data = []
    Phase1_data = []

    dwell = Vsg_dwell[sweep]
    sweep_start = time.perf_counter()
    last_plot = -1e9
    plot_period = 1.0

    for vsg in Vsg_map[sweep]:

        t0 = time.perf_counter()

        DAQset(channel = Vsg_chan, voltage = vsg)
    
        if ar:
            if len(Vsg_data) % 20 == 0:
                curr_sens_1, target_sens_1, mr1 = SR7265_manualrange(lockin1)
                if mr1 == True:
                    time.sleep(10 * SR7265_meas_TC(lockin1))
                    print(f'Current lockin_1 sensitivity was {curr_sens_1} and is now set to {target_sens_1}.')

        time.sleep(Vsg_settle[sweep])  # let the lock-in settle before reading

        Ixx_meas = SR7265_meas_X(lockin1) * Sens1

        # Ensure depletion (toggle `depletion` at the top), but only at the sweep
        # turnaround: the last point of Vsg_down or the first point of Vsg_up.
        is_endpoint = (sweep == 'down' and vsg == Vsg_map['down'][-1]) or (sweep == 'up' and vsg == Vsg_map['up'][0])
        if depletion and is_endpoint and 0 < Ixx_meas / Vsd < 3e-6:
            vsg = vsg - 0.1
            DAQset(channel = Vsg_chan, voltage = vsg)
            time.sleep(Vsg_settle[sweep])  # let the lock-in settle before re-reading
            Ixx_meas = SR7265_meas_X(lockin1) * Sens1
            Vsg_meas = vsg
        else:
            Vsg_meas = vsg

        Phase1_meas = SR7265_meas_Phase(lockin1)

        lakeshore = LakeShore.from_config()
        T_samp_meas = lakeshore.read_thermometer()
        lakeshore.close()

        Ixx_data.append(Ixx_meas * 1e+9) # Convert to nA
        Phase1_data.append(Phase1_meas)
        Temp_data.append(T_samp_meas)
        Vsg_data.append(Vsg_meas)

        # Refresh the live plot only occasionally: redrawing every accumulated curve is
        # expensive and grows with each new sweep, so refreshing every point would drag the
        # achieved sweep rate down. The .txt file still records every point.
        now = time.perf_counter()
        if now - last_plot >= plot_period or len(Vsg_data) == len(Vsg_map[sweep]):
            line1.set_data(Vsg_data, Ixx_data)
            ax1.relim()
            ax1.autoscale_view()  # auto-adjust axes
            t_plot = time.perf_counter()
            fig1.canvas.draw()
            fig1.canvas.flush_events()
            plt.pause(0.01)  # GUI events + Ctrl+C only; sweep rate is set by the pacing below
            draw_cost = time.perf_counter() - t_plot
            plot_period = max(1.0, 12 * draw_cost) # spend at most ~8% of the time drawing
            last_plot = time.perf_counter()

        with open(txt_path, mode='w') as file:

            file.write(f"# Measurement taken on {date_str} at {time_str}\n")
            file.write(f"# Columns: Vsg (V), Ixx (nA), Phase1 (degree), Temperature (K) \n")
            file.write(f"{'Vsg (V)':>15} {'Ixx (nA)':>15} {'Phase1 (degree)':>15} {'Temperature (K)':>15}\n")

            # Data rows
            for i in range(len(Vsg_data)):
                file.write(f"{Vsg_data[i]:15.6f} {Ixx_data[i]:15.8f} {Phase1_data[i]:15.6f} {Temp_data[i]:15.6f}\n")

        # Pace this point to the requested dwell so the sweep rate is honoured even when
        # the fixed work above finishes early (and reported below when it cannot keep up).
        elapsed = time.perf_counter() - t0
        if elapsed < dwell:
            time.sleep(dwell - elapsed)

    sweep_elapsed = time.perf_counter() - sweep_start
    achieved_rate = abs(Vsg_map[sweep][-1] - Vsg_map[sweep][0]) / sweep_elapsed * 3600
    print(f"Average Vsg rate ({sweep}): {achieved_rate:.2f} V/hr (requested {Vsg_rate[sweep]:.2f} V/hr)")

    fig1.canvas.draw()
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

        for b in B:

            print('B is set to: ',b,'T')
            IPS_set_B(IPS,target_rate = B_rate, target_B = b) # ramp to desired field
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

                    vsg_final = Vsg_sweep(sweep = 'down')
                    vsg_final = Vsg_sweep(sweep = 'up')

                DAQsweep(Vdc_chan, start = vdc, end = Vdc_start, rate = 100)

            DAQsweep(Vtg_chan, start = vtg, end = Vtg_start, rate = 100)

        IPS_set_B(IPS,target_rate = B_rate,target_B = B_start)

        counter = counter + 1

except (KeyboardInterrupt, Exception) as stop:
    print(f"\nInterrupted at Vsg={vsg:.3f}V, Vtg={vtg:.3f}V, Vdc={vdc:.3f}V, B={b:.3f}T, repeat={counter}")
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
        IPS_set_B(IPS, target_rate=1, target_B=0)
        DAQsweep(Vdc_chan, start=vdc, end=0, rate=100)
        DAQsweep(Vtg_chan, start=vtg, end=0, rate=100)
        DAQsweep(Vsg_chan, start=vsg, end=0, rate=100)
    IPS.close()
    lockin1.close()
    raise SystemExit 

plt.ioff()
IPS_set_B(IPS,target_rate = 1,target_B = 0)
DAQsweep(Vdc_chan, start = Vdc_start, end = 0, rate = 100)
DAQsweep(Vtg_chan, start = Vtg_start, end = 0, rate = 100)
DAQsweep(Vsg_chan, start = vsg_final, end = 0, rate = 100)
IPS.close()
lockin1.close()
