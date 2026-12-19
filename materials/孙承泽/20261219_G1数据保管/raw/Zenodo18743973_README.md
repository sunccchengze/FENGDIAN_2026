# Wind Tunnel Double-Wake Dataset with Multi-Probe Flow Measurements (NetCDF Collection)

## Overview
This repository contains a collection of NetCDF4 files acquired during controlled wind tunnel experiments focused on **single-wake characterisation** using a **scaled wind turbine**.

The dataset combines:
- wind tunnel reference inflow measurements,
- time-resolved multi-probe flow measurements (3-component velocity at fixed locations),
- turbine operational signals and structural/electrical responses.

It is intended for reproducible research and benchmarking in wake physics, model validation, reduced-order modelling and control-oriented studies.

All data are provided in NetCDF4 format to ensure portability, reproducibility and long-term accessibility.

Each experiment is stored in a separate NetCDF-4 file named `DATA_test_X.nc`, where `X` is a unique experiment number. 
A test matrix (`test_matrix.xlsx`) provides detailed metadata and test conditions for each experiment.

## Dataset content

- **NetCDF-4 files**: `DATA_test_1.nc`, `DATA_test_2.nc`, ..., `DATA_test_N.nc` within the "DoubleWake.zip"
- **Test matrix**: `test_matrix.xlsx`
- **Documentation**:
  - `README.md` (this file)
  - `LICENSE.txt` (usage license)

## Test Matrix (`test_matrix.xlsx`)

This Excel spreadsheet includes a summary of the configuration and conditions for each test. Typical columns include:

- Test ID
- Date and time of the test
- Inflow features: ABL type, wind speed and direction  
- WT: position, yaw misalignment, power demand, implemented wake-mixing technique
- Notes or additional observations

The matrix helps match each NetCDF file to its corresponding experimental setup.

---

## NetCDF File Structure

Each file `DATA_test_X.nc` The file contains synchronised time series from: 
- Wind tunnel instrumentation - Flow measurement - Turbine control and loads measurements and follows a consistent hierarchical structure:

/
+-- Time
+-- WindTunnelData/
+-- FlowData/
+-- WTsData/


## Global time reference (root level)
### Root variables
- `Time`  Global **high-frequency** time vector used for fast turbine signals (e.g., azimuth and hub loads).

### Multiple acquisition rates
Three sampling frequencies are present in each file:
- **Fast signals**: 2.5 kHz (turbine azimuth and hub loads)
- **Slow signals**: 250 Hz (wind tunnel, turbine SCADA-like signals)
- **Flow probes**: 2 kHz (probe velocity time series)

> Tip: do not assume all signals share the same time base length. Use the group-specific dimensions or resampling if you need full synchronisation.

---

## Wind tunnel reference measurements
Group:
```
/WindTunnelData/
```

Variables:
- `PitotVelocity` Wind tunnel reference velocity from Pitot tube.
- `TurntableAngle` Turntable angle (imposed wind direction).
- `AirDensity`  Air density during the experiment.

---

## Flow measurements (multi-probe)
Group:
```
/FlowData/
```

The dataset includes multiple probes, e.g.:
```
/FlowData/Probe1/
/FlowData/Probe2/
...
/FlowData/Probe26/
```

### Per-probe variables
For each `Probei`:
- `ux`, `uy`, `uz`  Three-component velocity time series.
- `InitTime`  Probe measurement start time reference (scalar).
- `x`, `y`, `z` Probe location coordinates.

> These measurements enable wake statistics and spatial comparisons using fixed-point velocity time series across multiple positions.

---

## Wind turbine data (/WTsData)
Two turbines (WT1 and WT2)
Per turbine
- RotorSpeed, Azimuth, Yaw, YawDem
- Pitch: Blade1--3 and pitch demand.
- Power: Measured, absolute reference, relative reference.
- Hub loads (high frequency): Yawing, Nodding, Torque
- Tower loads: NS (north-south), EW (east-west)


## Typical applications
- double-wake characterisation using multi-point flow time series
- validation of engineering and reduced-order wake models for interacting wakes
- benchmarking of high-fidelity simulations (LES / actuator-line)
- control-oriented analysis and system identification under wake interaction conditions
- load/response analysis under wake-affected inflow

---

## Format & Compatibility

- Format: **NetCDF-4**
- Each variable uses a **unique dimension name**
- Compatible with:
  - Python: `xarray`, `netCDF4`
  - MATLAB: `ncread`, `ncdisp`
  - HDFView, Panoply, Paraview

---

## Python Example
import xarray as xr
import matplotlib.pyplot as plt
import numpy as np

# Load a NetCDF file
filename = "DATA_test_1.nc"
ds = xr.open_dataset(filename)

print("Dataset variables:")
print(ds)

# --- Global time  ---
    global_time = ds["Time"]


# --- Plot PitotVelocity with global time downsampled every 10 steps---
if "WindTunnelData/PitotVelocity" in ds and global_time is not None:
    pitot = ds["WindTunnelData/PitotVelocity"]
    time_pitot = global_time[::10][:len(pitot)]
    plt.figure()
    plt.plot(time_pitot, pitot, label="Pitot Velocity")
    plt.title("Pitot Velocity vs Time")
    plt.xlabel("Time [s]")
    plt.ylabel("Velocity [m/s]")
    plt.grid(True)
    plt.legend()

# --- Plot RotorSpeed with with global time downsampled every 10 steps ---
if "WTsData/WT1/RotorSpeed" in ds and global_time is not None:
    rotor_speed = ds["WTsData/WT1/RotorSpeed"]
    time_rotor = global_time[::10][:len(rotor_speed)]
    plt.figure()
    plt.plot(time_rotor, rotor_speed, label="Rotor Speed", color="orange")
    plt.title("WT1 Rotor Speed vs Time")
    plt.xlabel("Time [s]")
    plt.ylabel("Rotor Speed [rpm]")
    plt.grid(True)
    plt.legend()

# --- Plot Probe1 ux with local time from InitTime and 2000 Hz ---
if "FlowData/Probe1/ux" in ds:
    ux = ds["FlowData/Probe1/ux"]
    init_time = ds["FlowData/Probe1/InitTime"].item()
    Ts = 1 / 2000  # Sampling period = 0.0005 s
    time_probe = init_time + np.arange(len(ux)) * Ts
    plt.figure()
    plt.plot(time_probe, ux, label="Probe1 ux")
    plt.title("Probe1 - Ux Velocity vs Time")
    plt.xlabel("Time [s]")
    plt.ylabel("Ux [m/s]")
    plt.grid(True)
    plt.legend()

plt.show()

If you use this dataset in your research or software, please cite it as follows:
Campagnolo, F. et al., "Experimental Wind Tunnel Dataset of Wake and Turbine Measurements for Wind Farm Control", Wind Energy Science, 2026.
DOI: 
License: CC BY 4.0