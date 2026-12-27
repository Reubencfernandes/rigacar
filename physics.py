# ##### BEGIN GPL LICENSE BLOCK #####
#
#  This program is free software; you can redistribute it and/or
#  modify it under the terms of the GNU General Public License
#  as published by the Free Software Foundation; either version 3
#  of the License, or (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software Foundation,
#  Inc., 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301, USA.
#
# ##### END GPL LICENSE BLOCK #####

# <pep8 compliant>

"""Vehicle dynamics behind Rigacar's physics bake.

Plain Python with no dependency on Blender, so the models can be tested anywhere.
Every quantity is in SI units: metres, seconds, radians.

The models are deliberately simple and art-directable rather than a full tyre
simulation. Rigacar animates a car along a path chosen by the animator; physics
adds the secondary motion a real car would show along that path:

* the body is a sprung mass that lags, overshoots and settles (spring-damper),
* it squats under acceleration, dives under braking and rolls in corners,
* the rear slides out when cornering asks for more grip than the surface has,
* wheels slip a little within the tyres' grip, and spin or lock once asked for more,
* braking or accelerating in a corner leaves less grip for cornering,
* rough ground shakes the wheels and, filtered by the springs, the body.
"""

import math

GRAVITY = 9.81

# id: (label, grip, roughness (m), bump size (m), sink (m), description)
SURFACES = {
    'ASPHALT': ('Asphalt', 1.0, 0.0, 2.0, 0.0, 'Dry tarmac: full grip, smooth'),
    'WET': ('Wet Asphalt', 0.7, 0.0, 2.0, 0.0, 'Wet tarmac: less grip, smooth'),
    'GRAVEL': ('Gravel', 0.6, 0.012, 0.6, 0.01, 'Loose gravel: fine vibration, slides easily'),
    'DIRT': ('Dirt Track', 0.55, 0.025, 1.2, 0.015, 'Dirt road: bumps and potholes, loose grip'),
    'MUD': ('Mud', 0.35, 0.03, 1.5, 0.06, 'Mud: little grip, ruts, the tyres sink in'),
    'SAND': ('Sand', 0.45, 0.02, 2.5, 0.05, 'Sand: soft dunes, the tyres sink in'),
    'SNOW': ('Snow', 0.25, 0.01, 1.0, 0.04, 'Packed snow: slippery, the tyres sink a little'),
    'ICE': ('Ice', 0.1, 0.0, 2.0, 0.0, 'Ice: almost no grip, smooth'),
}

DRIVES = ('FWD', 'RWD', 'AWD')


def clamp(value, low, high):
    return max(low, min(high, value))


def soft_limit(value, limit):
    """Smoothly saturates value to +/-limit, linear around zero."""
    if limit <= 0:
        return 0.0
    return limit * math.tanh(value / limit)


def smooth(values, radius):
    """Centred moving average; the window shrinks at both ends so the series keeps its length."""
    if radius <= 0 or len(values) < 3:
        return list(values)
    count = len(values)
    result = []
    for i in range(count):
        low, high = max(0, i - radius), min(count, i + radius + 1)
        result.append(sum(values[low:high]) / (high - low))
    return result


def derivative(values, dt):
    """Central differences, one-sided at both ends."""
    count = len(values)
    if count < 2:
        return [0.0] * count
    result = [(values[1] - values[0]) / dt]
    for i in range(1, count - 1):
        result.append((values[i + 1] - values[i - 1]) / (2 * dt))
    result.append((values[-1] - values[-2]) / dt)
    return result


def vector_derivative(points, dt):
    columns = list(zip(*points)) if points else ((), (), ())
    derived = [derivative(list(column), dt) for column in columns]
    return [tuple(v) for v in zip(*derived)]


def simulate_spring(base, target, dt, frequency, damping, substeps=8):
    """Sprung mass following a moving base: x'' = w^2 (base + target - x) + 2 z w (base' - x').

    base is the road (or kinematic chassis) input, target a static offset such as
    weight transfer. Starts at rest in equilibrium. Returns x for every frame.
    """
    count = len(base)
    if count == 0:
        return []
    omega = 2 * math.pi * max(frequency, 1e-3)
    zeta = max(damping, 0.0)
    base_speed = derivative(base, dt)
    x = base[0] + target[0]
    v = base_speed[0]
    result = [x]
    h = dt / substeps
    for i in range(1, count):
        for step in range(1, substeps + 1):
            t = step / substeps
            b = base[i - 1] + (base[i] - base[i - 1]) * t
            g = target[i - 1] + (target[i] - target[i - 1]) * t
            bv = (base[i] - base[i - 1]) / dt
            acceleration = omega * omega * (b + g - x) + 2 * zeta * omega * (bv - v)
            v += acceleration * h
            x += v * h
        result.append(x)
    return result


def _hash(ix, iy, seed):
    h = (ix * 374761393 + iy * 668265263 + (seed + 1) * 1442695041) & 0xffffffff
    h = ((h ^ (h >> 13)) * 1274126177) & 0xffffffff
    h ^= h >> 16
    return (h & 0xffff) / 32767.5 - 1.0


def value_noise(x, y, seed=0):
    """Smooth 2D value noise in [-1, 1]."""
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    sx, sy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = _hash(ix, iy, seed), _hash(ix + 1, iy, seed)
    c, d = _hash(ix, iy + 1, seed), _hash(ix + 1, iy + 1, seed)
    top = a + (b - a) * sx
    bottom = c + (d - c) * sx
    return top + (bottom - top) * sy


def road_height(x, y, roughness, bump_size, seed=0):
    """Height of rough ground at a world position, in metres.

    The ground is fixed in the world, so a rear wheel meets the bump a front wheel
    met a moment earlier, and a car standing still does not shake.
    """
    if roughness <= 0:
        return 0.0
    size = max(bump_size, 1e-3)
    u, v = x / size, y / size
    noise = .7 * value_noise(u, v, seed) + .3 * value_noise(u * 2.7 + 17.1, v * 2.7 - 9.3, seed + 1)
    return roughness * noise


def drift_angles(lateral_acceleration, forward_speed, dt, grip, strength=1.0, max_angle=math.radians(40),
                 onset=.8, frequency=1.0, damping=.7, longitudinal_acceleration=None):
    """Drift (yaw of the body away from its path, counter-clockwise seen from above) for every frame.

    Tyres hold a lateral acceleration up to grip * g. Past onset * grip * g the rear
    starts to slide outward, more so the further the corner asks beyond grip. A
    spring-damper eases the car into the slide and lets it swing back out of it.
    lateral_acceleration is measured along the car's right: negative in a left turn.

    A tyre has one grip to share between cornering and braking or accelerating (the friction
    circle), so longitudinal_acceleration, when given, makes a corner slide sooner. It never
    starts a slide on its own: a car stopping in a straight line stays straight.
    """
    limit = max(grip, 1e-3) * GRAVITY
    threshold = limit * onset
    targets = []
    if longitudinal_acceleration is None:
        longitudinal_acceleration = [0.0] * len(lateral_acceleration)
    for acceleration, speed, longitudinal in zip(lateral_acceleration, forward_speed, longitudinal_acceleration):
        shared = min(abs(longitudinal) / limit, .9)
        excess = abs(acceleration) - threshold * math.sqrt(1 - shared * shared)
        # No slide when parking or reversing; full slide from a brisk 3 m/s on.
        speed_factor = clamp((speed - 1.0) / 2.0, 0.0, 1.0)
        if excess <= 0 or speed_factor <= 0:
            targets.append(0.0)
            continue
        angle = max_angle * math.tanh(strength * excess / limit) * speed_factor
        # The rear swings out of the turn: a left turn (acceleration to the left) yaws the body further left.
        targets.append(-math.copysign(angle, acceleration))
    zeros = [0.0] * len(targets)
    return simulate_spring(zeros, targets, dt, frequency, damping)


class WheelSlip(object):
    """How a wheel's spin departs from pure rolling, from how much of the tyre's grip is used.

    A tyre needs a little slip to push at all: about 3% at half its grip and 10% at its limit.
    Asked for more than its grip, a driven wheel spins up and a braked wheel locks. What counts is
    the share of the grip in use, so a gentle start on ice grips and a brutal one on asphalt spins.
    """

    # Slip ratio at which a tyre grips best.
    PEAK_SLIP = .1
    # Wheelspin gained each second, in m/s, for each m/s² asked beyond the grip.
    SPIN_GAIN = 3.0
    # Fastest wheelspin, in m/s: what an engine reaches on the rev limiter in a low gear.
    MAX_SPIN = 14.0
    # Time constant of the tyre's slip, smoothing flicker from noisy keyframes.
    RESPONSE = .12
    # Share of the car's weight on the driven wheels.
    LOAD_SHARE = {'AWD': 1.0, 'RWD': .58, 'FWD': .55}

    def __init__(self, grip=1.0, drive='RWD', wheelspin=1.0, brake_lock=1.0, drift_spin=1.0):
        self.grip = grip
        self.drive = drive
        self.wheelspin = wheelspin
        self.brake_lock = brake_lock
        self.drift_spin = drift_spin

    def is_driven(self, position):
        """position is 'Ft' or 'Bk'."""
        return self.drive == 'AWD' or (self.drive == 'FWD') == (position == 'Ft')

    @classmethod
    def slip_ratio(cls, usage):
        """Slip of a tyre using this share of its grip, 0 to 1: the rising side of a tyre curve."""
        return cls.PEAK_SLIP * (1.0 - math.sqrt(1.0 - clamp(usage, 0.0, 1.0)))

    def surface_speeds(self, ground_speeds, lateral_speeds, dt, driven):
        """Speed of the tyre's surface, in m/s, from the wheel's ground speed along its heading.

        A rolling wheel's surface moves at its ground speed. A driven wheel turns faster when the
        car accelerates, more so past its grip or while it slides sideways under power; any wheel
        turns slower when braking, down to locking.
        """
        accelerations = smooth(derivative(ground_speeds, dt), 2)
        limit = max(self.grip, 1e-3) * GRAVITY
        drive_limit = limit * self.LOAD_SHARE.get(self.drive, 1.0)
        alpha = 1.0 - math.exp(-dt / self.RESPONSE)
        ratio = spin = slide = lock = 0.0
        result = []
        for speed, lateral, acceleration in zip(ground_speeds, lateral_speeds, accelerations):
            if abs(speed) > .05:
                direction = math.copysign(1.0, speed)
            elif abs(acceleration) > 1e-6:
                direction = math.copysign(1.0, acceleration)
            else:
                direction = 1.0
            forward_acceleration = acceleration * direction
            target_ratio = target_lock = 0.0
            excess = 0.0
            if forward_acceleration > 0 and driven:
                target_ratio = self.wheelspin * self.slip_ratio(forward_acceleration / drive_limit)
                excess = self.wheelspin * max(0.0, forward_acceleration - drive_limit)
            elif forward_acceleration < 0:
                usage = -forward_acceleration / limit
                target_ratio = -min(self.brake_lock, 1.0) * self.slip_ratio(usage)
                # Past its best slip a braked tyre grips less and less: it locks at once rather than by degrees.
                target_lock = clamp(self.brake_lock * (usage - .92) / .08, 0.0, 1.0)
            ratio += (target_ratio - ratio) * alpha
            lock += (target_lock - lock) * alpha
            if excess > 0:
                spin = min(spin + excess * self.SPIN_GAIN * dt, self.MAX_SPIN)
            else:
                spin -= spin * alpha
            target_slide = self.drift_spin * abs(lateral) if driven and abs(speed) > .5 else 0.0
            slide += (target_slide - slide) * alpha
            result.append(direction * (abs(speed) * (1.0 + ratio) * (1.0 - lock) + spin + slide))
        return result


def slip_speed(ground_speed, lateral_speed, surface_speed):
    """How fast, in m/s, the tyre's surface scrubs over the ground."""
    return math.hypot(surface_speed - ground_speed, lateral_speed)


def slip_intensity(speed, start, full):
    """0 below the slip speed where a tyre starts to mark or smoke, 1 from the speed where it does fully."""
    t = clamp((speed - start) / max(full - start, 1e-6), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def speed_profile(curvatures, spacing, top_speed, acceleration, braking, cornering, start_speed=None, end_speed=None,
                  cyclic=False):
    """Fastest speed at evenly spaced points of a path, in m/s, that never asks more than the given limits.

    curvatures are in 1/m and spacing in metres. acceleration, braking and cornering are in m/s².
    start_speed and end_speed fix the speed at the ends; None leaves them to the limits.
    """
    speeds = [min(top_speed, math.sqrt(cornering / abs(k))) if abs(k) > 1e-9 else top_speed for k in curvatures]
    if not speeds:
        return []
    if start_speed is not None:
        speeds[0] = min(speeds[0], start_speed)
    if end_speed is not None:
        speeds[-1] = min(speeds[-1], end_speed)
    # A closed path is driven round and round: the second lap settles the join.
    for _ in range(2 if cyclic else 1):
        if cyclic:
            speeds[0] = speeds[-1] = min(speeds[0], speeds[-1])
        for i in range(1, len(speeds)):
            speeds[i] = min(speeds[i], math.sqrt(speeds[i - 1] ** 2 + 2 * acceleration * spacing))
        for i in range(len(speeds) - 2, -1, -1):
            speeds[i] = min(speeds[i], math.sqrt(speeds[i + 1] ** 2 + 2 * braking * spacing))
    return speeds


def distances_over_time(speeds, spacing, dt):
    """Distance travelled at each frame of a speed profile, from 0 to the path's length."""
    times = [0.0]
    for a, b in zip(speeds, speeds[1:]):
        # Exact for constant acceleration between two points, standing starts included.
        times.append(times[-1] + 2 * spacing / max(a + b, 1e-3))
    total = times[-1]
    count = max(1, int(math.ceil(total / dt - 1e-9)))
    result, i = [], 0
    for frame in range(count + 1):
        t = min(frame * dt, total)
        while i < len(times) - 2 and times[i + 1] < t:
            i += 1
        span = times[i + 1] - times[i]
        u = t - times[i]
        a = (speeds[i + 1] - speeds[i]) / span if span > 0 else 0.0
        result.append(i * spacing + clamp(speeds[i] * u + a * u * u / 2, 0.0, spacing))
    result[-1] = (len(speeds) - 1) * spacing
    return result


def pedals(speeds, accelerations, full_throttle=6.0, full_brake=9.0):
    """(throttle, brake) from 0 to 1 at each frame: what the driver's feet do to hold this motion.

    speeds are signed along the car's heading. The throttle also works against drag, so cruising
    needs a little; slight slowing down is the engine's braking, not the brake's.
    """
    throttle, brake = [], []
    for speed, acceleration in zip(speeds, accelerations):
        direction = -1.0 if speed < -.05 else 1.0
        push = acceleration * direction
        drag = (.12 + .0004 * speed * speed) if abs(speed) > .2 else 0.0
        engine_braking = .8 if abs(speed) > .2 else 0.0
        throttle.append(clamp((push + drag) / full_throttle, 0.0, 1.0) if push > -drag else 0.0)
        brake.append(clamp((-push - engine_braking) / full_brake, 0.0, 1.0))
    return throttle, brake


def brake_lights(brake, speeds, dt, hold=.15, stopped=True):
    """0 or 1 at each frame. A light stays on for a moment, so it never flickers, and while standing still."""
    result, left = [], 0.0
    for pressed, speed in zip(brake, speeds):
        if pressed > .02 or (stopped and abs(speed) < .1):
            left = hold
            result.append(1.0)
        else:
            left -= dt
            result.append(1.0 if left > 0 else 0.0)
    return result


# Speed reached at the red line in each gear, as a share of the top speed.
GEARS = (.17, .28, .41, .56, .75, 1.0)


def engine_revs(speeds, throttle, top_speed, dt, idle=.12, change=.25):
    """Rev counter from 0 to 1 (the red line) at each frame, through a six-speed gearbox."""
    result, gear, revs = [], 0, idle
    alpha = 1.0 - math.exp(-dt * 3 / change)
    for speed, pressed in zip(speeds, throttle):
        share = abs(speed) / max(top_speed, .1)
        # Changes up later on full throttle; changes down with a margin, so it does not hunt between two gears.
        up = .55 + .4 * pressed
        while gear < len(GEARS) - 1 and share > GEARS[gear] * up:
            gear += 1
        while gear > 0 and share < GEARS[gear - 1] * up * .8:
            gear -= 1
        target = clamp(share / GEARS[gear], idle, 1.0)
        revs += (target - revs) * alpha
        result.append(revs)
    return result


def reduce_keys(points, tolerance):
    """Ramer-Douglas-Peucker on (frame, value) points: drops points linear interpolation recovers."""
    if len(points) <= 2 or tolerance <= 0:
        return list(points)
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        (x0, y0), (x1, y1) = points[first], points[last]
        worst, worst_index = -1.0, None
        for i in range(first + 1, last):
            x, y = points[i]
            t = (x - x0) / (x1 - x0) if x1 != x0 else 0.0
            error = abs(y - (y0 + (y1 - y0) * t))
            if error > worst:
                worst, worst_index = error, i
        if worst_index is not None and worst > tolerance:
            keep[worst_index] = True
            stack.append((first, worst_index))
            stack.append((worst_index, last))
    return [p for p, k in zip(points, keep) if k]
