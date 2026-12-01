# Copy this file to config.py and fill in the values for your cryostats.
#
# config.py is git-ignored. It holds the network addresses of the instruments that are
# specific to this lab; GPIB, serial and NI DAQ addresses are local bus names and stay
# hardcoded in the templates.

BRIDGE = {
    'Triton_2': {
        'host': '<bridge host or IP>',
        'port': 0,
        'channel_sample': 0,
        'channel_magnet': 0,
    },
    'Triton_1': {
        'host': '<bridge host or IP>',
        'port': 0,
        'channel_sample': 0,
        'channel_magnet': 0,
    },
}

ITC = {
    'Optistat': {
        # USB (type B): the Oxford USB driver exposes the iTC as a COM port, e.g. ASRL6::INSTR.
        # Over Ethernet it would be 'TCPIP0::<ip>::7020::SOCKET' (the port is always 7020).
        'address': '<ASRL6::INSTR>',
    },
}
