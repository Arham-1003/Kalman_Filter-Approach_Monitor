"""Position and velocity estimation for Approach Monitor."""

import math

import numpy as np


DEMO_CONFIG = {
    "measurement_variance_m2": 0.04,
    "acceleration_noise_density_m2_per_s3": 0.15,
    "initial_velocity_variance_m2_per_s2": 1.0,
}


class KalmanFilter:
    def __init__(self, config: dict):
        def positive(key: str) -> float:
            value = config.get(key)
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value <= 0):
                raise ValueError(f"{key} must be a finite positive number")
            return float(value)

        self.measurement_variance = positive("measurement_variance_m2")
        self.acceleration_density = positive("acceleration_noise_density_m2_per_s3")
        self.initial_velocity_variance = positive("initial_velocity_variance_m2_per_s2")
        self.state = None
        self.covariance = None
        self.timestamp = None

    def update(self, t_s: float, measurement_m: float | None) -> tuple[float, float] | None:
        if not math.isfinite(t_s) or (measurement_m is not None and not math.isfinite(measurement_m)):
            raise ValueError("Timestamp and any supplied measurement must be finite")
        if self.timestamp is not None and t_s <= self.timestamp:
            raise ValueError("Estimator timestamps must be strictly increasing")

        if self.state is None:
            self.timestamp = t_s
            if measurement_m is None:
                return None
            self.state = np.array([measurement_m, 0.0])
            self.covariance = np.diag([self.measurement_variance, self.initial_velocity_variance])
            return float(measurement_m), 0.0

        dt = t_s - self.timestamp
        motion = np.array([[1.0, dt], [0.0, 1.0]])
        dt_squared = dt**2
        dt_cubed = dt**3
        # Continuous acceleration noise adds uncertainty over the actual time gap.
        process_noise = self.acceleration_density * np.array([
            [dt_cubed / 3, dt_squared / 2],
            [dt_squared / 2, dt],
        ])
        state = motion @ self.state
        covariance = motion @ self.covariance @ motion.T + process_noise

        if measurement_m is not None:
            # The observation matrix is [1, 0], so the sensor sees position only.
            innovation = measurement_m - state[0]
            innovation_var = covariance[0, 0] + self.measurement_variance
            gain = covariance[:, 0] / innovation_var
            state += gain * innovation
            # Joseph form keeps the covariance stable after the correction.
            correction = np.eye(2)
            correction[:, 0] -= gain
            covariance = (correction @ covariance @ correction.T
                          + self.measurement_variance * np.outer(gain, gain))

        self.state = state
        self.covariance = (covariance + covariance.T) / 2
        self.timestamp = t_s
        return float(state[0]), float(state[1])
