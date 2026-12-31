"""Replay a 1D position log and display a virtual boundary warning."""

import argparse
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
from uuid import uuid4


@dataclass(frozen=True)
class Sample:
    t_s: float
    measurement_m: float | None
    reference_m: float | None


def finite(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("expected a finite number")
    return value


def optional_number(text: str) -> float | None:
    if not text.strip():
        return None
    return finite(text)


def load_samples(path: Path) -> list[Sample]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames or []
        if "t_s" not in columns or "measurement_m" not in columns or len(columns) != len(set(columns)):
            raise ValueError("CSV needs unique headers including t_s and measurement_m")
        samples = []
        for row in reader:
            try:
                if None in row or None in row.values():
                    raise ValueError("wrong number of columns; use an empty cell for missing data")
                t_s = finite(row["t_s"])
                measurement_m = optional_number(row["measurement_m"])
                reference_m = optional_number(row.get("reference_m", ""))
                if samples and t_s <= samples[-1].t_s:
                    raise ValueError("t_s must be strictly increasing")
                samples.append(Sample(t_s, measurement_m, reference_m))
            except ValueError as error:
                raise ValueError(f"CSV line {reader.line_num}: {error}") from error
    if not samples:
        raise ValueError("CSV has no samples")
    return samples


def advisory(estimate, boundary_m, horizon_s, age_s, max_age_s):
    if estimate is None or age_s is None:
        return "unavailable", None
    if age_s > max_age_s:
        return "stale", None
    position_m, velocity_mps = estimate
    if position_m >= boundary_m:
        return "at_or_beyond", None
    if velocity_mps > 0:
        eta_s = (boundary_m - position_m) / velocity_mps
        if eta_s <= horizon_s:
            return "approaching", eta_s
        return "clear", eta_s
    return "clear", None


def crossing_indicator(measurement_m, boundary_m):
    if measurement_m is None:
        return "no_reading"
    if measurement_m >= boundary_m:
        return "at_or_beyond"
    return "below"


def replay(samples, estimator, args, config):
    run_id = uuid4().hex
    run_dir = args.output_dir / run_id
    run_dir.mkdir(parents=True)
    mode = "raw-only"
    if estimator is not None:
        mode = "kalman-filter"
    else:
        config = None
    manifest = {
        "run_id": run_id,
        "status": "incomplete",
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "input_file": str(args.input.resolve()),
        "data_kind": args.data_kind,
        "source_note": args.source_note,
        "mode": mode,
        "filter_config": config,
        "boundary_m": args.boundary_m,
        "horizon_s": args.horizon_s,
        "max_age_s": args.max_age_s,
    }
    manifest_path = run_dir / "run.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"{manifest['mode']} | {args.data_kind} | {run_dir}")
    print(f"{'Time (s)':>9}  {'Raw (m)':>9}  {'Raw indicator':<13}  {'Estimated advisory':<18}  ETA (s)")
    last_reading_s = None
    with (run_dir / "replay.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("run_id", "t_s", "measurement_m", "reference_m", "position_m",
                         "velocity_mps", "measurement_age_s", "raw_indicator", "advisory", "eta_s"))
        for sample in samples:
            if sample.measurement_m is not None:
                last_reading_s = sample.t_s
            age_s = None
            if last_reading_s is not None:
                age_s = sample.t_s - last_reading_s

            position_m = None
            velocity_mps = None
            if estimator is None:
                status, eta_s = "not_connected", None
            else:
                estimate = estimator.update(sample.t_s, sample.measurement_m)
                if estimate is not None:
                    position_m, velocity_mps = estimate
                    if not math.isfinite(position_m) or not math.isfinite(velocity_mps):
                        raise ValueError(f"Non-finite estimator output at {sample.t_s} s")
                status, eta_s = advisory(estimate, args.boundary_m, args.horizon_s, age_s, args.max_age_s)

            raw_status = crossing_indicator(sample.measurement_m, args.boundary_m)
            writer.writerow((run_id, sample.t_s, sample.measurement_m, sample.reference_m,
                             position_m, velocity_mps, age_s, raw_status, status, eta_s))
            raw_display = "--" if sample.measurement_m is None else f"{sample.measurement_m:.3f}"
            eta_display = "--" if eta_s is None else f"{eta_s:.2f}"
            print(f"{sample.t_s:9.3f}  {raw_display:>9}  {raw_status:<13}  {status:<18}  {eta_display}")
    manifest["status"] = "complete"
    manifest["sample_count"] = len(samples)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--data-kind", choices=("synthetic", "public", "real"), required=True)
    parser.add_argument("--source-note", required=True, help="Recording ID, dataset/version, or synthetic provenance")
    parser.add_argument("--boundary-m", type=finite, required=True)
    parser.add_argument("--horizon-s", type=finite, required=True)
    parser.add_argument("--max-age-s", type=finite, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("runs"))
    parser.add_argument("--raw-only", action="store_true", help="Replay without an estimator")
    parser.add_argument("--filter-config", type=Path, help="Override filter settings from a JSON object")
    args = parser.parse_args()
    if args.horizon_s <= 0 or args.max_age_s < 0:
        parser.error("horizon must be positive and max age must be nonnegative")
    if args.raw_only and args.filter_config is not None:
        parser.error("--filter-config cannot be used with --raw-only")
    try:
        samples = load_samples(args.input)
        if args.raw_only:
            estimator = None
            config = None
        else:
            from kalman_filter import DEMO_CONFIG, KalmanFilter

            config = DEMO_CONFIG.copy()
            if args.filter_config is not None:
                overrides = json.loads(args.filter_config.read_text(encoding="utf-8"))
                if not isinstance(overrides, dict) or not set(overrides).issubset(DEMO_CONFIG):
                    raise ValueError("filter configuration must be a JSON object using known setting names")
                config.update(overrides)
            estimator = KalmanFilter(config)
        replay(samples, estimator, args, config)
    except (OSError, ValueError, ImportError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
