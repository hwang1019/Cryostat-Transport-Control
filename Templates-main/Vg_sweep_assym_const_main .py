# This code is for measurements involving sweeping/stepping voltage output from NI DAQ 
# Preferbaly for split gate devices
# For assymetrical split gate sweeping where the offset voltage remains constant during each sweep

import numpy as np
import time
import matplotlib.pyplot as plt
import os
import shutil
import datetime
import sys
from SR7265 import * 
from DAQ import * 
from MercuryIPS import *
from LakeShore import LakeShore

# Replace placeholders with actual instrument address
lockin1_address = 'lockin1_address'
IPS_address = 'IPS_address'
Host = 'IP'
Port = 00000
Channel = 0

# Initialise communication with the instruments
lockin1 = SR7265_config(lockin1_address) # Measure Vxx
IPS = IPS_config(IPS_address)
lakeshore = LakeShore(Host, Port, Channel)
lakeshore.test()
lakeshore.close()

# Defining the sensitivity of pre-amp
Sens1 = 1e-6 # when current pre-amp has a sensitivity of 1uA/V

# Setting up paths to data folder
date_str = datetime.datetime.now().strftime("%d%m%y")
date_str = '050726'
time_str = datetime.datetime.now().strftime("%H%M%S")
time_str = '150614'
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

Vsg_start_down = -2 # V
Vsg_end_down = -2.6 # V
Vsg_start_up = Vsg_end_down
Vsg_end_up = Vsg_start_down
Vsg_rate_down = 20 # V/hr
Vsg_rate_up = 20 # V/hr
points_down = int(round(abs(Vsg_end_down - Vsg_start_down)/(Vsg_rate_down/3600)) + 1)
points_up = int(round(abs(Vsg_end_up - Vsg_start_up)/(Vsg_rate_up/3600)) + 1)
Vsg_down = np.linspace(Vsg_start_down, Vsg_end_down, points_down)
Vsg_up = np.linspace(Vsg_start_up, Vsg_end_up, points_up)
Vsg_map = {
            "up": Vsg_up,
            "down": Vsg_down,
        }
Vsg_1_chan = 650
Vsg_2_chan = 654 

Vsg_offset_start = -0.025
Vsg_offset_end = -0.775
Vsg_offset_step = -0.025
Vsg_offset_arr = Vsg_offset_start + np.arange(int(round((Vsg_offset_end - Vsg_offset_start) / Vsg_offset_step)) + 1) * Vsg_offset_step

Vtg_start = -1.900
Vtg_end = -2.000
Vtg_step = -0.025
Vtg = Vtg_start + np.arange(int(round((Vtg_end - Vtg_start) / Vtg_step)) + 1) * Vtg_step
Vtg_chan = 652

Vdc_start = 0
Vdc_end = 0
Vdc_step = 0.025
Vdc = Vdc_start + np.arange(int(round((Vdc_end - Vdc_start) / Vdc_step)) + 1) * Vdc_step
Vdc_chan = 653

B_start = 0
B_end = 0
B_step = 0.05
B = B_start + np.arange(int(round((B_end - B_start) / B_step)) + 1) * B_step
B_rate = 1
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
IPS_set_B(IPS,target_rate = B_rate, target_B = 0)
DAQset(Vsg_1_chan,0)
DAQset(Vsg_2_chan,0)
DAQset(Vtg_chan,0)
DAQset(Vdc_chan,0)

# Program paused for users to build their circuits
t = (abs(Vsg_start_down - Vsg_end_down)/Vsg_rate_down + abs(Vsg_start_up - Vsg_end_up)/Vsg_rate_up) * len(Vtg) * len(Vdc) * len(B) * len(Vsg_offset_arr)
t_sweep = abs((np.max(Vtg) - np.min(Vtg)))/100 + abs((np.max(B)) - np.min(B))/1 + abs(np.max(Vsg_offset_arr) - np.min(Vsg_offset_arr))/100
print(f'This measurement takes about {(t + t_sweep):.3f} hours.')
answer = input("Continue? [Y/N]: ")

if answer.strip().upper() != "Y":
    print("Stopping script.")
    IPS.close()
    lockin1.close()
    sys.exit()

print("Continuing...")

DAQsweep(Vsg_1_chan, start = 0, end = Vsg_start_down, rate = 100)
DAQsweep(Vsg_2_chan, start = 0, end = Vsg_start_down, rate = 100)
DAQsweep(Vtg_chan, start = 0, end = Vtg_start, rate = 100)
DAQsweep(Vdc_chan, start = 0, end = Vdc_start, rate = 100)
IPS_set_B(IPS,target_rate = B_rate, target_B = B_start)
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
        txt_filename = f"Vsg_sweep_{date_str}_{time_str}_{sweep}_Vtg={vtg:.3f}V_Vdc={vdc:.3f}V_B={b:.3f}T_Voff={vsg_offset:.3f}V_pos_{counter}.txt"
    else:
        txt_filename = f"Vsg_sweep_{date_str}_{time_str}_{sweep}_Vtg={vtg:.3f}V_Vdc={vdc:.3f}V_B={b:.3f}T_Voff={vsg_offset:.3f}V_neg_{counter}.txt"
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

    if offset_dir in ('p', 'P'):
        DAQsweep(Vsg_1_chan, Vsg_map[sweep][0], Vsg_map[sweep][0] + vsg_offset, 100)
    else:
        DAQsweep(Vsg_2_chan, Vsg_map[sweep][0], Vsg_map[sweep][0] + vsg_offset, 100)

    for vsg in Vsg_map[sweep]:

        vsg_incre = vsg + vsg_offset
        if offset_dir in ('p', 'P'):
            DAQset(channel = Vsg_1_chan, voltage = vsg_incre)
            DAQset(channel = Vsg_2_chan, voltage = vsg)
        else:
            DAQset(channel = Vsg_1_chan, voltage = vsg)
            DAQset(channel = Vsg_2_chan, voltage = vsg_incre)

        if ar:
            if len(Vsg_data) % 20 == 0:
                curr_sens_1, target_sens_1, mr1 = SR7265_manualrange(lockin1)
                if mr1 == True:
                    time.sleep(10 * SR7265_meas_TC(lockin1))
                    print(f'Current lockin_1 sensitivity was {curr_sens_1} and is now set to {target_sens_1}.')

        # Ensure depletion
        Ixx_meas = SR7265_meas_X(lockin1) * Sens1
        is_endpoint = (sweep == 'down' and vsg == Vsg_map['down'][-1]) or (sweep == 'up' and vsg == Vsg_map['up'][0])
        if Ixx_meas / Vsd < 2e-6 and Ixx_meas / Vsd > 0 and is_endpoint:
            vsg = vsg - 0.1
            vsg_incre = vsg + vsg_offset
            if offset_dir in ('p', 'P'):
                DAQset(channel = Vsg_1_chan, voltage = vsg_incre)
                DAQset(channel = Vsg_2_chan, voltage = vsg)
            else:
                DAQset(channel = Vsg_1_chan, voltage = vsg)
                DAQset(channel = Vsg_2_chan, voltage = vsg_incre)
            Ixx_meas = SR7265_meas_X(lockin1) * Sens1
            Vsg_meas = vsg
        else:
            Vsg_meas = vsg

        Phase1_meas = SR7265_meas_Phase(lockin1)
        lakeshore = LakeShore(Host, Port, Channel)
        T_samp_meas = lakeshore.read_thermometer()
        lakeshore.close()

        Ixx_data.append(Ixx_meas * 1e+6)
        Phase1_data.append(Phase1_meas)
        Temp_data.append(T_samp_meas)
        Vsg_data.append(Vsg_meas)

        line1.set_data(Vsg_data, Ixx_data)
        ax1.relim()
        ax1.autoscale_view()  # auto-adjust axes  
        fig1.canvas.draw()
        fig1.canvas.flush_events()       

        plt.pause(1)  # process GUI events + delay; handles Ctrl+C properly on Windows

        with open(txt_path, mode='w') as file:

            file.write(f"# Measurement taken on {date_str} at {time_str}\n")
            file.write(f"# Columns: Vsg (V), Ixx (uA), Phase1 (degree), Temperature (K) \n")
            file.write(f"{'Vsg (V)':>15} {'Ixx (uA)':>15} {'Phase1 (degree)':>15} {'Temperature (K)':>15}\n")

            # Data rows
            for i in range(len(Vsg_data)):
                file.write(f"{Vsg_data[i]:15.6f} {Ixx_data[i]:15.8f} {Phase1_data[i]:15.6f} {Temp_data[i]:15.6f}\n")

    fig1.canvas.draw()
    fig1.savefig(fig_path_1, dpi=300)
    print(f"Figure saved: {fig_path_1}")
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
ax1.set_ylabel("Ixx (uA)")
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

                    for vsg_offset in Vsg_offset_arr:

                        # vsg_final = Vsg_sweep_assym(sweep = 'down', vsg_offset = vsg_offset, offset_dir = 'p')
                        # vsg_final = Vsg_sweep_assym(sweep = 'up', vsg_offset = vsg_offset, offset_dir = 'p')
                        # DAQsweep(Vsg_1_chan, vsg_final + vsg_offset, Vsg_start_down, 100)
                        # DAQsweep(Vsg_2_chan, vsg_final, Vsg_start_down, 100)

                        vsg_final = Vsg_sweep_assym(sweep = 'down', vsg_offset = vsg_offset, offset_dir = 'n')
                        vsg_final = Vsg_sweep_assym(sweep = 'up', vsg_offset = vsg_offset, offset_dir = 'n')
                        DAQsweep(Vsg_1_chan, vsg_final, Vsg_start_down, 100)
                        DAQsweep(Vsg_2_chan, vsg_final + vsg_offset, Vsg_start_down, 100)

                DAQsweep(Vdc_chan, start = vdc, end = Vdc_start, rate = 100)

            DAQsweep(Vtg_chan, start = vtg, end = Vtg_start, rate = 100)

        IPS_set_B(IPS,target_rate = B_rate,target_B = B_start)

        counter = counter + 1

except KeyboardInterrupt:
    if offset_dir_global in ('p', 'P'):
        vsg_1_val, vsg_2_val = vsg_incre, vsg
    else:
        vsg_1_val, vsg_2_val = vsg, vsg_incre

    print(f"\nInterrupted at Vsg_1={vsg_1_val:.3f}V, Vsg_2={vsg_2_val:.3f}V, Vtg={vtg:.3f}V, Vdc={vdc:.3f}V, B={b:.3f}T, repeat={counter}")
    answer = input("Zero all outputs? [Y/N]: ")
    if answer.strip().upper() == "Y":
        plt.ioff()
        fig1.savefig(fig_path_1, dpi=300)
        print(f"Figure saved: {fig_path_1}")
        IPS_set_B(IPS, target_rate=1, target_B=0)
        DAQsweep(Vdc_chan, start=vdc, end=0, rate=100)
        DAQsweep(Vtg_chan, start=vtg, end=0, rate=100)
        DAQsweep(Vsg_1_chan, start=vsg_1_val, end=0, rate=100)
        DAQsweep(Vsg_2_chan, start=vsg_2_val, end=0, rate=100)
    IPS.close()
    lockin1.close()
    sys.exit() 

plt.ioff()
IPS_set_B(IPS,target_rate = 1,target_B = 0)
DAQsweep(Vdc_chan, start = Vdc_start, end = 0, rate = 100)
DAQsweep(Vtg_chan, start = Vtg_start, end = 0, rate = 100)
DAQsweep(Vsg_1_chan, start = Vsg_start_down, end = 0, rate = 100)
DAQsweep(Vsg_2_chan, start = Vsg_start_down, end = 0, rate = 100)
IPS.close()
lockin1.close()
