# Copy this file to config.py and fill in the values for your cryostat.
#
# config.py is git-ignored. The host, port and channels of the LakeShore 370 AC bridge are
# the only site-sensitive addresses in this repository; every other address (GPIB, serial,
# NI DAQ channel) is a local bus name and stays hardcoded in the templates.

BRIDGE = {
    'host': '<bridge host or IP>',
    'port': 0,
    'channel_sample': 0,
    'channel_magnet': 0,
}
