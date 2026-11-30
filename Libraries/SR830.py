# Code for Stanford SR830 DSP Lock-in Amplifier
import pyvisa
import numpy as np
import time

# SENS? returns an index 0-26, not a voltage; these are the corresponding full scale
# sensitivities in Vrms (manual section 5-6).
SENS = [
    2e-9, 5e-9, 10e-9, 20e-9, 50e-9, 100e-9, 200e-9, 500e-9,
    1e-6, 2e-6, 5e-6, 10e-6, 20e-6, 50e-6, 100e-6, 200e-6, 500e-6,
    1e-3, 2e-3, 5e-3, 10e-3, 20e-3, 50e-3, 100e-3, 200e-3, 500e-3,
    1.0,
]

# OFLT? returns an index 0-19; these are the corresponding time constants in seconds
# (manual section 5-6). Index 10 is 1 s.
TC = [
    10e-6, 30e-6, 100e-6, 300e-6,
    1e-3, 3e-3, 10e-3, 30e-3,
    100e-3, 300e-3,
    1.0, 3.0, 10.0, 30.0, 100.0, 300.0,
    1e3, 3e3, 10e3, 30e3,
]

def SR830_config(address):
    '''
    Creat the SR830 instance and check connection.
    '''
    rm = pyvisa.ResourceManager()
    #print(rm.list_resources())

    SR830_address = address
    SR830 = rm.open_resource(SR830_address, timeout = 1e3)
    SR830.read_termination = '\n'
    SR830.write_termination = '\n'
    SR830.write('OUTX 1')# set output to GPIB (i = 1)
    SR830.write('OVRM 0')# lock out local panels
    SR830.write('ARSV')# turn on auto-reserve function (can manually set it to low-noise)
    #SR830.write('FREQ 33.3333')

    print(SR830.query('*IDN?'))
    print('Reference frequency is {}'.format(SR830.query('FREQ?')))

    return SR830

def SR830_meas_TC(inst):
    '''
    Return the time constant of the lock-in in seconds.

    OFLT? returns an index rather than a time, so the index is looked up in the table above.
    '''
    return TC[int(float(inst.query('OFLT?')))]

def SR830_ramp_osc(inst,v_osc):
    '''
    Ramp the oscillator output voltage to desired value.
    '''
    v_curr = float(inst.query('SLVL?'))
    v_set = np.linspace(v_curr,v_osc,100)
    for v in v_set:
        inst.write('SLVL {}'.format(v))
        time.sleep(1)

    return

def SR830_meas(inst,quan):
    '''
    Measure output of the amplifier.
    '''
    sens = SENS[int(float(inst.query('SENS?')))]

    # autorange
    R = float(inst.query('OUTP? 3'))
    if R > 0.9 * sens or R < 0.3 * sens:
        inst.write('AGAN')
        time.sleep(5)

    X = inst.query('OUTP? 1')
    Y = inst.query('OUTP? 2')
    R = inst.query('OUTP? 3')
    phase = inst.query('OUTP? 4')

    if quan == 'X':
        return float(X)
    elif quan == 'Y':
        return float(Y)
    elif quan == 'R':
        return float(R)
    elif quan == 'phase':
        return float(phase)
    else:
        print('Invalid quantity.')
        return 

def SR830_close(inst):

    inst.close()

    return
