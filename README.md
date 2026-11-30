# Cryostat Transport Control

## Description
Developed as part of PhD research to automate cryostat transport measurements.

Includes instrument control, data acquisition, and automation logic.

## Overview
This repo contains Python code for controlling and automating transport measurements in cryostats using PYVISA.

## Features
- Instrument communication
- Voltage/current measurement
- Temperature measurement/control
- Magnetic field measurement/control with quench prevention
- DAQ control
- Live data visualisation

## Requirements
- Python 3 and above
- pyvisa
- matplotlib
- nidaqmx

## Setup
1. Install dependencies:
   pip install -r requirements.txt
2. Copy `config.example.py` to `config.py` and fill in the site-specific addresses for each
   cryostat (the 370 AC bridge and the Mercury iTC). `config.py` is git-ignored: it holds
   the only site-specific addresses in the project, so it must not be committed.
3. Pick libraries from the Libraries folder as needed (i.e. instruments involved).
4. Pick a template main script from the Templates-main folder for your cryostat:
   - `Triton_1`: IPS120 magnet PSU (`IPS120.py`)
   - `Triton_2`: Mercury iPS magnet PSU (`MercuryIPS.py`)
   - `Optistat`: SR830 lock-in (`SR830.py`) and Mercury iTC (`MercuryITC.py`), no magnet

   Each template names its cryostat in `CRYOSTAT`, which selects the matching entry of
   `config.py`.
5. Run the template in place. Each template puts the repository's `Libraries` folder on the
   import path relative to its own location, so nothing has to be copied. If you take a
   script out of the repository, copy the libraries it imports next to it.
6. Modify the main script as needed and update the instrument addresses. GPIB, serial and
   DAQ channels are local bus names, so they stay in the script.

## Usage
python template_main.py

## Notes
This project requires a VISA backend (e.g. NI-MAX) installed on the system.

