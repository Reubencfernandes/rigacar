"""Unit tests of the part detection in detection.py. Plain Python, no Blender needed:
    python -m unittest discover -s tests -p "test_*.py"
"""
import importlib.util
import os
import unittest

_spec = importlib.util.spec_from_file_location(
    'rigacar_detection', os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'detection.py'))
detection = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(detection)


def box(name, centre, dims, rx=.7, ry=.7):
    return detection.Part(name, name, tuple(c - d / 2 for c, d in zip(centre, dims)),
                          tuple(c + d / 2 for c, d in zip(centre, dims)), rx, ry)


def disc(name, x, y, z=.35, diameter=.7, width=.25):
    """A round part turning about X."""
    return box(name, (x, y, z), (width, diameter, diameter), rx=.99)


def car(names=None, axles=(-1.4, 1.4), turned=False):
    """A car facing -Y with parts named Object_n, or facing +X when turned."""
    parts = [box('Object_1', (0, 0, .8), (1.8, 4.4, .7)), box('Object_2', (0, .35, 1.35), (1.4, 1.9, .4))]
    n = 3
    for y in axles:
        for x in (.8, -.8):
            parts.append(disc('Object_%d' % n, x, y))
            n += 1
    parts += [box(name, at, dims) for name, at, dims in (names or [])]
    if turned:
        parts = [detection.Part(p.key, p.name, (-p.high[1], p.low[0], p.low[2]), (-p.low[1], p.high[0], p.high[2]),
                                p.round_y, p.round_x) for p in parts]
    return parts


class NameTest(unittest.TestCase):

    def test_tokens(self):
        self.assertEqual(detection.tokens('DoorHandle_FL.001'), ['door', 'handle', 'fl'])
        self.assertEqual(detection.tokens('SM_Car-HeadLight02'), ['sm', 'car', 'head', 'light'])

    def test_roles(self):
        for name, role in {
            'Steering_Wheel': 'STEERING_WHEEL', 'steeringwheel.001': 'STEERING_WHEEL', 'Gas Pedal': 'PEDAL_THROTTLE',
            'pedal_brake': 'PEDAL_BRAKE', 'SpeedoNeedle': 'NEEDLE_SPEED', 'needle_rpm': 'NEEDLE_REVS',
            'HeadLight_L': 'HEADLIGHT', 'front-lights': 'HEADLIGHT', 'Tail Lamp R': 'BRAKE_LIGHT',
            'brakelight': 'BRAKE_LIGHT', 'rear_light': 'BRAKE_LIGHT', 'reverse_light': 'REVERSE_LIGHT',
            'Door_FL': 'DOOR', 'door handle.L': 'DOOR', 'Trunk': 'BOOT', 'Boot_Lid_lift': 'BOOT', 'Tailgate': 'BOOT',
            'Indicator_L': 'BLINKER', 'blinker.R': 'BLINKER', 'TurnSignal_FL': 'BLINKER', 'turn light': 'BLINKER',
            'Turn Signal Light Rear': 'BLINKER', 'Taillight_indicator_R': 'BLINKER', 'Mirror_blinker_L': 'BLINKER',
            'Hood': 'BONNET', 'Bonnet.001': 'BONNET', 'hood_lid': 'BONNET',
        }.items():
            self.assertEqual(detection.name_role(name), role, name)

    def test_lookalikes_are_left_alone(self):
        for name in ('Boot_floor', 'Boot_light_L', 'Boot_sill_rib.003', 'Trunk_carpet', 'Door_sill', 'fuel door',
                     'Cluster_hood', 'pedal', 'fog light front', 'Gear_indicator', 'indicator stalk',
                     'Blinker_housing_L', 'Turntable', 'Object_14',
                     'Wheel_FL', 'hood_scoop', 'Brake_disc'):
            self.assertIsNone(detection.name_role(name), name)


class LayoutTest(unittest.TestCase):

    def check_axles(self, layout, count):
        self.assertEqual(len(layout.axles), count)
        self.assertTrue(all(set(axle) == {'L', 'R'} for axle in layout.axles))

    def test_nameless_car(self):
        layout = detection.detect_layout(car())
        self.check_axles(layout, 2)
        self.assertEqual(layout.facing, (0, -1), 'the cabin sits towards the back')
        self.assertFalse(layout.facing_sure, 'and says it is a guess')
        self.assertEqual(layout.axles[0]['L'].parts, ['Object_3'], 'the left of a car facing -Y is +X')
        self.assertLess(layout.axles[0]['L'].centre[1], 0)

    def test_names_tell_the_front(self):
        layout = detection.detect_layout(car([('headlight', (.6, 2.1, .7), (.3, .2, .2)),
                                              ('exhaust', (.5, -2.2, .3), (.1, .3, .1))]))
        self.assertEqual(layout.facing, (0, 1))
        self.assertTrue(layout.facing_sure)
        self.assertLess(layout.axles[0]['L'].centre[0], 0)
        self.assertGreater(layout.axles[0]['L'].centre[1], 0)

    def test_car_along_x(self):
        layout = detection.detect_layout(car(turned=True))
        self.check_axles(layout, 2)
        self.assertEqual(layout.axis, 1)
        self.assertEqual(layout.facing, (1, 0))
        self.assertGreater(layout.axles[0]['L'].centre[1], 0)

    def test_told_which_way_it_faces(self):
        self.assertEqual(detection.detect_layout(car(), facing=(0, 1)).facing, (0, 1))
        with self.assertRaises(detection.DetectionError):
            detection.detect_layout(car(), facing=(1, 0))

    def test_steering_wheel_spare_and_floor_are_not_wheels(self):
        parts = car() + [disc('Object_20', .4, -.3, z=.95, diameter=.37, width=.05),
                         disc('Spare_wheel', 0, 1.9, z=.6), box('Plane', (0, 0, 0), (30, 30, 0))]
        self.check_axles(detection.detect_layout(parts), 2)

    def test_parts_of_a_wheel(self):
        parts = car() + [disc('Object_30', .8, -1.4, diameter=.45, width=.2), disc('Object_31', .72, -1.4, diameter=.34, width=.03),
                         box('Object_32', (.74, -1.24, .42), (.08, .12, .2))]
        for i, (dy, dz) in enumerate(((.05, 0), (-.05, 0), (0, .05), (0, -.05))):
            parts.append(box('Bolt_%d' % i, (.88, -1.4 + dy, .35 + dz), (.02, .02, .02)))
        wheel = detection.detect_layout(parts).axles[0]['L']
        self.assertEqual(wheel.brakes, ['Object_32'], 'the caliper steers without spinning')
        self.assertEqual(len(wheel.parts), 7)

    def test_spokes_are_not_calipers(self):
        spokes = [box('Object_%d' % (40 + i), (.8, -1.4 + dy, .35 + dz), (.05, .2, .2))
                  for i, (dy, dz) in enumerate(((.12, 0), (-.12, 0), (0, .12), (0, -.12)))]
        self.assertEqual(detection.detect_layout(car() + spokes).axles[0]['L'].brakes, [])

    def test_truck(self):
        parts = car(axles=(-3, 1.6, 2.6))
        for y in (1.6, 2.6):
            for x in (.5, -.5):
                parts.append(disc('Twin_%s_%s' % (x, y), x, y))
        layout = detection.detect_layout(parts)
        self.check_axles(layout, 3)
        self.assertEqual(len(layout.axles[1]['L'].parts), 2, 'double tyres make one wheel')
        front, back = detection.split_axles(layout.axles)
        self.assertEqual((len(front), len(back)), (1, 2))

    def test_motorcycle(self):
        parts = [box('frame', (0, 0, .6), (.4, 1.6, .7)), disc('a', 0, -.7, width=.12), disc('b', 0, .7, width=.15)]
        layout = detection.detect_layout(parts)
        self.assertEqual([set(axle) for axle in layout.axles], [{'C'}, {'C'}])

    def test_trike(self):
        parts = car(axles=(1.4,)) + [disc('nose', 0, -1.4)]
        layout = detection.detect_layout(parts)
        self.assertEqual([set(axle) for axle in layout.axles], [{'C'}, {'L', 'R'}])

    def test_missing_wheels_are_explained(self):
        with self.assertRaisesRegex(detection.DetectionError, 'No wheels found'):
            detection.detect_layout([box('Car', (0, 0, .7), (1.8, 4.4, 1.4))])
        with self.assertRaisesRegex(detection.DetectionError, 'without a partner'):
            detection.detect_layout([p for p in car() if p.name != 'Object_4'])

    def test_wheel_pairs_joined_in_one_mesh(self):
        pair = box('wheels_front', (0, -1.4, .35), (1.85, .7, .7), rx=.98)
        self.assertEqual(detection.spans_both_sides(car() + [pair]), [pair])


if __name__ == '__main__':
    unittest.main()
