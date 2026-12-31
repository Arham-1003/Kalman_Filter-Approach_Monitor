# Project: Approach Monitor — Kalman Filter

Imagine a cart rolling toward a line marked on the floor. A position reading can tell you when the cart has reached the line, but one reading alone can't tell you how fast it's moving or whether it's about to cross. Approach Monitor estimates where the cart is and how fast it is moving, then shows a warning if it expects the cart to reach the line soon.

Try it with the included example readings. You don't need a cart or sensors. This is a software demo, not a safety controller.

The project started with the **Embed Winter Capstone Project ’26** brief, *Kalman Filter Implementation and Signal Processing Applications*. It is documented here as a standalone example you can run and adapt.

## Table of contents

- [What is a Kalman filter?](#what-is-a-kalman-filter)
- [What the demo shows](#what-the-demo-shows)
- [Project structure and data flow](#project-structure-and-data-flow)
- [Quickstart: Run in PowerShell](#quickstart-run-in-powershell)
- [Use your own data](#use-your-own-data)
- [Why it matters and where it can go](#why-it-matters-and-where-it-can-go)

## What is a Kalman filter?

A Kalman filter combines a prediction with a measurement. Here, the filter uses the cart's last estimated speed and the time since the previous reading to predict where it should be. When a new reading arrives, the filter adjusts its estimate. It leans more on the reading when the prediction is uncertain, and more on the prediction when readings are unreliable.

The filter also estimates speed, even though the input only measures position. If the cart keeps appearing farther along than expected, that suggests it may be moving faster than estimated. If a reading is missing, the filter can still predict where the cart might be, but it has no new measurement to check that prediction.

For the equations and more examples, see [the European Space Agency's Kalman filter guide](https://gssc.esa.int/navipedia/index.php/Kalman_Filter).

## What the demo shows

The included example uses a boundary at **3 metres** and a warning window of **1 second**. Here are three moments to look for when you run it:

| Time in the recording | What happens |
| --- | --- |
| 1.10 s | A reading is missing, but the filter still estimates the cart's position. |
| 1.62 s | The raw reading is still below the line. The monitor estimates about 0.70 seconds to the boundary and shows `approaching`. |
| 2.70 s | The first raw reading at or beyond the line appears. |

These are results from the included made-up readings. They show how the warning works, not how accurate it would be with a real cart.

## Project structure and data flow

```text
Readings (CSV) → Monitor → Kalman filter → Estimated position and speed
                                              ↓
                                 Warning and saved results → Chart
```

| Stage | File | What it does |
| --- | --- | --- |
| Input | [synthetic_walkthrough.csv](approach_monitor/synthetic_walkthrough.csv) | Provides sample cart positions and the time of each reading. The values are made up for the demo. |
| Processing | [monitor.py](approach_monitor/monitor.py) | Reads the input, passes each reading to the filter, and decides when to show a warning. |
| Kalman filter | [kalman_filter.py](approach_monitor/kalman_filter.py) | Estimates position and speed. It uses NumPy for the math, not a prebuilt Kalman filter. |
| Output | [monitor.py](approach_monitor/monitor.py) and [plot_run.py](approach_monitor/plot_run.py) | The monitor displays and saves the results. The plotting script makes a chart from those saved results. |

## Quickstart: Run in PowerShell

Open PowerShell in the main project folder: the one containing this README and the `approach_monitor` folder. Use Python 3.10 or newer.

### Install the required packages

```powershell
python -m pip install numpy matplotlib
```

### 1. Run the monitor with the sample input

```powershell
python approach_monitor/monitor.py approach_monitor/synthetic_walkthrough.csv --data-kind synthetic --source-note "Bundled synthetic cart walkthrough" --boundary-m 3 --horizon-s 1 --max-age-s 0.8
```

The results appear in PowerShell. The first line shows where that run was saved.

### 2. Make a chart from the latest run

```powershell
$run = Get-ChildItem .\runs -Directory | Sort-Object LastWriteTime -Descending | Select-Object -First 1
python approach_monitor/plot_run.py "$($run.FullName)"
```

Open `replay.png` at the path printed in PowerShell. To plot an earlier run, pass that run's folder path in place of `"$($run.FullName)"`.

### Optional: Run without the filter

```powershell
python approach_monitor/monitor.py approach_monitor/synthetic_walkthrough.csv --data-kind synthetic --source-note "Bundled synthetic cart walkthrough" --boundary-m 3 --horizon-s 1 --max-age-s 0.8 --raw-only
```

This shows whether each reading is at or past the line. It does not estimate speed or show an early warning. Run step 2 again to make a chart of this run.

### Where the output goes

Each replay creates a new `runs/<run_id>/` directory; it does not change the input CSV.

- `replay.csv` contains timestamps, raw readings, optional reference positions, estimated positions and velocities, advisory states, and ETA.
- `run.json` records the input path, provenance, run ID, effective settings, and whether the run completed.
- `replay.png` is created by the plot command and shows position and ETA against recording time.

## Use your own data

Put a copy of your readings in a spreadsheet and save it as a CSV. Use these column names:

- `t_s`: Time in seconds. Put the readings in order, with each timestamp later than the one above it.
- `measurement_m`: Position in metres. Use a scale where position increases as the object moves toward the line. Leave the cell empty when a reading is missing. Zero means a measured position of zero metres.

Replace the sample CSV path in step 1 with the path to your file. Set `--data-kind` to `real` for your own measurements, `public` for data from a public source, or `synthetic` for made-up or simulated readings. Use `--source-note` to say where they came from.

If you have a separate position measurement you want to compare against, put it in an optional column called `reference_m`. It will appear in the log and chart, but the filter won't use it to make estimates.

## Why it matters and where it can go

The useful question isn't just **“Where is it now?”** It's **“Do I need to act before it gets there?”** Two carts can be the same distance from a line, but one is moving quickly toward it and the other is rolling away. A warning based only on distance treats them alike. An estimate of speed and direction lets the monitor tell them apart.

Starting with one direction makes that idea easy to see, and it's enough for real layouts where movement is constrained to a track or lane. The same pattern can grow into a bigger system: **measure what you can, estimate what you can't measure directly, then use that estimate to make a decision.**

| Example | What the estimate is used for | What you'd add |
| --- | --- | --- |
| **Conveyor sorting** | Estimate when an item will reach a sorting gate so the system can get the gate ready, even if belt speed varies. | Start by replaying readings from a camera or position sensor with the current one-dimensional monitor. A live version would also need to account for how long the gate takes to move. |
| **Warehouse robot approaching a marked zone** | Predict whether the robot is heading into a zone, rather than warning every time it passes nearby. | Track position and velocity across the floor in two dimensions. Combine readings such as wheel motion and camera position, and check whether the projected path enters a zone on a map. |
| **Tracking several robots or carts** | Show an operator which objects are approaching shared zones, including when a reading is briefly missing. | Keep a separate estimate for each object, match incoming detections to the right track, and mark estimates as stale when there hasn't been a reliable reading. |

To try the first step today, replay a recording from a straight path and set `--boundary-m` to the station's position and `--horizon-s` to how much notice you'd like. The current project reads saved data and displays warnings; it doesn't operate equipment. Before relying on a live version, check its warnings against actual arrival times and see how it behaves when an object stops, changes speed, or disappears from view.

