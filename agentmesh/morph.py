"""Continuous source-space fields, shared by joint centres and all key blocks."""

import numpy as np


def ramp(t, a, b):
    s = np.clip((t - a) / (b - a), 0.0, 1.0)
    return s * s * (3 - 2 * s)


def bell(t, c, w):
    return np.exp(-(((t - c) / w) ** 2))


def warp(points, p, arm_weight, center):
    # Input is the pinned T-pose in metres. Turn around Z before working.
    x, y, z = np.asarray(points, dtype=float).T
    x, y = center - x, -y
    side = np.sign(x)
    u = abs(x)
    a = np.asarray(arm_weight)

    def delta(name):
        return p[name] - 1

    leg = np.clip(z - 0.137, 0, 0.767) * delta("leg_length")
    trunk = np.clip(z - 0.944, 0, 0.38) * delta("torso_length")
    X = x * (
        1
        + delta("hip_width") * bell(z, 0.91, 0.115)
        + delta("waist_width") * bell(z, 1.068, 0.078)
    )
    Y = y.copy()
    Z = z + leg + trunk
    foot = delta("foot_size") * ramp(z, 0.22, 0.118)
    X += (x - side * 0.047) * foot
    Y += (y - 0.025) * foot
    Z += (z - 0.137) * foot
    # Remove the sample shoe's raised heel, easing through the arch.
    Z -= 0.023 * ramp(y, -0.045, 0.002) * ramp(z, 0.178, 0.096) * (1 + foot)
    shoulder = delta("shoulder_width") * ramp(z, 1.13, 1.30) * ramp(z, 1.39, 1.323)
    X += (
        side * np.minimum(u, 0.109) * ((1 - a) * shoulder + a * delta("shoulder_width"))
    )
    # Rotate along a weight-dependent arc. Avoid linear shrink at armpits.
    pivot = 0.10865
    hand = delta("hand_size") * ramp(u, 0.508, 0.56) * a
    dx = (
        u
        - pivot
        + delta("arm_length") * np.clip(u - pivot, 0, 0.433) * a
        + (u - 0.541) * hand
    )
    dz = z - 1.3074 + (z - 1.297) * hand
    Y += (y + 0.0136) * hand
    angle = np.deg2rad(38) * a
    X += side * (dx * np.cos(angle) + dz * np.sin(angle) - (u - pivot))
    Z += dz * np.cos(angle) - dx * np.sin(angle) - (z - 1.3074)
    # All facial layers use the same field, including lashes and expression deltas.
    front = ramp(-y, 0.005, 0.066) * ramp(z, 1.36, 1.405)
    orbit = (
        ramp(u, 0.002, 0.025)
        * ramp(u, 0.094, 0.065)
        * ramp(abs(z - 1.48), 0.052, 0.017)
        * ramp(-y, 0.006, 0.051)
    )
    jaw = front * ramp(z, 1.437, 1.395)
    cheek = front * bell(u, 0.053, 0.025) * bell(z, 1.448, 0.021) * p["cheek_fullness"]
    X += (
        x * (delta("face_width") * front + delta("chin_width") * jaw)
        + side * 0.0015 * cheek
    )
    X += side * orbit * (0.045 * delta("eye_spacing") + (u - 0.045) * delta("eye_size"))
    Y -= 0.003 * cheek
    Z += orbit * (z - 1.48) * delta("eye_size") - 0.031 * delta("chin_length") * jaw
    head = delta("head_ratio") * ramp(z, 1.348, 1.403)
    X += x * head
    Y += (y - 0.008) * head
    Z += (z - 1.389) * head
    return np.column_stack((X, Y, Z))
