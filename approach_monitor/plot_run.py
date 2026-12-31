"""Export a completed replay as a PNG without computing evaluation scores."""

import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def read_series(rows, column):
    values = []
    has_data = False
    for row in rows:
        text = row[column]
        if text:
            values.append(float(text))
            has_data = True
        else:
            values.append(float("nan"))
    return values, has_data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    args = parser.parse_args()
    try:
        manifest = json.loads((args.run_dir / "run.json").read_text(encoding="utf-8"))
        if manifest["status"] != "complete":
            parser.error("Only completed replays can be plotted")
        with (args.run_dir / "replay.csv").open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        times = [float(row["t_s"]) for row in rows]
        fig, (position, eta) = plt.subplots(2, 1, sharex=True, figsize=(9, 6), layout="constrained")
        for column, label, style in (
            ("measurement_m", "Raw readings", "."),
            ("position_m", "Estimated position", "-"),
            ("reference_m", "Independent reference (as supplied)", "--"),
        ):
            values, has_data = read_series(rows, column)
            if has_data:
                position.plot(times, values, style, label=label)
        position.axhline(manifest["boundary_m"], linestyle=":", color="gray", label="Boundary")
        position.set(ylabel="Position (m)", title=f'{manifest["data_kind"]} replay · {manifest["mode"]}')
        position.legend()

        arrival, has_eta = read_series(rows, "eta_s")
        eta.plot(times, arrival, ".-", label="Projected time to boundary")
        eta.axhline(manifest["horizon_s"], linestyle=":", color="gray", label="Advisory horizon")
        eta.set(xlabel="Recording time (s)", ylabel="ETA (s)")
        if not has_eta:
            eta.text(0.5, 0.5, "No ETA available", ha="center", transform=eta.transAxes)
        eta.legend()
        output = args.run_dir / "replay.png"
        fig.savefig(output, dpi=150)
        print(output)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
