# Code for the Oxford Instruments IPS120-10 magnet power supply.
#
# The IPS120 is an older single-box supply than the Mercury iPS: it uses a single-letter
# command language over RS232 (9600 baud, 8 data bits, 2 stop bits) or GPIB, and answers
# every command except Q with a <CR>-terminated reply. Control commands are only obeyed
# in REMOTE mode, so IPS120_config() takes the unit out of LOCAL on connection.
#
# The functions carry the model prefix (IPS120_*) rather than the generic IPS_* used by
# MercuryIPS.py, so the two drivers can be imported into the same script without one
# silently shadowing the other. They are also not interchangeable: this supply has to be
# in REMOTE mode, its switch heater is tied to the persistent mode of the magnet, and
# IPS120_config() takes an optional ISOBUS address. A template moving to this supply
# therefore changes its import and its call sites, not just the import:
#     from IPS120 import *
#     IPS = IPS120_config(IPS_address)

import time

import pyvisa
from pyvisa.resources import SerialInstrument

# Delay after switching the superconducting switch heater, so the switch has time to
# change state before the current is changed (manual section 8.2).
HEATER_ON_DELAY = 60
HEATER_OFF_DELAY = 20


def IPS120_config(address, isobus = None):

    '''
    Set up communication with the IPS120 and return the object for further communication.

    The unit is put into REMOTE so that control commands are obeyed, and its front panel
    is put into tesla mode so that the display matches the units used here.

    Input parameter(s):
    address: address of the IPS120, e.g. 'ASRL10::INSTR' or 'GPIB0::25::INSTR'.
    isobus: ISOBUS address of the unit (1-9) when several instruments share one serial
        line, otherwise None.
    '''

    rm = pyvisa.ResourceManager()
    IPS = rm.open_resource(address)

    IPS.read_termination = '\r'
    IPS.write_termination = '\r'
    IPS.timeout = 5000

    if isinstance(IPS, SerialInstrument):
        IPS.baud_rate = 9600
        IPS.data_bits = 8
        IPS.parity = pyvisa.constants.Parity.none
        IPS.stop_bits = pyvisa.constants.StopBits.two

    # Commands are prefixed with '@n' when the unit is addressed on ISOBUS.
    IPS.isobus_prefix = '' if isobus is None else f'@{isobus}'

    # Make sure the computer always 'reads' something in the IPS buffer.
    try:
        while IPS.bytes_in_buffer > 0:
            IPS.read()
    except Exception:
        pass

    # Q never replies, and it clears the input buffer. It puts the unit back onto the
    # default protocol (a <CR> after every reply, no <LF>) in case a previous session
    # left it in Q2/Q6 mode.
    IPS.write(IPS.isobus_prefix + 'Q0')
    time.sleep(0.1)

    print(IPS.query(IPS.isobus_prefix + 'V'))
    time.sleep(1)

    # C3 = REMOTE and front panel unlocked: control commands are obeyed, but LOC/REM still
    # works so an operator can take the supply back if a run goes wrong. Use C1 instead to
    # lock the front panel completely while a program is in charge.
    _command(IPS, 'C3')
    _command(IPS, 'M9')  # display tesla, so the panel matches this module
    time.sleep(0.2)

    return IPS


def _command(inst, command):

    '''
    Send one command and return its reply.

    Every command except Q is answered, so the reply must be read before the next command
    is sent or the replies drift out of step with the commands. A reply beginning with '?'
    means the unit rejected the command, usually because it is in LOCAL control.
    '''

    prefix = getattr(inst, 'isobus_prefix', '')
    reply = inst.query(prefix + command).strip()

    if reply.startswith('?'):
        raise IOError(f'IPS120 rejected {command!r}: {reply!r}')

    return reply


def _number(reply):

    '''
    Parse the number out of a monitor reply such as 'R+1.2345'.
    '''

    text = reply.strip()
    if text.startswith('R'):
        text = text[1:]

    try:
        return float(text)
    except ValueError:
        raise IOError(f'Unexpected IPS120 reply: {reply!r}') from None


def IPS120_meas_B(inst, disp = True):

    '''
    Measure the magnetic field and return it.

    Args:
        inst: object corresponds to the magnet
        disp: print the magnetic field or not (print by default)
    '''

    B = _number(_command(inst, 'R7'))  # R7 is the demand (output) field in tesla

    if disp:
        print(f'B = {B:.5f} T')

    return B


def IPS120_to_zero(inst, rate):

    '''
    Sweep the field to zero (equivalent to pressing 'GOTO ZERO' on the psu panel).
    Avoid using this function if possible.

    Args:
        inst: object corresponds to the magnet
        rate: sweep rate of the magnetic field (unit: T/h)
    '''

    IPS120_set_rate(inst, rate)
    _command(inst, 'A2')
    print('Magnet is set to go zero.')

    return


def IPS120_hold(inst):

    '''
    Put the magnet on hold. This is equivalent to pressing the 'HOLD' button, which also
    clears the quench and over-heat faults.

    Args:
        inst: object corresponds to the magnet
    '''

    _command(inst, 'A0')
    time.sleep(1)

    return


def IPS120_to_set(inst):

    '''
    Ask the magnet to go to the setpoint. This is equivalent to pressing the 'GOTO SET'
    button.

    Args:
        inst: object corresponds to the magnet
    '''

    _command(inst, 'A1')

    return


def IPS120_set_rate(inst, target_rate):

    '''
    Set the sweep rate for magnetic field.

    Args:
        inst: object corresponding to the magnet
        target_rate: field sweep rate in T/hr
    '''

    _command(inst, f'T{target_rate / 60:.5f}')  # the IPS120 takes T/min

    return


def IPS120_set_B(inst, target_rate, target_B, target_rate_slow = 0.2, B_crit = 10):

    '''
    Set magnet to a field. Useful for field initialisation.

    inst: instrument
    target_rate: sweep rate in T/hr
    target_B: field to sweep to in T
    target_rate_slow: the slower sweep rate when field goes beyond a critical value
    B_crit: Critical field value beyond which the sweep rate slows down to prevent magnet
        quench
    '''

    time.sleep(0.5)
    slow_rate = False

    curr_B = IPS120_meas_B(inst, disp = False)
    t = abs(target_B - curr_B) / target_rate
    print(f'It takes about {t} hours to reach {target_B} T.')

    IPS120_set_rate(inst, target_rate)
    _command(inst, f'J{target_B:.4f}')  # set point field in tesla
    _command(inst, 'A1')  # go to set point

    while True:
        time.sleep(1)
        B = IPS120_meas_B(inst, disp = False)
        print(f'B = {B:.5f} T')

        # Slow down sweep rate when field goes beyond the critical field value
        if abs(B) > B_crit and slow_rate == False:
            IPS120_hold(inst)
            IPS120_set_rate(inst, target_rate = target_rate_slow)
            IPS120_to_set(inst)
            slow_rate = True
            print(f'Rate has slowed down to {target_rate_slow}.')
        elif abs(B) < B_crit and slow_rate == True:
            IPS120_hold(inst)
            IPS120_set_rate(inst, target_rate = target_rate)
            IPS120_to_set(inst)
            slow_rate = False
            print(f'Rate has increased to {target_rate}.')

        if abs(B - target_B) <= 0.001:
            break

    IPS120_hold(inst)
    print(f'Magnetic field is now {B} T.')
    time.sleep(1)

    return


def IPS120_sweep_B(inst, target_rate, target_B):

    '''
    Sweep the magnetic field. Useful when doing measurements while sweeping the field.

    inst: instrument
    target_rate: sweep rate in T/hr
    target_B: field to sweep to in T
    '''

    time.sleep(0.5)
    curr_B = IPS120_meas_B(inst)
    t = abs(target_B - curr_B) / target_rate
    print(f'It takes about {t} hours to reach {target_B} T.')

    IPS120_set_rate(inst, target_rate)
    _command(inst, f'J{target_B:.4f}')
    _command(inst, 'A1')

    time.sleep(1)

    return


def IPS120_heater_ON(inst):

    '''
    Turn on the switch heater remotely (the 'HEATER' button). H1 only opens the switch if
    the power supply current matches the current in the magnet; use H2 to force it.

    Args:
        inst: object corresponding to the magnet
    '''

    _command(inst, 'H1')
    print('Switch heater is turned ON. Stabilising ...')

    time.sleep(HEATER_ON_DELAY)
    print('Switch heater is turned on and stabilised.')

    return


def IPS120_heater_OFF(inst):

    '''
    Turn off the switch heater, closing the superconducting switch.

    Args:
        inst: object corresponding to the magnet
    '''

    _command(inst, 'H0')
    print('Switch heater is turned OFF.')

    time.sleep(HEATER_OFF_DELAY)

    return


# The following code is for quick testing. Remember to comment them out before running the main.py
'''
# Code for testing

IPS_address = 'ASRL10::INSTR'
IPS = IPS120_config(IPS_address)

print(IPS120_meas_B(IPS))
IPS120_hold(IPS)
IPS120_set_B(IPS, target_rate = 1, target_B = 1)
IPS120_meas_B(IPS)
IPS120_to_zero(IPS, rate = 1)

IPS.close()
'''
