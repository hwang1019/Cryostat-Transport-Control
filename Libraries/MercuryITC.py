# Code for Mercury ITC

UID_VTI = 'placeholder' 
UID_sample = 'placeholder' # use sample temp sensor & heater where possible

import re

import pyvisa
import time

from site_config import load as load_site_config

# The value in a reply is the field that follows the signal path, for example
#   STAT:DEV:HE4:TEMP:SIG:TEMP:40.1234K
# The UID can be any length (HE4, MB1.T1, T1...) and a reply may carry a unit and a
# ':VALID' suffix, so replies are split on the path rather than sliced at a fixed offset.
_VALUE = re.compile(r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?')


def _reply_value(reply, path):
    '''
    Return the numeric value that follows `path` in an iTC reply.

    Args:
        reply: the reply string, e.g. 'STAT:DEV:HE4:TEMP:SIG:TEMP:40.1234K'
        path: the command path before the value, e.g. ':TEMP:SIG:TEMP:'
    '''

    _, separator, tail = reply.partition(path)
    if not separator:
        raise IOError(f'iTC reply does not contain {path!r}: {reply!r}')

    match = _VALUE.match(tail.lstrip())
    if not match:
        raise IOError(f'iTC reply has no value after {path!r}: {reply!r}')

    return float(match.group(0))


def ITC_configure(address):
    '''
    Connect to ITC and create ITC instance.
    '''

    rm = pyvisa.ResourceManager()
    ITC_adddress = address
    ITC = rm.open_resource(ITC_adddress)
    ITC.read_termination = '\n'
    ITC.write_termination = '\n'
    print(ITC.query('*IDN?'))

    return ITC 


def ITC_from_config(cryostat):
    '''
    Connect to the iTC using the address for a cryostat from config.py (git-ignored).

    Args:
        cryostat: key in config.py, e.g. 'Optistat'.
    '''
    return ITC_configure(load_site_config('ITC', cryostat)['address'])


def ITC_read_temp(inst,UID):
    '''
    Read ITC temperature
    '''
    reply = inst.query('READ:DEV:{}:TEMP:SIG:TEMP'.format(UID))

    return _reply_value(reply, ':TEMP:SIG:TEMP:')

def ITC_set_temp(inst,UID,t_set):
    '''
    Set ITC temperature.
    '''
    reply = inst.query('SET:DEV:{}:TEMP:LOOP:TSET:{}'.format(UID,str(t_set)))
    if 'INVALID' in reply.upper():
        raise IOError(f'iTC rejected setpoint {t_set} for {UID!r}: {reply!r}')

    return

def ITC_read_set_temp(inst,UID):

    reply = inst.query('READ:DEV:{}:TEMP:LOOP:TSET'.format(UID))

    return _reply_value(reply, ':TSET:')
