# Loader for config.py, the git-ignored file that holds site-specific instrument addresses.

import importlib.util
import os

CONFIG_NAME = 'config.py'
_CONFIG = None


def _read_config():
    '''
    Import config.py from next to this module or one level up (the repository root).

    Both locations are tried so the templates work in place and from a copied run folder.

    Return:
        the config.py module.
    '''
    here = os.path.dirname(os.path.abspath(__file__))
    for folder in (here, os.path.dirname(here)):
        path = os.path.join(folder, CONFIG_NAME)
        if os.path.isfile(path):
            spec = importlib.util.spec_from_file_location('site_settings', path)
            config = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(config)
            return config

    raise SystemExit(
        f'{CONFIG_NAME} not found. Copy config.example.py to {CONFIG_NAME} next to this '
        'module or in the repository root, and fill in the instrument addresses.')


def load(section, cryostat):
    '''
    Return one instrument's settings from config.py.

    Args:
        section: top-level dict in config.py, e.g. 'BRIDGE' or 'ITC'.
        cryostat: key inside that dict, e.g. 'Triton_2'.

    Return:
        a copy of the settings dict.
    '''
    global _CONFIG
    if _CONFIG is None:
        _CONFIG = _read_config()

    try:
        table = getattr(_CONFIG, section)
    except AttributeError:
        raise SystemExit(f'{CONFIG_NAME} does not define {section}.') from None

    try:
        return dict(table[cryostat])
    except KeyError:
        raise SystemExit(
            f'{CONFIG_NAME} has no {section} entry for {cryostat!r}; '
            f'it defines {sorted(table)}.') from None
