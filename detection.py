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

"""Recognises a car's parts from their names and shapes, for the automatic set-up.

Plain Python with no dependency on Blender, so it can be tested anywhere. Shape comes first for the
wheels, since many models have parts called Object_12 or no useful names at all; names then settle
what shape cannot: which end is the front, and which parts are doors, lamps or pedals.
"""

import re
from collections import namedtuple

# One mesh object, or one loose piece of a mesh, in world space.
#   low, high   corners of its bounding box
#   round_x/y   how round it looks along the X and Y axes: 1 for a circle, about 0.7 for a box
#   key         whatever identifies it to the caller
Part = namedtuple('Part', 'key name low high round_x round_y')

# A wheel found: axis 0 when it turns about X, 1 about Y. parts spin with it, brakes only steer with it.
Wheel = namedtuple('Wheel', 'centre radius width parts brakes')


class Layout(object):
    """What was found: axles listed from the front, each a dict with 'L', 'R' or 'C' (centre) wheels."""

    def __init__(self, axis, facing, facing_sure, axles):
        self.axis = axis
        # Unit vector (x, y) the car faces.
        self.facing = facing
        # False when the front was only guessed from the shape.
        self.facing_sure = facing_sure
        self.axles = axles

    @property
    def wheels(self):
        return [wheel for axle in self.axles for wheel in axle.values()]


class DetectionError(Exception):
    """Explains, for the user, what could not be found and what to do about it."""


# --- names -----------------------------------------------------------------------------------------

def tokens(name):
    """Lower-case words of a name: 'DoorHandle_FL.001' gives door, handle, fl."""
    name = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', name)
    name = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1 \2', name)
    return [t for t in re.split(r'[\W_\d]+', name.lower()) if t]


WHEEL = {'wheel', 'wheels', 'tyre', 'tyres', 'tire', 'tires', 'rim', 'rims', 'rad', 'reifen', 'felge', 'roue', 'pneu',
         'rueda', 'llanta', 'ruota', 'cerchio', 'roda'}
LIGHT = {'light', 'lights', 'lamp', 'lamps', 'leuchte', 'licht'}
FRONT = {'front', 'ft', 'fr', 'fl', 'vorne', 'avant', 'delantero', 'anteriore'}
REAR = {'rear', 'back', 'bk', 'rl', 'rr', 'hinten', 'arriere', 'arrière', 'trasero', 'posteriore'}

FRONT_WORDS = {'headlight': 3, 'headlights': 3, 'headlamp': 3, 'headlamps': 3, 'phare': 3, 'phares': 3, 'scheinwerfer': 3,
               'faro': 3, 'faros': 3, 'bonnet': 3, 'motorhaube': 3, 'capot': 3, 'grille': 2, 'grill': 2, 'radiator': 2,
               'windshield': 2, 'windscreen': 2, 'hood': 2, 'wiper': 1, 'steering': 1, 'dashboard': 1, 'dash': 1}
REAR_WORDS = {'taillight': 3, 'taillights': 3, 'taillamp': 3, 'tailgate': 3, 'spoiler': 2, 'exhaust': 2, 'muffler': 2,
              'tailpipe': 3, 'trunk': 2, 'boot': 2, 'kofferraum': 3, 'coffre': 2, 'maletero': 3, 'diffuser': 2, 'hatch': 2}

# Things near a wheel that never turn with it, and things that hold still while the wheel spins but steer with it.
NOT_A_WHEEL = {'steering', 'arch', 'arches', 'liner', 'fender', 'spare', 'well', 'guard', 'mudguard', 'mudflap', 'cover'}
FIXED = {'suspension', 'strut', 'shock', 'spring', 'arm', 'wishbone', 'axle', 'arch', 'liner', 'fender', 'mudguard',
         'mudflap', 'chassis', 'body', 'exhaust'}
CALIPER = {'caliper', 'calipers', 'calliper', 'bremssattel', 'pad', 'pads'}

PART_ROLES = ('STEERING_WHEEL', 'PEDAL_THROTTLE', 'PEDAL_BRAKE', 'PEDAL_CLUTCH', 'NEEDLE_SPEED', 'NEEDLE_REVS',
              'HEADLIGHT', 'BRAKE_LIGHT', 'REVERSE_LIGHT', 'BLINKER', 'DOOR', 'BOOT', 'BONNET')

BLINKER = {'blinker', 'blinkers', 'winker', 'winkers', 'indicator', 'indicators', 'blinklicht', 'clignotant', 'clignotants',
           'intermitente', 'intermitentes', 'freccia', 'frecce'}
# Indicators that show something to the driver, switches, and what only holds a lamp.
NOT_A_BLINKER = {'gear', 'fuel', 'speed', 'rpm', 'temp', 'temperature', 'oil', 'battery', 'dash', 'dashboard', 'cluster', 'gauge',
                 'interior', 'stalk', 'switch', 'lever', 'arm', 'button', 'housing', 'holder', 'seat', 'seal', 'gasket', 'frame',
                 'bezel', 'trim'}

DOOR = {'door', 'doors', 'tür', 'tuer', 'porte', 'portiere', 'puerta', 'porta'}
# Named after a door or boot without being the panel that opens.
NOT_OPENING = {'sill', 'jamb', 'surround', 'step', 'floor', 'carpet', 'mat', 'seal', 'striker', 'well', 'side', 'sides',
               'light', 'lamp', 'fuel', 'petrol', 'gas', 'garage', 'throat', 'return', 'flange', 'loop', 'seatback',
               'liner', 'lining', 'interior', 'scoop', 'vent', 'latch', 'hinge', 'pin'}
LID = {'lid', 'tailgate', 'hatch', 'hatchback', 'decklid', 'bootlid', 'trunklid', 'liftgate', 'kofferraumdeckel'}


def name_role(name):
    """What a part is, from its name alone, or None when the name doesn't tell."""
    words = tokens(name)
    have = set(words)
    joined = ''.join(words)
    if 'lenkrad' in have or 'volant' in have or 'volante' in have or 'steeringwheel' in joined:
        return 'STEERING_WHEEL'
    if 'pedal' in have or 'pedals' in have:
        if have & {'gas', 'accel', 'accelerator', 'throttle', 'accelarator'}:
            return 'PEDAL_THROTTLE'
        if have & {'brake', 'bremse', 'frein', 'freno'}:
            return 'PEDAL_BRAKE'
        if have & {'clutch', 'kupplung'}:
            return 'PEDAL_CLUTCH'
        return None
    if have & {'needle', 'zeiger', 'aiguille'} or 'pointer' in have and have & {'gauge', 'dial', 'speed', 'rpm', 'rev'}:
        if have & {'hub', 'cap', 'shadow', 'fuel', 'temp', 'temperature', 'oil', 'boost', 'clock', 'hour', 'minute',
                   'second', 'volt', 'water', 'pressure'}:
            return None
        if have & {'rpm', 'rev', 'revs', 'tach', 'tacho', 'tachometer'}:
            return 'NEEDLE_REVS'
        if have & {'speed', 'speedo', 'speedometer', 'kmh', 'kph', 'mph'}:
            return 'NEEDLE_SPEED'
        return 'NEEDLE'

    lamp = bool(have & LIGHT)
    if (have & BLINKER or 'turnsignal' in joined or 'turnindicator' in joined or lamp and have & {'turn', 'turning'}) and \
            not have & NOT_A_BLINKER:
        return 'BLINKER'
    if not have & {'fog', 'signal', 'indicator', 'turn', 'blinker', 'interior', 'dome', 'boot', 'trunk', 'plate',
                   'license', 'licence', 'door', 'switch', 'stalk', 'overhead', 'cabin', 'roof',
                   'ceiling', 'glove', 'footwell', 'vanity', 'courtesy', 'reading', 'washer'}:
        if 'headlight' in joined or 'headlamp' in joined or have & {'phare', 'phares', 'scheinwerfer', 'faro', 'faros'}:
            return 'HEADLIGHT'
        if lamp and have & {'reverse', 'reversing', 'backup'}:
            return 'REVERSE_LIGHT'
        if 'taillight' in joined or 'taillamp' in joined or 'brakelight' in joined or 'brakelamp' in joined or \
                'stoplight' in joined or 'rücklicht' in have or 'ruecklicht' in have:
            return 'BRAKE_LIGHT'
        if lamp and (have & REAR or have & {'stop', 'brake', 'tail'}):
            return 'BRAKE_LIGHT'
        if lamp and have & (FRONT | {'head', 'main', 'beam'}):
            return 'HEADLIGHT'

    if have & LID and not have & (NOT_OPENING - {'hatch'}):
        return 'BONNET' if have & {'bonnet', 'hood'} else 'BOOT'
    if have & DOOR and not have & (NOT_OPENING - {'latch', 'liner', 'lining', 'side', 'interior', 'light', 'lamp'}):
        return 'DOOR'
    # 'Boot' or 'Trunk' alone is the lid; 'Boot_floor' or 'Trunk_side' belongs to the luggage space.
    rest = have - {'l', 'r', 'left', 'right', 'car', 'mesh', 'panel', 'geo', 'obj', 'object', 'paint', 'outer', 'main'}
    if rest and rest <= {'boot', 'trunk', 'kofferraum', 'coffre', 'maletero'}:
        return 'BOOT'
    if rest and rest <= {'bonnet', 'hood', 'motorhaube', 'capot'}:
        return 'BONNET'
    return None


def looks_like_wheel_name(name):
    have = set(tokens(name))
    return bool(have & WHEEL) and not have & NOT_A_WHEEL


# --- shapes ----------------------------------------------------------------------------------------

def size(part):
    return tuple(h - l for l, h in zip(part.low, part.high))


def centre(part):
    return tuple((h + l) / 2 for l, h in zip(part.low, part.high))


def union_bounds(parts):
    lows, highs = zip(*[(p.low, p.high) for p in parts])
    return tuple(map(min, zip(*lows))), tuple(map(max, zip(*highs)))


def without_scenery(parts):
    """Drops floors and backdrops: far wider than everything else, or flat and larger than the rest."""
    kept = [p for p in parts if max(size(p)) > 0]
    while len(kept) > 4:
        largest = max(kept, key=lambda p: max(size(p)[0], size(p)[1]))
        low, high = union_bounds([p for p in kept if p is not largest])
        rest = max(high[0] - low[0], high[1] - low[1])
        width, length, height = size(largest)
        flat = height < .02 * max(width, length)
        if max(width, length) > 2.5 * rest or (flat and max(width, length) > 1.3 * rest):
            kept.remove(largest)
        else:
            break
    return kept


def wheel_shaped(part, axis):
    """True for a tyre or a whole wheel standing upright and turning about the axis (0 for X, 1 for Y)."""
    dims = size(part)
    across, height, width = dims[1 - axis], dims[2], dims[axis]
    diameter = max(across, height)
    if diameter <= 0 or min(across, height) < .86 * diameter:
        return False
    roundness = part.round_x if axis == 0 else part.round_y
    return roundness >= .88 and .06 * diameter < width < 1.1 * diameter


def _find_tyres(parts, axis, length, low_z):
    """The largest round part of each wheel, for wheels turning about an axis."""
    found = []
    for part in parts:
        if not wheel_shaped(part, axis) or set(tokens(part.name)) & NOT_A_WHEEL:
            continue
        diameter = size(part)[2]
        if .06 * length < diameter < .5 * length:
            found.append(part)
    if not found:
        return []
    # The road wheels stand on the ground; a steering wheel, a spare or a round lamp does not.
    lowest = min(p.low[2] for p in found)
    largest = max(size(p)[2] for p in found if p.low[2] < lowest + .3 * size(p)[2])
    standing = [p for p in found if p.low[2] < lowest + .18 * largest]
    tyres = []
    for part in sorted(standing, key=lambda p: (-size(p)[2], -size(p)[axis])):
        # Rims and discs inside a tyre already taken are part of that wheel, as is the twin of a double tyre.
        c, d = centre(part), size(part)[2]
        inside = False
        for tyre in tyres:
            t, td = centre(tyre), size(tyre)[2]
            if abs(c[1 - axis] - t[1 - axis]) < .3 * td and abs(c[2] - t[2]) < .3 * td and \
                    abs(c[axis] - t[axis]) < .75 * td:
                inside = True
                break
        if not inside and d > .55 * largest:
            tyres.append(part)
    return tyres


def _collect_wheel(tyre, parts, axis, taken):
    """Everything within a tyre's cylinder, split into what spins and what only steers."""
    t, diameter = centre(tyre), size(tyre)[2]
    radius, width = diameter / 2, size(tyre)[axis]
    along = 1 - axis
    inside = []
    for part in parts:
        if part is tyre or part.key in taken:
            continue
        have = set(tokens(part.name))
        if have & FIXED and not have & WHEEL:
            continue
        c, s = centre(part), size(part)
        reach = max(abs(part.low[along] - t[along]), abs(part.high[along] - t[along]),
                    abs(part.low[2] - t[2]), abs(part.high[2] - t[2]))
        # A double tyre sits beside the first one, further than a brake or a hub reaches.
        twin = wheel_shaped(part, axis) and s[2] > .85 * diameter and abs(c[axis] - t[axis]) < 1.5 * width
        if reach <= radius * 1.04 and (twin or abs(c[axis] - t[axis]) < .5 * width + .35 * radius):
            inside.append(part)

    spinning, brakes = [tyre], []
    for part in inside:
        c, s = centre(part), size(part)
        have = set(tokens(part.name))
        offset = max(abs(c[along] - t[along]), abs(c[2] - t[2])) / radius
        extent = max(s[along], s[2]) / radius
        if have & CALIPER:
            brakes.append(part)
        elif offset < .12 or have & WHEEL:
            spinning.append(part)
        elif extent < .25:
            # Wheel nuts, valves and small badges.
            spinning.append(part)
        else:
            # Spokes come in sets, all alike; a caliper is on its own.
            alike = sum(1 for other in inside if other is not part and
                        abs(max(size(other)) - max(s)) < .15 * max(s) and
                        max(abs(centre(other)[along] - t[along]), abs(centre(other)[2] - t[2])) / radius > .12)
            (spinning if alike >= 2 else brakes).append(part)
    return Wheel(t, radius, width, [p.key for p in spinning], [p.key for p in brakes])


def spans_both_sides(parts):
    """Parts that look like a pair of wheels joined in one mesh, which has to be separated first."""
    result = []
    for part in parts:
        width, length, height = size(part)
        for axis, roundness in ((0, part.round_x), (1, part.round_y)):
            across = (width, length)[1 - axis]
            if height > 0 and roundness >= .88 and abs(across - height) < .14 * height and \
                    (width, length)[axis] >= 1.1 * height:
                result.append(part)
                break
    return result


def _facing(parts, axles, axis, low, high):
    """(direction along the car, +1 or -1, sure) of its front."""
    along = 1 - axis
    middle = (low[along] + high[along]) / 2
    half = max((high[along] - low[along]) / 2, 1e-6)
    votes = weight = 0.0
    for part in parts:
        have = set(tokens(part.name))
        value = 0
        for word in have:
            value += FRONT_WORDS.get(word, 0) - REAR_WORDS.get(word, 0)
        role = name_role(part.name)
        if role == 'BRAKE_LIGHT':
            value -= 3
        if have & (FRONT - {'fr', 'fl', 'ft'}) and not have & REAR:
            value += 2
        elif have & (REAR - {'rr', 'rl', 'bk'}) and not have & FRONT:
            value -= 2
        elif looks_like_wheel_name(part.name) and have & (FRONT | REAR):
            value += 2 if have & FRONT else -2
        place = max(-1.0, min(1.0, (centre(part)[along] - middle) / half))
        if abs(value) > 0 and abs(place) > .1:
            votes += (1 if value > 0 else -1) * min(abs(value), 3) * (1 if place > 0 else -1)
            weight += min(abs(value), 3)
    if weight and abs(votes) >= .4 * weight:
        return (1 if votes > 0 else -1), True
    # No telling names. The cabin of most cars sits behind the middle of the wheelbase.
    ends = [sum(centre_of(axle)[along] for axle in axles[i:i + 1]) for i in (0, len(axles) - 1)]
    mid_wheels = sum(ends) / 2
    top = high[2] - .22 * (high[2] - low[2])
    tall = [p for p in parts if p.high[2] > top and size(p)[along] < .7 * (high[along] - low[along])]
    if tall:
        area = sum(size(p)[0] * size(p)[1] for p in tall) or 1.0
        roof = sum(centre(p)[along] * size(p)[0] * size(p)[1] for p in tall) / area
        if abs(roof - mid_wheels) > .01 * half:
            return (-1 if roof > mid_wheels else 1), False
    return -1, False


def centre_of(axle):
    points = [wheel.centre for wheel in axle.values()]
    return tuple(sum(c) / len(points) for c in zip(*points))


def detect_layout(parts, facing=None):
    """Finds the wheels, their brakes, the axles and which way the car faces.

    facing overrides the detected front: a unit vector (x, y). Raises DetectionError with advice for
    the user when the car cannot be rigged as it stands.
    """
    parts = without_scenery(parts)
    if not parts:
        raise DetectionError('Select the parts of the car first')
    low, high = union_bounds(parts)
    length = max(high[0] - low[0], high[1] - low[1])

    best_axis, tyres = 0, []
    for axis in (0, 1):
        found = _find_tyres(parts, axis, length, low[2])
        if len(found) > len(tyres):
            best_axis, tyres = axis, found
    axis, along = best_axis, 1 - best_axis
    if not tyres:
        raise DetectionError('No wheels found. If they are joined to the body, select their faces in Edit mode and '
                             'use Mark Part. If they are separate, select them and use Mark Part')

    taken = {t.key for t in tyres}
    wheels = []
    for tyre in tyres:
        wheel = _collect_wheel(tyre, parts, axis, taken)
        taken.update(wheel.parts + wheel.brakes)
        wheels.append(wheel)

    # Left and right are judged from the middle of the wheels: a mirror or an aerial can widen one side of the body.
    sides = [w.centre[axis] for w in wheels]
    middle = (min(sides) + max(sides)) / 2
    spread = max(sides) - min(sides)
    if spread < .15 * length:
        # A motorcycle or a bicycle: every wheel on the centre line.
        middle, spread = sum(sides) / len(sides), 0.0

    axles = []
    for wheel in sorted(wheels, key=lambda w: w.centre[along]):
        offset = wheel.centre[axis] - middle
        side = 'C' if abs(offset) <= .2 * spread or spread == 0.0 else ('+' if offset > 0 else '-')
        axle = axles[-1] if axles else None
        if axle is not None and side not in axle and 'C' not in axle and side != 'C' and \
                abs(centre_of(axle)[along] - wheel.centre[along]) < .6 * wheel.radius:
            axle[side] = wheel
        else:
            axles.append({side: wheel})

    missing = [axle for axle in axles if len(axle) == 1 and 'C' not in axle]
    if missing:
        raise DetectionError('Found %d wheels, but %d of them without a partner on the other side. '
                             'Select each missing wheel and use Mark Part' % (len(wheels), len(missing)))
    if len(axles) < 2:
        raise DetectionError('Found wheels on one axle only. Select the other wheels and use Mark Part')

    if facing is None:
        sign, sure = _facing(parts, axles, axis, low, high)
        facing = (0.0, float(sign)) if along == 1 else (float(sign), 0.0)
    else:
        sure = True
        sign = 1 if facing[along] > 0 else -1
        if abs(facing[along]) < .5:
            raise DetectionError('The wheels turn the other way: the car cannot face that direction')
    if sign > 0:
        axles.reverse()
    # Facing f with Z up, the car's left is (-fy, fx).
    left = (-facing[1], facing[0])
    named = []
    for axle in axles:
        named.append({('C' if side == 'C' else 'L' if (1 if side == '+' else -1) * left[axis] > 0 else 'R'): wheel
                      for side, wheel in axle.items()})
    return Layout(axis, facing, sure, named)


def split_axles(axles):
    """(front axles, back axles): the first axle steers; a long vehicle with two close front axles steers both."""
    if len(axles) < 4:
        return axles[:1], axles[1:]
    places = [centre_of(axle) for axle in axles]

    def gap(i):
        return sum((a - b) ** 2 for a, b in zip(places[i][:2], places[i + 1][:2])) ** .5
    if gap(0) < .6 * max(gap(i) for i in range(1, len(axles) - 1)):
        return axles[:2], axles[2:]
    return axles[:1], axles[1:]
