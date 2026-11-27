# Copy this file to config.py and fill in the values for your cryostats.
#
# config.py is git-ignored. Only the host, port and channels of the LakeShore 370 AC bridge
# live here; every other address (GPIB, serial, NI DAQ channel) is a local bus name and
# stays hardcoded in the templates.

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
