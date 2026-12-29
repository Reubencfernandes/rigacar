"""Checks the automatic set-up, working parts, real speed and effects on many kinds of car. No window needed:
    blender --background --factory-startup --python tests/features.py
Name some of the tests to run only those:
    blender --background --factory-startup --python tests/features.py -- truck motorcycle
Exits non-zero when any check fails.
"""
import math
import os
import sys
import traceback

import bpy
import mathutils

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e2e  # noqa: E402

V = mathutils.Vector
check = e2e.check


def cube(name, at, dims):
    obj = e2e.add_cube(name, at, (dims[0] / 2, dims[1] / 2, dims[2] / 2))
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return obj


def cylinder(name, at, radius, depth, vertices=24, rotation=(0, math.pi / 2, 0)):
    bpy.ops.mesh.primitive_cylinder_add(radius=radius, depth=depth, location=at, rotation=rotation, vertices=vertices)
    obj = bpy.context.object
    obj.name = name
    return obj


def material(name, colour=(.5, .5, .5)):
    result = bpy.data.materials.new(name)
    if result.node_tree is None:
        result.use_nodes = True
    result.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (*colour, 1)
    return result


def wheel(name, x, y, detailed=True, radius=.33):
    side = 1 if x > 0 else -1
    parts = [cylinder(name + ' a', (x, y, radius), radius, .22, 32)]
    if detailed:
        parts.append(cylinder(name + ' b', (x + side * .03, y, radius), radius * .68, .2))
        parts.append(cylinder(name + ' c', (x - side * .04, y, radius), radius * .5, .03))
        parts.append(cube(name + ' d', (x - side * .04, y + radius * .42, radius), (.07, .1, .17)))
        for i in range(5):
            a = i * math.tau / 5
            parts.append(cube(name + ' bolt', (x + side * .13, y + .06 * math.cos(a), radius + .06 * math.sin(a)),
                              (.02, .02, .02)))
    return parts


def detailed_car(named=True):
    """A car facing -Y with doors, lamps and a dashboard, right-hand drive, 4.4 m long."""
    n = (lambda name: name) if named else (lambda name: 'Object')
    parts = [cube(n('Floor pan'), (0, 0, .35), (1.7, 4.2, .1)), cube(n('Front end'), (0, -1.75, .6), (1.75, .9, .5)),
             cube(n('Rear end'), (0, 1.8, .6), (1.75, .5, .5)), cube(n('Roof'), (0, .3, 1.35), (1.4, 1.7, .08)),
             cube(n('Boot_floor'), (0, 1.7, .42), (1.2, .7, .04))]
    for x, y in ((.78, -1.35), (-.78, -1.35), (.78, 1.35), (-.78, 1.35)):
        parts += wheel('Object', x, y)
    for side, x in (('L', .87), ('R', -.87)):
        parts += [cube(n('Door_F%s' % side), (x, -.55, .75), (.06, 1.0, .7)),
                  cube(n('Door_R%s' % side), (x, .5, .75), (.06, .9, .7)),
                  cube(n('Mirror_%s' % side), (x * 1.12, -.95, 1.1), (.16, .1, .12)),
                  cube(n('Headlight_%s' % side), (x * .8, -2.21, .7), (.3, .04, .12)),
                  cube(n('Tail light %s' % side), (x * .8, 2.06, .7), (.3, .03, .1))]
    parts += [cube(n('Boot lid'), (0, 1.8, .87), (1.3, .5, .04)), cube(n('Hood'), (0, -1.75, .87), (1.4, .85, .03)),
              cylinder(n('SteeringWheel'), (-.38, -.55, .95), .18, .03, rotation=(math.radians(65), 0, 0)),
              cube(n('Pedal_gas'), (-.3, -1.15, .5), (.05, .02, .14)),
              cube(n('Pedal_brake'), (-.42, -1.15, .5), (.07, .02, .1)),
              cube(n('Speedo needle'), (-.38, -.83, .98), (.006, .004, .08))]
    lamp = material('Lamp glass')
    for obj in parts:
        if 'light' in obj.name.lower():
            obj.data.materials.append(lamp)
    bpy.context.view_layer.update()
    return parts


def auto_setup(parts, **options):
    e2e.select_only(parts, parts[0])
    try:
        result = bpy.ops.object.car_auto_setup('EXEC_DEFAULT', **options)
    except RuntimeError as error:
        return None, str(error)
    return bpy.context.object, result


def heads(rig):
    return {b.name[4:]: rig.matrix_world @ b.head_local for b in rig.data.bones if b.name.startswith('DEF-Wheel.')}


def worlds(objects):
    bpy.context.view_layer.update()
    return {o.name: o.matrix_world.copy() for o in objects}


def biggest_move(before, objects):
    bpy.context.view_layer.update()
    return max(((o.matrix_world @ V(c)) - (before[o.name] @ V(c))).length for o in objects for c in o.bound_box)


def middle(obj):
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return evaluated.matrix_world @ (sum((V(c) for c in obj.bound_box), V()) / 8)


def set_slider(rig, name, value):
    rig[name] = value
    rig.update_tag()
    bpy.context.view_layer.update()
    bpy.context.scene.frame_set(bpy.context.scene.frame_current)


def drive(rig, points, cyclic=False, **options):
    data = bpy.data.curves.new('Path', 'CURVE')
    data.dimensions = '3D'
    spline = data.splines.new('POLY' if len(points) == 2 else 'NURBS')
    spline.points.add(len(points) - 1)
    for point, co in zip(spline.points, points):
        point.co = (*co, 0, 1) if len(co) == 2 else (*co, 1)
    if len(points) > 2:
        spline.order_u = 4
        spline.use_endpoint_u = not cyclic
        spline.resolution_u = 12
    spline.use_cyclic_u = cyclic
    path = bpy.data.objects.new('Path', data)
    bpy.context.scene.collection.objects.link(path)
    e2e.select_only([rig], rig)
    options.setdefault('easing', 'SPEED')
    result = bpy.ops.object.car_rig_follow_path('EXEC_DEFAULT', curve=path.name, frame_start=1, **options)
    check(result == {'FINISHED'}, 'the car follows the path')
    return path


BEND = [(0, 0), (0, -15), (0, -30), (0, -42), (8, -50), (20, -50), (35, -50), (50, -50)]


def bake(rig, **options):
    e2e.select_only([rig], rig)
    scene = bpy.context.scene
    result = bpy.ops.anim.car_physics_bake('EXEC_DEFAULT', frame_start=1, frame_end=scene.frame_end, **options)
    check(result == {'FINISHED'}, 'physics baked')


def value_at(rig, name, frame):
    bpy.context.scene.frame_set(frame)
    return rig[name]


# --- automatic set-up ------------------------------------------------------------------------------

def test_kenney():
    """The CC0 sedan with the names it was made with."""
    bpy.ops.import_scene.gltf(filepath=os.path.join(e2e.REPO, 'tests', 'fixtures', 'sedan-sports.glb'))
    parts = [o for o in bpy.data.objects]
    rig, result = auto_setup(parts, resize=True, car_length=4.5)
    check(rig is not None and result == {'FINISHED'}, 'kenney: rigged as imported: %s' % result)
    at = heads(rig)
    check(set(at) == {'Wheel.Ft.L', 'Wheel.Ft.R', 'Wheel.Bk.L', 'Wheel.Bk.R'}, 'kenney: four wheels: %s' % sorted(at))
    check(at['Wheel.Ft.L'].y < at['Wheel.Bk.L'].y and at['Wheel.Ft.L'].x > at['Wheel.Ft.R'].x, 'kenney: faces -Y')
    front = bpy.data.objects['wheel-front-left']
    check((middle(front) - at['Wheel.Ft.L']).length < .02, 'kenney: the front left wheel is the one named so')
    points = [o.matrix_world @ V(c) for o in parts if o.type == 'MESH' for c in o.bound_box]
    check(abs(max(p.y for p in points) - min(p.y for p in points) - 4.5) < .05, 'kenney: scaled to 4.5 m')
    check(abs(min(p.z for p in points)) < .02, 'kenney: stands on the floor')


def test_detailed():
    parts = detailed_car()
    before = worlds(parts)
    rig, result = auto_setup(parts)
    check(result == {'FINISHED'}, 'detailed: rigged: %s' % result)
    check(biggest_move(before, parts) < 1e-4, 'detailed: nothing moved (%.6f m)' % biggest_move(before, parts))
    calipers = [o for o in bpy.data.objects if '.WheelBrake.' in o.name]
    check(len(calipers) == 4 and all(len(o.children) == 1 for o in calipers), 'detailed: a caliper at each wheel')
    names = set(rig.keys())
    for name in ('Door.Ft.L', 'Door.Ft.R', 'Door.Bk.L', 'Door.Bk.R', 'Boot', 'Bonnet', 'Lights.head', 'Steering.ratio',
                 'Gauge.speed_max'):
        check(name in names, 'detailed: %s is there' % name)
    check('Gauge.revs_sweep' not in names, 'detailed: no rev counter, as the car has none')

    start = {o.name: middle(o) for o in parts}

    def moved(name):
        return middle(bpy.data.objects[name]) - start[name]
    for name in ('Door.Ft.L', 'Door.Ft.R', 'Door.Bk.L', 'Door.Bk.R', 'Boot', 'Bonnet'):
        set_slider(rig, name, 1.0)
    check(moved('Door_FL').x > .3 and moved('Door_FR').x < -.3, 'detailed: front doors open outwards')
    check(moved('Door_RL').x > .25 and moved('Door_RR').x < -.25, 'detailed: back doors open outwards')
    check(moved('Mirror_L').length > .005 and moved('Mirror_R').length > .005, 'detailed: mirrors move with their doors')
    check(moved('Boot lid').z > .1 and moved('Hood').z > .2, 'detailed: boot and bonnet open upwards')
    check(moved('Boot_floor').length < 1e-5 and moved('Roof').length < 1e-5, 'detailed: the rest stays put')
    for name in ('Door.Ft.L', 'Door.Ft.R', 'Door.Bk.L', 'Door.Bk.R', 'Boot', 'Bonnet'):
        set_slider(rig, name, 0.0)
    check(biggest_move(before, parts) < 1e-4, 'detailed: everything closes again')

    # Set up again with other doors.
    e2e.select_only([rig], rig)
    for style, sign in (('SLIDING', 1), ('SCISSOR', 0), ('GULLWING', 0), ('REAR_HINGED', 1), ('HINGED', 1)):
        check(bpy.ops.object.car_set_up_parts('EXEC_DEFAULT', door_style=style) == {'FINISHED'},
              'detailed: doors set up again: %s' % style)
        check(biggest_move(before, parts) < 1e-4, 'detailed: %s doors sit in place' % style)
        set_slider(rig, 'Door.Ft.L', 1.0)
        set_slider(rig, 'Door.Ft.R', 1.0)
        left, right = moved('Door_FL'), moved('Door_FR')
        if style == 'SLIDING':
            check(left.y > .8 and left.x > .05 and right.x < -.05, 'detailed: sliding doors go out and back')
        elif sign:
            check(left.x > .3 and right.x < -.3, 'detailed: %s doors open outwards' % style)
        else:
            check(left.z > .15 and right.z > .15, 'detailed: %s doors open upwards' % style)
        set_slider(rig, 'Door.Ft.L', 0.0)
        set_slider(rig, 'Door.Ft.R', 0.0)
    lamps = [o for o in bpy.data.objects if o.type == 'LIGHT' and o.parent == rig]
    check(len(lamps) == 2, 'detailed: two headlight beams, however often it is set up: %d' % len(lamps))


def glow(obj):
    slot = obj.material_slots[0].material
    tree = slot.evaluated_get(bpy.context.evaluated_depsgraph_get()).node_tree
    node = tree.nodes.get('Rigacar Glow')
    return node.inputs['Strength'].default_value if node else None


def test_driving():
    """Real speed, pedals, needle, steering wheel and lights along a path with a bend."""
    parts = detailed_car()
    rig, _ = auto_setup(parts)
    scene = bpy.context.scene
    scene.render.fps = 24
    drive(rig, BEND, speed=50, cornering=.5)
    bake(rig)
    last = scene.frame_end
    positions = []
    for frame in range(1, last + 1):
        scene.frame_set(frame)
        positions.append((rig.matrix_world @ rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
                          .pose.bones['Root'].head).copy())
    speeds = [(b - a).length * 24 * 3.6 for a, b in zip(positions, positions[1:])]
    check(abs(max(speeds) - 50) < 1.5, 'driving: reaches 50 km/h: %.1f' % max(speeds))
    check(speeds[0] < 3 and speeds[-1] < 4, 'driving: starts and stops at rest: %.1f, %.1f' % (speeds[0], speeds[-1]))
    middle_speeds = [s for s, p in zip(speeds, positions) if p.x > 3 and p.x < 12]
    check(min(middle_speeds) < 42, 'driving: slows for the bend: %.1f' % min(middle_speeds))
    grown = max(b - a for a, b in zip(speeds, speeds[1:])) / 3.6 * 24
    check(grown < .35 * 9.81 * 1.35, 'driving: never accelerates harder than asked: %.2f m/s²' % grown)

    peak = speeds.index(max(speeds)) + 1
    baked = value_at(rig, 'Car.speed', peak)
    check(abs(baked - speeds[peak - 1]) < 2, 'driving: the baked speed is the real one: %.1f' % baked)
    pulling, stopping = 12, last - 14
    check(value_at(rig, 'Car.throttle', pulling) > .3 and rig['Car.brake'] < .02, 'driving: accelerator down when pulling away')
    check(value_at(rig, 'Car.brake', stopping) > .3 and rig['Car.throttle'] < .02, 'driving: brake down when stopping')
    check(rig['Lights.brake'] == 1, 'driving: brake lights on when stopping')
    check(value_at(rig, 'Lights.brake', peak - 8) == 0, 'driving: brake lights off when pulling')
    check(rig['Lights.reverse'] == 0, 'driving: reversing lights off')

    tail, head = bpy.data.objects['Tail light L'], bpy.data.objects['Headlight_L']
    check(tail.material_slots[0].material != head.material_slots[0].material, 'driving: lamps sharing a material part')
    scene.frame_set(stopping)
    lit = glow(tail)
    scene.frame_set(peak - 8)
    check(.8 <= lit <= 1.2 and glow(tail) == 0, 'driving: tail lamps glow with the brakes: %s' % lit)
    beam = next(o for o in bpy.data.objects if o.type == 'LIGHT' and o.parent == rig)
    check(beam.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.energy == 0, 'driving: beams off by default')
    set_slider(rig, 'Lights.head', 1.0)
    check(beam.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.energy > 100 and glow(head) > 5,
          'driving: headlights switch on')
    set_slider(rig, 'Lights.tail', 1.0)
    check(0 < glow(tail) < lit / 3, 'driving: rear lights glow dimmer than the brake lights')

    def bone(name):
        return rig.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones[name]
    # Compare against the body, which moves along the path.
    def on_body(name):
        return (bone('DEF-Body').matrix.inverted() @ bone(name).matrix)
    scene.frame_set(1)
    rest = {n: on_body(n) for n in ('Part.SteeringWheel', 'Part.Speed', 'Part.Throttle', 'Part.Brake')}

    def turned(name):
        """Signed turn about the part's own axis since the start, in degrees."""
        change = rest[name].inverted() @ on_body(name)
        return math.degrees(change.to_euler('YXZ').y)
    scene.frame_set(peak)
    expected = -240 * max(speeds) / 260
    check(abs(turned('Part.Speed') - expected) < 4, 'driving: needle shows the speed: %.0f°, expected %.0f°' %
          (turned('Part.Speed'), expected))
    axis = rig.matrix_world.to_3x3() @ rig.data.bones['Part.Speed'].matrix_local.to_3x3().col[1]
    check(axis.y > .8, 'driving: the needle faces the driver')
    bend = next(i for i, p in enumerate(positions, 1) if p.x > 5)
    scene.frame_set(bend)
    # The path turns from -Y to +X: to the left.
    check(turned('Part.SteeringWheel') > 20 or turned('Part.SteeringWheel') < -160,
          'driving: steering wheel turns left in a left bend: %.0f°' % turned('Part.SteeringWheel'))
    scene.frame_set(stopping)
    pressed, released = (math.degrees(bone(n).rotation_euler[1]) for n in ('Part.Brake', 'Part.Throttle'))
    check(abs(pressed) > 3 and abs(released) < 1, 'driving: brake pedal pressed: %.1f°, %.1f°' % (pressed, released))


def test_parts_with_a_life_of_their_own():
    """Doors that already have limits, drivers and animation, on a car that must be turned."""
    parts = detailed_car()
    for obj in parts:
        obj.matrix_world = mathutils.Matrix.Rotation(math.pi / 2, 4, 'Z') @ obj.matrix_world
    limited, driven, keyed = (bpy.data.objects[n] for n in ('Door_FL', 'Door_FR', 'Boot lid'))
    # As a modeller would set a hinge up: an empty that only turns about Z, with the door under it.
    hinge = bpy.data.objects.new('Door_FL_hinge', None)
    bpy.context.scene.collection.objects.link(hinge)
    hinge.location = (1.05, .87, .75)
    bpy.context.view_layer.update()
    limited.parent = hinge
    limited.matrix_parent_inverse = hinge.matrix_world.inverted()
    for obj in (hinge, keyed):
        cns = obj.constraints.new('LIMIT_ROTATION')
        cns.use_limit_x = cns.use_limit_y = True
        cns.owner_space = 'LOCAL'
    turn = driven.rotation_euler.copy()
    driver = driven.driver_add('rotation_euler', 2).driver
    driver.expression = repr(turn.z)
    keyed.keyframe_insert('location', frame=1)
    keyed.keyframe_insert('rotation_euler', frame=1)
    bpy.context.view_layer.update()
    before = worlds(parts)
    rig, result = auto_setup(parts + [hinge])
    check(result == {'FINISHED'}, 'own life: rigged: %s' % result)
    bpy.context.scene.frame_set(2)
    back = mathutils.Matrix.Rotation(-math.pi / 2, 4, 'Z')
    worst = max(((o.matrix_world @ V(c)) - (back @ before[o.name] @ V(c))).length for o in parts for c in o.bound_box)
    check(worst < 1e-3, 'own life: every part turned with the car (%.4f m)' % worst)
    start = {o.name: middle(o) for o in parts}
    for name in ('Door.Ft.L', 'Door.Ft.R', 'Boot'):
        set_slider(rig, name, 1.0)
    check(middle(limited).x > start['Door_FL'].x + .3 and middle(driven).x < start['Door_FR'].x - .3 and
          middle(keyed).z > start['Boot lid'].z + .1, 'own life: and they open')
    for name in ('Door.Ft.L', 'Door.Ft.R', 'Boot'):
        set_slider(rig, name, 0.0)
    e2e.select_only([rig], rig)
    count = len(bpy.data.objects)
    for _ in range(2):
        bpy.ops.object.car_set_up_parts('EXEC_DEFAULT')
    worst = max(((o.matrix_world @ V(c)) - (back @ before[o.name] @ V(c))).length for o in parts for c in o.bound_box)
    check(worst < 1e-3 and len(bpy.data.objects) == count, 'own life: setting up again changes nothing (%.4f m)' % worst)


def test_lamp_details():
    """A headlight with a black housing, clear glass and a light strip inside: only the strip lights up."""
    parts = detailed_car()
    glass, black, strip = material('Clear glass'), material('Black', (.01, .01, .01)), material('Strip', (.8, .8, .8))
    glass.node_tree.nodes['Principled BSDF'].inputs['Transmission Weight'].default_value = 1
    red = material('Red', (.5, .01, .01))
    extra = []
    for side, x in (('L', .7), ('R', -.7)):
        lens = bpy.data.objects['Headlight_%s' % side]
        lens.data.materials.clear()
        lens.data.materials.append(glass)
        tail = bpy.data.objects['Tail light %s' % side]
        tail.data.materials.clear()
        for m in (black, red):
            tail.data.materials.append(m)
        extra += [cube('Headlight_housing_%s' % side, (x, -2.2, .7), (.3, .04, .12)),
                  cube('DRL_%s' % side, (x, -2.21, .7), (.2, .02, .03)),
                  cube('Overhead lamp %s' % side, (x * .1, 0, 1.3), (.05, .05, .02))]
        for obj, m in zip(extra[-3:], (black, strip, strip)):
            obj.data.materials.append(m)
    # A bunch of wheel parts in the cabin that never say 'steering', and needles that don't say what they show.
    bpy.data.objects.remove(parts.pop(next(i for i, o in enumerate(parts) if o.name == 'SteeringWheel')))
    bpy.data.objects['Speedo needle'].name = 'Needle'
    tilt = (math.radians(65), 0, 0)
    extra += [cylinder('Wheel_rim', (-.38, -.55, .95), .18, .03, rotation=tilt),
              cylinder('Wheel_hub', (-.38, -.56, .95), .05, .05, rotation=tilt),
              cube('Needle.001', (-.28, -.83, .98), (.006, .004, .08)),
              cube('Needle_fuel', (-.33, -.83, .98), (.006, .004, .03))]
    rig, _ = auto_setup(parts + extra)
    lit = sorted(o.name for o in bpy.data.objects for s in o.material_slots
                 if s.material and s.material.get('rigacar_glow') == 'HEADLIGHT')
    check(lit == ['DRL_L', 'DRL_R'], 'lamps: only the light strips glow: %s' % lit)
    rear = [s.material.name for s in bpy.data.objects['Tail light L'].material_slots]
    check(rear[0] == 'Black' and rear[1] != 'Red', 'lamps: only the red of the rear lamps glows: %s' % rear)
    held = {b: sorted(o.name for o in rig.children if o.parent_bone == b)
            for b in ('Part.SteeringWheel', 'Part.Speed', 'Part.Revs') if b in rig.data.bones}
    check(held.get('Part.SteeringWheel') == ['Wheel_hub', 'Wheel_rim'], 'lamps: the wheel in the cabin steers: %s' % held)
    # The driver faces -Y and sits on the right (-X): the speed is on their right.
    check(held.get('Part.Speed') == ['Needle'] and held.get('Part.Revs') == ['Needle.001'], 'lamps: two needles shared out')


def flashes(rig, objects, frames):
    """Which of the lamps glow at each frame, as a string of on (1) and off (0) for each."""
    seen = [''] * len(objects)
    for frame in frames:
        bpy.context.scene.frame_set(frame)
        seen = [s + str(int(glow(o) > 0)) for s, o in zip(seen, objects)]
    return seen


def test_blinkers():
    """Blinkers flash on their own side, in the frames asked for, and start with a whole flash."""
    parts = detailed_car()
    amber = material('Amber', (.6, .2, .01))
    for side, x in (('L', .75), ('R', -.75)):
        parts += [cube('Indicator_front_%s' % side, (x, -2.21, .6), (.2, .04, .05)),
                  cube('Turn signal %s' % side, (x, 2.06, .6), (.2, .04, .05))]
    parts.append(cube('Lamp strip', (0, 2.07, .5), (1.6, .03, .03)))
    for obj in parts[-5:]:
        obj.data.materials.append(amber)
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    parts[-1].select_set(True)
    bpy.ops.object.car_mark_part('EXEC_DEFAULT', role='BLINKER')
    rig, _ = auto_setup(parts)
    scene = bpy.context.scene
    scene.render.fps = 24
    lamps = [bpy.data.objects[n] for n in ('Indicator_front_L', 'Turn signal L', 'Indicator_front_R', 'Turn signal R')]
    both = bpy.data.objects['Lamp strip']
    curves = [f for o in lamps + [both] for f in o.material_slots[0].material.node_tree.animation_data.drivers]
    check(len(curves) == 5 and all(f.driver.is_valid and f.driver.is_simple_expression for f in curves),
          'blinkers: driven without running scripts')
    check(set(flashes(rig, lamps + [both], range(1, 40))) == {'0' * 39}, 'blinkers: off until asked for')

    # 1.5 flashes a second at 24 frames a second: 8 frames on, 8 off.
    bpy.context.view_layer.objects.active = rig
    result = bpy.ops.anim.car_blinkers('EXEC_DEFAULT', side='LEFT', frame_start=21, frame_end=68)
    flash = '1' * 8 + '0' * 8
    left, left_rear, right, right_rear = flashes(rig, lamps, range(11, 80))
    check(result == {'FINISHED'} and left == left_rear == '0' * 10 + flash * 3 + '0' * 11,
          'blinkers: the left side flashes in its frames: %s' % left)
    check('1' not in right + right_rear, 'blinkers: the right side stays off')
    bpy.ops.anim.car_blinkers('EXEC_DEFAULT', side='RIGHT', frame_start=101, frame_end=132)
    bpy.ops.anim.car_blinkers('EXEC_DEFAULT', side='BOTH', frame_start=150, frame_end=165)
    left, _, right, _, strip = flashes(rig, lamps + [both], range(1, 181))
    check(left == '0' * 20 + flash * 3 + '0' * 81 + flash + '0' * 15, 'blinkers: earlier signals are kept: %s' % left)
    check(right == '0' * 100 + flash * 2 + '0' * 17 + flash + '0' * 15, 'blinkers: then the right side: %s' % right)
    check(strip == ''.join(max(a, b) for a, b in zip(left, right)), 'blinkers: one lamp for both sides flashes with either')

    # Changing one's mind: right instead of left for the last part, then nothing at all in the middle.
    bpy.ops.anim.car_blinkers('EXEC_DEFAULT', side='RIGHT', frame_start=53, frame_end=68)
    bpy.ops.anim.car_blinkers('EXEC_DEFAULT', side='OFF', frame_start=37, frame_end=52)
    left, _, right, _ = flashes(rig, lamps, range(1, 100))
    check(left == '0' * 20 + flash + '0' * 63 and right == '0' * 52 + flash + '0' * 31,
          'blinkers: later signals replace earlier ones: %s %s' % (left, right))
    try:
        backwards = bpy.ops.anim.car_blinkers('EXEC_DEFAULT', side='LEFT', frame_start=50, frame_end=40)
    except RuntimeError as error:
        backwards = str(error)
    check('stop before they start' in str(backwards), 'blinkers: a range back to front is explained')

    # The bake and its clearing leave the signals alone.
    drive(rig, BEND, speed=50, cornering=.5)
    bake(rig)
    baked = flashes(rig, lamps[:1], range(1, 100))[0]
    bpy.ops.anim.car_clear_steering_wheels_rotation('EXEC_DEFAULT')
    check(baked == left == flashes(rig, lamps[:1], range(1, 100))[0], 'blinkers: kept by the bake and when it is cleared')

    # Set up again: nothing doubles.
    bpy.ops.object.car_set_up_parts('EXEC_DEFAULT')
    glows = [n for n in lamps[0].material_slots[0].material.node_tree.nodes if n.name.startswith('Rigacar Glow')]
    check(len(glows) == 1 and flashes(rig, lamps[:1], range(1, 100))[0] == left, 'blinkers: the same after setting up again')


def test_no_blinkers():
    """A car without blinkers gets no sliders for them."""
    rig, _ = auto_setup(detailed_car())
    check(not [k for k in rig.keys() if 'blink' in k or k in ('Lights.left', 'Lights.right')], 'no blinkers: no sliders')
    check(not bpy.ops.anim.car_blinkers.poll(), 'no blinkers: nothing to add')


def test_own_lamps():
    """Lamps with an effect of their own follow the rig through their named Value nodes."""
    parts = detailed_car()
    names = ('Lights.left', 'Lights.flash', 'Lights.brake', 'Lights.seconds')
    own = material('Sweeping lamp', (.6, .2, .01))
    for name in names:
        own.node_tree.nodes.new('ShaderNodeValue').name = name
    lamp = bpy.data.objects['Tail light L']
    lamp.data.materials.clear()
    lamp.data.materials.append(own)
    rig, _ = auto_setup(parts)
    scene = bpy.context.scene
    scene.render.fps = 24
    mine = lamp.material_slots[0].material
    check(mine != own and glow(lamp) is None, 'own lamps: a copy follows the rig, without a second glow')

    def values(frame):
        scene.frame_set(frame)
        nodes = mine.evaluated_get(bpy.context.evaluated_depsgraph_get()).node_tree.nodes
        return [round(nodes[n].outputs[0].default_value, 3) for n in names]
    bpy.context.view_layer.objects.active = rig
    bpy.ops.anim.car_blinkers('EXEC_DEFAULT', side='LEFT', frame_start=25, frame_end=56)
    set_slider(rig, 'Lights.brake', 1.0)
    check(values(24)[0] == 0 and values(25)[:2] == [1, 0] and values(33) == [1, .5, 1, 1.375] and values(41)[1] == 0,
          'own lamps: side, progress of the flash, brake and time: %s' % values(33))
    check(own.node_tree.animation_data is None, 'own lamps: the original material is left alone')


def test_steering_sign():
    parts = detailed_car()
    rig, _ = auto_setup(parts)
    for x, side in ((.3, 'one way'), (-.3, 'the other way')):
        rig.pose.bones['Steering'].location.x = x
        bpy.context.view_layer.update()
        evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        ahead = -(evaluated.pose.bones['DEF-Wheel.Ft.L'].matrix.col[0].xyz.cross(V((0, 0, 1))))
        if ahead.y > 0:
            ahead = -ahead
        wheel_turn = evaluated.pose.bones['Part.SteeringWheel'].rotation_euler[1]
        check(abs(ahead.x) > .02 and wheel_turn * ahead.x > 0,
              'steering: wheel and front wheels turn %s together (%.3f, %.2f)' % (side, ahead.x, wheel_turn))


def test_nameless_sideways_toy():
    """No useful names, facing +X, a tenth of the size, floating, and nested in empties."""
    parts = detailed_car(named=False)
    top = bpy.data.objects.new('Sketchfab_model', None)
    inner = bpy.data.objects.new('RootNode', None)
    for empty in (top, inner):
        bpy.context.scene.collection.objects.link(empty)
    inner.parent = top
    for obj in parts:
        obj.parent = inner
    top.matrix_world = mathutils.Matrix.Translation((3, 2, 1)) @ mathutils.Matrix.Rotation(math.pi / 2, 4, 'Z') @ \
        mathutils.Matrix.Scale(.1, 4)
    bpy.context.view_layer.update()
    rig, result = auto_setup([top], resize=True, car_length=4.4)
    check(result == {'FINISHED'}, 'nameless: rigged from its top empty: %s' % result)
    at = heads(rig)
    check(len(at) == 4, 'nameless: four wheels: %s' % sorted(at))
    wheelbase = at['Wheel.Bk.L'].y - at['Wheel.Ft.L'].y
    check(abs(wheelbase - 2.7 * 4.4 / 4.28) < .15, 'nameless: turned and scaled, wheelbase %.2f m' % wheelbase)
    check(abs(at['Wheel.Ft.L'].z - .33 * 4.4 / 4.28) < .02, 'nameless: on the floor')
    check(not any(k.startswith('Door') for k in rig.keys()), 'nameless: no doors invented')
    first = heads(rig)['Wheel.Ft.L'].copy()
    drive(rig, [(0, 0), (0, -30)], speed=30)
    bake(rig)
    bpy.context.scene.frame_set(40)
    check(abs(value_at(rig, 'Wheel.rotation.Ft.L', 40)) > 1, 'nameless: it drives (%s)' % first.z)


def test_front_can_be_chosen():
    parts = detailed_car(named=False)
    rig, result = auto_setup(parts, facing='+Y')
    check(result == {'FINISHED'}, 'front: told it faces +Y')
    # What was at the back (+Y) is now at the front (-Y).
    check(heads(rig)['Wheel.Ft.L'].y < heads(rig)['Wheel.Bk.L'].y, 'front: rig faces -Y')
    _, error = auto_setup([o for o in detailed_car(named=False)], facing='+X')
    check('cannot face' in str(error), 'front: an impossible front is explained: %s' % error)


def test_one_mesh():
    """The whole car joined in one object."""
    parts = detailed_car(named=False)
    e2e.select_only(parts, parts[0])
    bpy.ops.object.join()
    car = bpy.context.object
    car.name = 'Whole car'
    count = len(car.data.polygons)
    rig, result = auto_setup([car])
    check(result == {'FINISHED'}, 'one mesh: rigged: %s' % result)
    pieces = [o for o in bpy.data.objects if o.type == 'MESH' and not o.name.startswith('WGT')]
    check(sum(len(o.data.polygons) for o in pieces) == count, 'one mesh: every face kept')
    check(len(heads(rig)) == 4 and len(pieces) == 9, 'one mesh: wheels and calipers cut out: %d pieces' % len(pieces))
    check(all('rigacar_cut' not in o.data.attributes for o in pieces), 'one mesh: no leftovers')
    start = middle(bpy.data.objects['Whole car.wheel'])
    drive(rig, [(0, 0), (0, -30)], speed=30)
    bake(rig)
    bpy.context.scene.frame_set(30)
    check((middle(bpy.data.objects['Whole car.wheel']) - start).length > 1, 'one mesh: its wheels come along')


def test_wheels_in_one_object():
    """All four wheels joined in one object, beside a separate body, with a second car sharing the mesh."""
    body = cube('Body', (0, 0, .7), (1.7, 4.2, .6))
    wheels = [wheel('w', x, y, detailed=False)[0] for x, y in ((.78, -1.35), (-.78, -1.35), (.78, 1.35), (-.78, 1.35))]
    e2e.select_only(wheels, wheels[0])
    bpy.ops.object.join()
    joined = bpy.context.object
    joined.name = 'Wheels'
    twin = bpy.data.objects.new('Other wheels', joined.data)
    bpy.context.scene.collection.objects.link(twin)
    twin.location.x = 10
    faces = len(joined.data.polygons)
    rig, result = auto_setup([body, joined])
    check(result == {'FINISHED'} and len(heads(rig)) == 4, 'joined wheels: rigged: %s' % result)
    check(len(twin.data.polygons) == faces, 'joined wheels: the other car keeps its wheels')


def test_motorcycle():
    parts = [cube('frame', (0, 0, .65), (.3, 1.3, .5)), cylinder('w1', (0, -.7, .3), .3, .1),
             cylinder('w2', (0, .7, .3), .3, .14), cube('headlight', (0, -.66, .95), (.16, .06, .16))]
    before = worlds(parts)
    rig, result = auto_setup(parts)
    check(result == {'FINISHED'}, 'motorcycle: rigged: %s' % result)
    check(biggest_move(before, parts) < 2e-3, 'motorcycle: nothing moved (%.5f)' % biggest_move(before, parts))
    drive(rig, BEND, speed=40)
    bake(rig, tyre_marks=True, smoke=True)
    bpy.context.scene.frame_set(60)
    check((middle(parts[1]) - before['w1'].translation).length > 3, 'motorcycle: it rides')
    check(abs(middle(parts[1]).z - .3) < .03, 'motorcycle: its wheels stay on the road: %.3f' % middle(parts[1]).z)


def test_trike():
    parts = [cube('hull', (0, 0, .7), (1.2, 2.6, .5)), cylinder('w0', (0, -1.1, .3), .3, .15),
             cylinder('w1', (.6, .9, .3), .3, .15), cylinder('w2', (-.6, .9, .3), .3, .15)]
    before = worlds(parts)
    rig, result = auto_setup(parts, facing='-Y')
    check(result == {'FINISHED'}, 'trike: rigged: %s' % result)
    check(biggest_move(before, parts) < 2e-3, 'trike: nothing moved (%.5f)' % biggest_move(before, parts))
    drive(rig, BEND, speed=30)
    bake(rig)


def test_truck():
    parts = [cube('cab', (0, -3.2, 1.8), (2.4, 1.8, 2.2)), cube('box', (0, .8, 2.0), (2.5, 5.6, 2.4)),
             cube('chassis', (0, 0, .8), (1.0, 7.6, .2))]
    for x in (1, -1):
        parts.append(cylinder('t', (x, -3, .5), .5, .3))
        for y in (2, 3.2):
            parts += [cylinder('t', (x, y, .5), .5, .28), cylinder('t', (x * .66, y, .5), .5, .28)]
    before = worlds(parts)
    rig, result = auto_setup(parts, facing='-Y')
    at = heads(rig) if rig else {}
    check(len(at) == 6, 'truck: three axles: %s, %s' % (sorted(at), result))
    check(biggest_move(before, parts) < 1e-3, 'truck: nothing moved')
    drive(rig, BEND, speed=30)
    bake(rig, tyre_marks=True)


def test_problems_are_explained():
    body = cube('Body', (0, 0, .7), (1.7, 4.2, .6))
    count = len(bpy.data.objects)
    _, error = auto_setup([body])
    check('No wheels found' in str(error), 'problems: no wheels: %s' % error)
    check(len(bpy.data.objects) == count, 'problems: nothing left behind')
    three = [wheel('w', x, y, detailed=False)[0] for x, y in ((.78, -1.35), (-.78, -1.35), (.78, 1.35))]
    _, error = auto_setup([body] + three)
    check('partner' in str(error), 'problems: a wheel missing: %s' % error)

    # Wheels too odd to recognise, marked by hand.
    odd = [cube('blob', (x, y, .3), (.2, .7, .55)) for x, y in ((.78, -1.35), (-.78, -1.35), (.78, 1.35), (-.78, 1.35))]
    for obj in three:
        bpy.data.objects.remove(obj)
    for obj, role in zip(odd, ('WHEEL_BK_R', 'WHEEL_BK_L', 'WHEEL_FT_R', 'WHEEL_FT_L')):
        e2e.select_only([obj], obj)
        check(bpy.ops.object.car_mark_part('EXEC_DEFAULT', role=role) == {'FINISHED'}, 'problems: marked %s' % role)
    rig, result = auto_setup([body] + odd)
    check(result == {'FINISHED'} and len(heads(rig)) == 4, 'problems: marked wheels are used: %s' % result)
    check((middle(odd[3]) - heads(rig)['Wheel.Ft.L']).length < .05, 'problems: and turned to match their marks')

    e2e.reset_scene()
    group = bpy.data.collections.new('Packed car')
    for obj in detailed_car():
        for owner in obj.users_collection:
            owner.objects.unlink(obj)
        group.objects.link(obj)
    instance = bpy.data.objects.new('Car instance', None)
    instance.instance_type, instance.instance_collection = 'COLLECTION', group
    bpy.context.scene.collection.objects.link(instance)
    _, error = auto_setup([instance])
    check('Make Instances Real' in str(error), 'problems: instances: %s' % error)


def test_mark_faces():
    """A door and a lamp that are only faces of a larger mesh, on a car already rigged."""
    parts = detailed_car(named=False)
    rig, _ = auto_setup(parts)
    body = cube('Shell', (0, 0, .8), (1.9, 1.6, .5))
    e2e.select_only([body], body)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='DESELECT')
    bpy.ops.object.mode_set(mode='OBJECT')
    for polygon in body.data.polygons:
        polygon.select = polygon.normal.x > .9
    bpy.ops.object.mode_set(mode='EDIT')
    result = bpy.ops.object.car_mark_part('EXEC_DEFAULT', role='DOOR')
    door = next((o for o in bpy.data.objects if o.get('rigacar_role') == 'DOOR'), None)
    check(result == {'FINISHED'} and door is not None and len(door.data.polygons) == 1, 'faces: cut out as a door')
    e2e.select_only([door, rig], rig)
    bpy.ops.object.car_set_up_parts('EXEC_DEFAULT')
    check('Door.Ft.L' in rig.keys(), 'faces: the door works on a rigged car')
    start = middle(door)
    set_slider(rig, 'Door.Ft.L', 1.0)
    check(middle(door).x > start.x + .3, 'faces: and opens outwards')


def test_hidden_parts():
    parts = detailed_car()
    lid = bpy.data.objects['Boot lid']
    lid.hide_set(True)
    bpy.data.objects['Hood'].hide_viewport = True
    before = worlds(parts)
    e2e.select_only([p for p in parts if p is not lid and not p.hide_viewport], parts[0])
    top = bpy.data.objects.new('Top', None)
    bpy.context.scene.collection.objects.link(top)
    for obj in parts:
        obj.parent = top
    rig, result = auto_setup([top])
    check(result == {'FINISHED'} and 'Boot' in rig.keys() and 'Bonnet' in rig.keys(), 'hidden: hidden parts are set up')
    check(lid.hide_get() and bpy.data.objects['Hood'].hide_viewport, 'hidden: and stay hidden')
    lid.hide_set(False)
    check(biggest_move(before, parts) < 1e-4, 'hidden: in their places')


def test_hidden_by_a_driver():
    """Parts a driver keeps hidden, on a car that must turn: they go along, and hinges are where they should be."""
    parts = detailed_car()
    top = bpy.data.objects.new('Top', None)
    bpy.context.scene.collection.objects.link(top)
    for obj in parts:
        obj.parent = top
    lining = cube('Lid_inside', (0, 1.8, .84), (1.2, .45, .02))
    lining.parent = bpy.data.objects['Boot lid']
    lining.matrix_parent_inverse = lining.parent.matrix_world.inverted()
    lining.driver_add('hide_viewport').driver.expression = '1'
    top.rotation_euler.z = -math.pi / 2
    top.location = (4, 1, 0)
    stray = cube('Forgotten', (4, 1, .6), (.3, .3, .1))
    stray.hide_set(True)
    bpy.context.view_layer.update()
    rig, result = auto_setup([top])
    check(result == {'FINISHED'}, 'driver-hidden: rigged: %s' % result)
    check(stray.hide_get() and rig in (stray.parent, stray.parent.parent), 'driver-hidden: a hidden part not selected comes along')
    stray.hide_set(False)
    check((middle(stray) - middle(bpy.data.objects['Floor pan']) - V((0, 0, .25))).length < .01,
          'driver-hidden: to its place in the car')
    hinge = rig.matrix_world @ rig.data.bones['Boot'].head_local
    lid = bpy.data.objects['Boot lid']
    lid_middle = middle(lid)
    check((hinge - lid_middle - V((0, -.25, 0))).length < .06, 'driver-hidden: boot hinge at the front edge of the lid: %s' %
          (tuple(round(c, 2) for c in hinge - lid_middle),))
    lining.driver_remove('hide_viewport')
    lining.hide_viewport = False
    lining.update_tag()  # Blender 4.0 and 4.1 leave it where it was hidden until something changes
    check((middle(lining) - lid_middle - V((0, 0, -.03))).length < .01, 'driver-hidden: the lining sits in the lid')
    set_slider(rig, 'Boot', 1.0)
    check(middle(lid).z > lid_middle.z + .1, 'driver-hidden: the boot opens')


def test_two_cars():
    first, _ = auto_setup(detailed_car())
    kept = set(first.children)  # not their names: Blender 4.0 may rename one when the second car takes its name
    second_parts = detailed_car()
    for obj in second_parts:
        obj.location.x += 5
    bpy.context.view_layer.update()
    second, result = auto_setup(second_parts)
    check(result == {'FINISHED'} and second is not first, 'two cars: both rigged')
    check(set(first.children) == kept, 'two cars: the first keeps its parts')
    check(abs(heads(second)['Wheel.Ft.L'].x - 5.78) < .01, 'two cars: the second stays where it stood')


# --- effects ---------------------------------------------------------------------------------------

def puffs(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    count = len(mesh.vertices) // 642
    evaluated.to_mesh_clear()
    return count


def test_effects():
    from rigacar import effects
    parts = detailed_car()
    rig, _ = auto_setup(parts)
    scene = bpy.context.scene
    drive(rig, BEND, speed=60, cornering=1.6, acceleration=.9, braking=1.4)
    e2e.select_only([rig], rig)
    rig.rigacar.marks_on = True
    try:
        bpy.ops.object.car_update_effects('EXEC_DEFAULT')
        check(False, 'effects: need the bake first')
    except RuntimeError as error:
        check('Bake Car Physics first' in str(error), 'effects: say the bake is needed')
    bake(rig)
    check(effects.find_effect(rig, effects.MARKS_KEY) is None and not rig.rigacar.smoke_on, 'effects: off unless asked for')
    bake(rig, tyre_marks=True, smoke=True)
    marks, smoke = (effects.find_effect(rig, k) for k in (effects.MARKS_KEY, effects.SMOKE_KEY))
    check(marks is not None and smoke is not None, 'effects: marks and smoke made')
    births = [d.value for d in marks.data.attributes['birth'].data]
    check(1 <= min(births) and max(births) <= scene.frame_end, 'effects: marks appear during the drive')
    heights = [v.co.z for v in marks.data.vertices]
    check(0 < min(heights) and max(heights) < .02, 'effects: marks lie on the road: %.4f to %.4f' % (min(heights), max(heights)))

    # Every mark must lie under the wheel that made it, at the moment it was made.
    worst = 0.0
    strengths = [d.value for d in marks.data.attributes['strength'].data]
    for frame in range(5, scene.frame_end, 9):
        near = [i for i, b in enumerate(births) if abs(b - frame) < .01]
        if not near:
            continue
        scene.frame_set(frame)
        evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        wheels = [(rig.matrix_world @ evaluated.pose.bones['DEF-Wheel.%s' % s].head) for s in ('Ft.L', 'Ft.R', 'Bk.L', 'Bk.R')]
        for i in near:
            co = marks.data.vertices[i].co
            worst = max(worst, min(math.hypot(co.x - w.x, co.y - w.y) for w in wheels))
    check(0 < worst < .2, 'effects: marks lie under their tyres (within %.3f m)' % worst)
    check(max(strengths) > .5, 'effects: a hard drive leaves dark marks')
    counts = []
    for frame in (1, scene.frame_end // 3, scene.frame_end, scene.frame_end + 200):
        scene.frame_set(frame)
        counts.append(puffs(smoke))
    check(counts[0] == 0 and max(counts[1:3]) > 0 and counts[3] == 0, 'effects: puffs come and go: %s' % counts)

    # Settings change the look at once; Update applies the rest.
    rig.rigacar.marks_auto_colour = False
    rig.rigacar.marks_colour = (.8, .1, .1)
    colour = marks.active_material.node_tree.nodes['Mark Colour'].outputs[0].default_value
    check(abs(colour[0] - .8) < 1e-5, 'effects: colour changes at once')
    faces = len(marks.data.polygons)
    rig.rigacar.marks_wheels = 'REAR'
    rig.rigacar.smoke_kind = 'CLODS'
    e2e.select_only([rig], rig)
    bpy.ops.object.car_update_effects('EXEC_DEFAULT')
    marks = effects.find_effect(rig, effects.MARKS_KEY)
    check(marks is not None and len(marks.data.polygons) < faces, 'effects: marks of the back wheels only')
    colour = marks.active_material.node_tree.nodes['Mark Colour'].outputs[0].default_value
    check(abs(colour[0] - .8) < 1e-5, 'effects: the chosen colour is kept')
    rig.rigacar.smoke_on = False
    check(effects.find_effect(rig, effects.SMOKE_KEY).hide_render, 'effects: switching smoke off hides it')
    bpy.ops.object.car_update_effects('EXEC_DEFAULT')
    check(effects.find_effect(rig, effects.SMOKE_KEY) is None, 'effects: and updating removes it')
    groups, materials = len(bpy.data.node_groups), len(bpy.data.materials)
    bpy.ops.object.car_update_effects('EXEC_DEFAULT')
    check((groups, materials) == (len(bpy.data.node_groups), len(bpy.data.materials)), 'effects: updating leaves no litter')
    bpy.ops.anim.car_clear_steering_wheels_rotation('EXEC_DEFAULT')
    check(effects.find_effect(rig, effects.MARKS_KEY) is None and rig['Car.speed'] == 0, 'effects: cleared with the bake')


def test_calm_drive_leaves_nothing():
    from rigacar import effects
    rig, _ = auto_setup(detailed_car())
    drive(rig, BEND, speed=30, cornering=.3, acceleration=.2, braking=.3)
    bake(rig, tyre_marks=True, smoke=True)
    check(effects.find_effect(rig, effects.MARKS_KEY) is None and effects.find_effect(rig, effects.SMOKE_KEY) is None,
          'calm: no marks and no smoke on a gentle drive')
    bake(rig, surface='MUD', tyre_marks=True, smoke=True)
    marks = effects.find_effect(rig, effects.MARKS_KEY)
    check(marks is not None and marks.active_material.diffuse_color[0] > .02, 'calm: but tracks in mud')


def test_marks_on_top_of_the_road():
    """Tyres stand a little flattened, and sink into soft ground, but their marks belong on top of the road."""
    from rigacar import effects
    for squash, surface, raised in ((.03, 'ASPHALT', False), (0, 'MUD', False), (.03, 'SNOW', True)):
        e2e.reset_scene()
        parts = detailed_car()
        flattened = 0
        for obj in parts:
            # Flat where a tyre meets the road, which brings the hubs closer to it than the tyre's radius.
            low = min((obj.matrix_world @ v.co).z for v in obj.data.vertices)
            if squash and low < .01:
                flattened += 1
                for v in obj.data.vertices:
                    co = obj.matrix_world @ v.co
                    if co.z < low + squash:
                        co.z = low + squash
                        v.co = obj.matrix_world.inverted() @ co
        check(flattened == (4 if squash else 0), 'marks: %d tyres flattened' % flattened)
        rig, _ = auto_setup(parts)
        if raised:
            # A road that isn't at zero height.
            rig.location.z += 2.5
            bpy.context.view_layer.update()
        floor = rig.matrix_world.translation.z
        drive(rig, [(x, y, floor) for x, y, *_ in BEND], speed=60, cornering=1.6, acceleration=.9, braking=1.4)
        bake(rig, surface=surface, tyre_marks=True)
        marks = effects.find_effect(rig, effects.MARKS_KEY)
        road = value_of_road(rig)
        heights = [(marks.matrix_world @ v.co).z - road for v in marks.data.vertices]
        check(0 < min(heights) and max(heights) < .02, 'marks: on top of the road, %s, tyres flattened by %d mm: %.4f to %.4f' % (
            surface, squash * 1000, min(heights), max(heights)))


def value_of_road(rig):
    """Height of the road under a car on level ground: where its Root bone is."""
    bpy.context.view_layer.update()
    return (rig.matrix_world @ rig.pose.bones['Root'].matrix).translation.z


def test_marks_follow_terrain():
    from rigacar import effects
    rig, _ = auto_setup(detailed_car())
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=140, y_subdivisions=140, size=140, location=(20, -25, 0))
    hills = bpy.context.object
    for v in hills.data.vertices:
        v.co.z = .5 * math.sin(v.co.x / 6) * math.cos(v.co.y / 7)
    hills.data.update()
    e2e.select_only([rig], rig)
    bpy.ops.object.car_rig_set_ground('EXEC_DEFAULT', ground=hills.name)
    drive(rig, BEND, speed=40)
    bake(rig, surface='DIRT', tyre_marks=True, smoke=True)
    marks = effects.find_effect(rig, effects.MARKS_KEY)
    evaluated = hills.evaluated_get(bpy.context.evaluated_depsgraph_get())
    inverse = hills.matrix_world.inverted()
    gaps = []
    for v in list(marks.data.vertices)[::7]:
        hit, at, _, _ = evaluated.ray_cast(inverse @ V((v.co.x, v.co.y, 5)), V((0, 0, -1)))
        if hit:
            gaps.append(v.co.z - (hills.matrix_world @ at).z)
    check(gaps and 0 < min(gaps) and max(gaps) < .02, 'terrain: marks hug the hills: %.4f to %.4f' % (min(gaps), max(gaps)))


def test_along_the_seams():
    """Rays slip through the seam between two faces: a car on the middle line of a grid must not hop."""
    rig, _ = auto_setup(detailed_car())
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=60, y_subdivisions=60, size=60, location=(0, -20, .4))
    grid = bpy.context.object
    for heading, points in (('straight', [(0, 0), (0, -40)]), ('diagonal', [(0, 0), (20, -20)])):
        e2e.select_only([rig], rig)
        bpy.ops.object.car_rig_set_ground('EXEC_DEFAULT', ground=grid.name)
        drive(rig, points, speed=25)
        scene = bpy.context.scene
        hops, off = 0, 0.0
        sensors = [b.name for b in rig.pose.bones if b.name.startswith('GroundSensor')]
        for frame in range(1, scene.frame_end + 1):
            scene.frame_set(frame)
            evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
            for name in sensors:
                gap = evaluated.pose.bones[name].head.z - rig.data.bones[name].head_local.z - .4
                hops += abs(gap) > .002
        root = evaluated.pose.bones['Root'].matrix
        for name in sensors:
            local = root.inverted() @ evaluated.pose.bones[name].head
            rest = rig.data.bones['Root'].matrix_local.inverted() @ rig.data.bones[name].head_local
            off = max(off, math.hypot(local.x - rest.x, local.y - rest.y))
        check(hops == 0, 'seams: no wheel hops on a %s run along the edges: %d hops' % (heading, hops))
        check(off < 5e-4, 'seams: the sensors stay over their wheels (%.5f m)' % off)


def test_ground_influence():
    """Half the influence of the projection means half the height, however the ground is found."""
    rig, _ = auto_setup(detailed_car())
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, .2))
    e2e.select_only([rig], rig)
    ground = bpy.data.objects['Plane']
    bpy.ops.object.car_rig_set_ground('EXEC_DEFAULT', ground=ground.name)
    sensor = rig.pose.bones['GroundSensor.Axle.Bk']
    for influence, expected in ((1, .2), (.5, .1), (0, 0)):
        set_slider(rig, 'Ground.influence.Axle.Bk', float(influence))
        moved = rig.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones[sensor.name].head - sensor.bone.head_local
        check((moved - V((0, 0, expected))).length < .01, 'influence %.1f raises the sensor %.2f m: %s' %
              (influence, expected, tuple(round(c, 3) for c in moved)))
    set_slider(rig, 'Ground.influence.Axle.Bk', .5)
    e2e.select_only([rig], rig)
    bpy.ops.object.car_rig_set_ground('EXEC_DEFAULT', ground=ground.name)
    check(rig['Ground.influence.Axle.Bk'] == .5, 'influence survives setting the ground again')
    bpy.ops.object.car_rig_set_ground('EXEC_DEFAULT', ground=ground.name, method='NEAREST_SURFACE')
    check('Ground.influence.Axle.Bk' not in rig.keys() and len(sensor.constraints) == 1 and
          sensor.constraints[0].influence == .5, 'influence survives the other way of finding the ground')


def test_old_rig():
    """A rig made without the new parts bakes and gains the new channels."""
    body, _, wheels, brake = e2e.build_car()
    e2e.select_only([body, *wheels, brake], body)
    bpy.ops.object.armature_car_deformation_rig('INVOKE_DEFAULT')
    rig = bpy.context.object
    bpy.ops.pose.car_animation_rig_generate()
    bpy.ops.object.mode_set(mode='OBJECT')
    for name in [k for k in rig.keys() if k.startswith(('Car.', 'Tyre.', 'Lights.'))]:
        del rig[name]
    e2e.keyed_straight_run(rig)
    bpy.context.scene.frame_end = 48
    bake(rig, tyre_marks=True)
    check(rig.get('Car.speed') is not None, 'old rig: gains the driving channels')
    bpy.context.scene.frame_set(24)
    check(rig['Car.speed'] > 10, 'old rig: speed baked: %.1f' % rig['Car.speed'])


def test_closed_track():
    rig, _ = auto_setup(detailed_car())
    ring = [(20 * math.cos(a), 20 * math.sin(a)) for a in (i * math.tau / 10 for i in range(10))]
    drive(rig, ring, cyclic=True, speed=200, start_stopped=False, end_stopped=False, cornering=.6)
    scene = bpy.context.scene
    scene.frame_set(1)
    bake(rig)
    speeds = [value_at(rig, 'Car.speed', f) for f in range(10, scene.frame_end - 10, 10)]
    limit = math.sqrt(.6 * 9.81 * 19) * 3.6
    check(max(speeds) - min(speeds) < 5 and abs(max(speeds) - limit) < 6,
          'track: round a circle at the speed grip allows: %.0f to %.0f km/h, limit %.0f' % (min(speeds), max(speeds), limit))
    check(value_at(rig, 'Lights.brake', scene.frame_end // 2) == 0, 'track: brake lights stay off at a steady speed')


def main():
    print(f'[e2e] Blender {bpy.app.version_string} (features)', flush=True)
    e2e.import_addon()
    wanted = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    tests = {name[5:]: test for name, test in globals().items() if name.startswith('test_')}
    for name, test in tests.items():
        if wanted and name not in wanted:
            continue
        e2e.reset_scene()
        for block in list(bpy.data.materials) + list(bpy.data.lights) + list(bpy.data.node_groups):
            bpy.data.batch_remove([block])
        bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 250
        try:
            test()
        except Exception:
            traceback.print_exc()
            check(False, '%s: stopped by an error' % name)
    print(f'[e2e] {len(e2e.failures)} failure(s)', flush=True)
    sys.stdout.flush()
    os._exit(1 if e2e.failures else 0)


main()
