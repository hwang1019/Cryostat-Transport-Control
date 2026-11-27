# Class for communicating with LakeShore 370 AC Resistance Bridge
# Many thanks to Dr Johnathan Gough for his contributions.

import importlib.util
import os
import socket
import time


# Host, port and channel of the bridge are site-specific and must not be published, so
# they live in config.py, which is git-ignored (see config.example.py).
CONFIG_NAME = 'config.py'
_BRIDGE = None


def _read_bridge_config():
    '''
    Read BRIDGE from config.py.

    config.py is looked for next to this module and one level up (the repository root), so
    the templates work both in place and from a copied run folder.

    Return:
        the BRIDGE dict defined in config.py.
    '''
    here = os.path.dirname(os.path.abspath(__file__))
    for folder in (here, os.path.dirname(here)):
        path = os.path.join(folder, CONFIG_NAME)
        if os.path.isfile(path):
            spec = importlib.util.spec_from_file_location('bridge_config', path)
            config = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(config)
            if not hasattr(config, 'BRIDGE'):
                raise SystemExit(f'{path} does not define BRIDGE.')
            return dict(config.BRIDGE)

    raise SystemExit(
        f'{CONFIG_NAME} not found. Copy config.example.py to {CONFIG_NAME} next to this '
        'module or in the repository root, and fill in the 370 AC bridge address.')


def load_bridge_config(cryostat):
    '''
    Return the 370 AC bridge address for a cryostat from config.py (git-ignored).

    Args:
        cryostat: key in config.py, e.g. 'Triton_2'.
    '''
    global _BRIDGE
    if _BRIDGE is None:
        _BRIDGE = _read_bridge_config()

    try:
        return dict(_BRIDGE[cryostat])
    except KeyError:
        raise SystemExit(
            f'config.py has no bridge entry for {cryostat!r}; it defines {sorted(_BRIDGE)}.')


class LakeShore: 
    def __init__(self, HOST, PORT, CHANNEL):
        
        """Connect to an lakshore 370 AC bridge and test connection

        Args:
            ip address(str)
            port(float)
            Channel (int)
        """
        self._lakeshore = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._lakeshore.connect((HOST, PORT))
        self.control = CHANNEL
        self.cryostat = None

    @classmethod
    def from_config(cls, cryostat, channel = 'sample'):
        '''
        Connect to the 370 AC bridge using the address for a cryostat from config.py.

        Args:
            cryostat: key in config.py, e.g. 'Triton_2'.
            channel: 'sample' for the sample thermometer, 'magnet' for the magnet one.
        '''
        bridge = load_bridge_config(cryostat)
        instance = cls(bridge['host'], bridge['port'], bridge[f'channel_{channel}'])
        instance.cryostat = cryostat
        return instance

    def test(self, BUFF = 50000) :
        
        """test connection to lakshore 370 AC bridge 

        """
        
        CMD = '*IDN?'
        self._lakeshore.send(("{}".format(CMD) + "\n").encode())
        
        msg = self._lakeshore.recv(BUFF)
        
        msg = str(msg)
        msg = msg[2:len(msg)-3]
        print(msg)
        
        
    def read_thermometer(self, channel = None, BUFF = 50000):
        
        """
        Read current temperature on a channel in Kelvin.

        The channel is part of each command, not of the connection, so one open connection
        can serve several channels:
            T_sample = lakeshore.read_thermometer()
            T_magnet = lakeshore.read_thermometer('magnet')

        Args:
            channel: channel to read, either a number or 'sample'/'magnet' to use the
                channel from this cryostat's entry in config.py; defaults to the channel
                this object was opened on.
        """     
        c = self.control if channel is None else channel
        if isinstance(c, str):
            if self.cryostat is None:
                raise ValueError('connect with LakeShore.from_config(cryostat) to use channel names')
            c = load_bridge_config(self.cryostat)[f'channel_{c}']
        CMD = f'READ:DEV:T{c}:TEMP:SIG:TEMP'
        self._lakeshore.send(("{}".format(CMD) + "\n").encode())
        msg = self._lakeshore.recv(BUFF)
        
        msg = str(msg)
        T = float(msg[msg.find('G:TEMP:') + len('G:TEMP:') : msg.find('K\n') - len('K\n') - 1])
        
        return T
            

    def read_heater_range(self, BUFF = 50000):
        
        """
        Read heater range (current supplied to heater) in Amp

        """     
        c = self.control
        CMD = f'READ:DEV:T{c}:TEMP:LOOP:RANGE'
        self._lakeshore.send(("{}".format(CMD) + "\n").encode())
        msg = self._lakeshore.recv(BUFF)
        
        msg = str(msg)
        I = float(msg[msg.find('RANGE:') + len('RANGE:') : msg.find('mA\n') - len('mA\n') - 1])
        
        return I


    def read_heater_setpoint(self, BUFF = 50000):
        
        """
        Read temperature setpoint on channel in Kelvin 

        """     
        c = self.control
        CMD = f'READ:DEV:T{c}:TEMP:LOOP:TSET'
        self._lakeshore.send(("{}".format(CMD) + "\n").encode())
        msg = self._lakeshore.recv(BUFF)
        
        msg = str(msg)
        T = float(msg[msg.find('TSET:') + len('TSET:') : msg.find('K\n') - len('K\n') - 1])
        
        return T
        
    def set_heater_setpoint(self,T, BUFF = 50000):
        
        """
        Set heater set point
        Args:
            T: Temperature set point (unit: K)

        """     
        c = self.control
        CMD = f'SET:DEV:T{c}:TEMP:LOOP:TSET:{T}'
        self._lakeshore.send(("{}".format(CMD) + "\n").encode())
        msg = self._lakeshore.recv(BUFF)
        
        msg = str(msg)

        
        return msg

    def set_heater_range(self,I, BUFF = 50000):
        
        """
        Set heater range (current supplied to the heater)
        Args:
            I: Heater current (unit: mA)  

        """     
        c = self.control
        CMD = f'SET:DEV:T{c}:TEMP:LOOP:RANGE:{I}'
        self._lakeshore.send(("{}".format(CMD) + "\n").encode())
        msg = self._lakeshore.recv(BUFF)
        
        msg = str(msg)

        
        return msg
    
    def set_temp(self,T_set,T_err = 0.005):
        '''
        Set heater temperature.

        Args:
            T_set: Temperature to reach (unit: K)
            T_err: Temperature tolerance (unit: K)
        '''

        if T_set > 1:
            answer = input('Warning: T_set > 1K. Proceed?')
            if answer.strip().upper() != "Y":
                T_set = 0

        self.set_heater_setpoint(T_set)

        heater_table = [
            (0.03,  0.0316),
            (0.1,   1),
            (0.3,   3.16),
            (1,     10),
        ]

        I = None
        for T_max, current in heater_table:
            if T_set <= T_max:
                I = current
                break
        
        if I == None:
            I = 10

        if T_set == 0:
            T_err = 0.02
            I = 0

        self.set_heater_range(I)

        while True:
            T_meas = self.read_thermometer()
            print(f'T = {T_meas}K')
            if abs(T_meas - T_set) <= T_err:
                break
            time.sleep(5)
        return

    def close(self) :
            
        """close connection to lakshore 370 AC bridge 

        """
        self._lakeshore.close() 
            
        

# Code for testing

# import matplotlib.pyplot as plt
# import time
# import datetime

# def time_now():
#     now = datetime.datetime.now()
#     t_str_hour = str(now)[11:13]
#     t_str_min = str(now)[14:16]
#     t_str_sec = str(now)[17:22]
#     return ((60*60*float(t_str_hour))+(60*float(t_str_min))+(float(t_str_sec)))/(60*60)

# lakeshore = LakeShore.from_config('Triton_2')  # host, port and channels from config.py
# lakeshore.test()

# print(lakeshore.read_thermometer())            # sample channel
# print(lakeshore.read_thermometer('magnet'))    # same connection, magnet channel

# lakeshore.set_temp(0)
# lakeshore.set_temp(0)
  
# lakeshore.close()

