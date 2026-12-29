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

"""Doors, boot, bonnet, lights, steering wheel, pedals and gauges of a generated car rig.

Each part is found by its name or by its mark (see setup_operators.OBJECT_OT_carMarkPart) and hangs on
a bone of its own, driven by a custom property of the rig. A car without a part simply goes without.
"""

import math
import re

import bpy
import mathutils
import numpy
from rna_prop_ui import rna_idprop_ui_create

from . import bake_operators
from . import car_rig
from . import detection

ROLE_KEY = 'rigacar_role'
PARTS_COLLECTION = 'CarRig_Parts'
HOLDER_KEY = 'rigacar_holder'
MESH_TYPES = {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'}
UP = mathutils.Vector((0, 0, 1))
X = mathutils.Vector((1, 0, 0))
Y = mathutils.Vector((0, 1, 0))

LAMPS = {
    # role: (property, colour, strength)
    'HEADLIGHT': ('Lights.head', (1.0, .95, .85), 25.0),
    # Brighter than this, Blender's film look turns red lamps pink.
    'BRAKE_LIGHT': ('Lights.brake', (1.0, .004, .001), 1.0),
    'REVERSE_LIGHT': ('Lights.reverse', (1.0, .97, .92), 10.0),
    # The slider depends on the side of the car: see blinker_side.
    'BLINKER': ('Lights.left', (1.0, .16, .0), 2.5),
}
# How far a flash has come, from 0 to 1. Counted from the frame the blinkers are switched on, so each time starts with a whole one.
FLASH = '(frame - start) / fps * rate - floor((frame - start) / fps * rate)'
FLASH_CHANNELS = {'start': 'Lights.blink_start', 'rate': 'Lights.blink_rate'}
# A car can bring lamps with an effect of their own: Value nodes with these names, in any material, follow the rig.
LAMP_NODES = {name: ('v', {'v': name}) for name in ('Lights.head', 'Lights.tail', 'Lights.brake', 'Lights.reverse', 'Lights.left',
                                                    'Lights.right', 'Lights.power')}
LAMP_NODES['Lights.flash'] = (FLASH, FLASH_CHANNELS)
LAMP_NODES['Lights.seconds'] = ('frame / fps', {})

DOOR_STYLES = (
    ('HINGED', 'Hinged', 'Hinged at the front, like most doors'),
    ('REAR_HINGED', 'Rear Hinged', 'Hinged at the back, like coach doors'),
    ('SCISSOR', 'Scissor', 'Tilts up at the front hinge'),
    ('GULLWING', 'Gullwing', 'Hinged at the roof'),
    ('SLIDING', 'Sliding', 'Moves out, then back along the side'),
)


def define_slider(rig, name, description, value=0.0, low=0.0, high=1.0):
    if name not in rig.keys():
        rna_idprop_ui_create(rig, name, default=value, min=low, max=high, soft_min=low, soft_max=high,
                             description=description, overridable=True)


def add_expression_driver(target, path, index, rig, expression, **properties):
    """Drives a value with a simple expression, which Blender evaluates without running Python scripts."""
    fcurve = target.driver_add(path, index) if index is not None else target.driver_add(path)
    for modifier in list(fcurve.modifiers):
        fcurve.modifiers.remove(modifier)
    driver = fcurve.driver
    driver.type = 'SCRIPTED'
    for variable in list(driver.variables):
        driver.variables.remove(variable)
    for name, property_name in properties.items():
        variable = driver.variables.new()
        variable.name = name
        variable.type = 'SINGLE_PROP'
        variable.targets[0].id_type = 'OBJECT'
        variable.targets[0].id = rig
        variable.targets[0].data_path = '["%s"]' % property_name
    if re.search(r'\bfps\b', expression):
        variable = driver.variables.new()
        variable.name = 'fps'
        try:
            # Of whatever scene the car is in.
            variable.type = 'CONTEXT_PROP'
            variable.targets[0].context_property = 'ACTIVE_SCENE'
        except TypeError:  # before Blender 4.1
            variable.type = 'SINGLE_PROP'
            variable.targets[0].id_type = 'SCENE'
            variable.targets[0].id = bpy.context.scene
        variable.targets[0].data_path = 'render.fps'
    driver.expression = expression
    return fcurve


def points_of(objects, context):
    """World positions of the corners of several objects' vertices, children included."""
    from .setup_operators import world_points
    depsgraph = context.evaluated_depsgraph_get()
    found = [world_points(o, depsgraph, limit=4000) for o in with_children(objects) if o.type in MESH_TYPES]
    found = [p for p in found if len(p)]
    return numpy.concatenate(found) if found else numpy.empty((0, 3))


def true_world(obj):
    """World matrix of an object, also when it is hidden: Blender leaves hidden objects where they last were."""
    if obj.visible_get() or (obj.parent is not None and obj.parent_type not in {'OBJECT', 'BONE'}):
        return obj.matrix_world.copy()
    return space_of(obj) @ obj.matrix_basis


def space_of(obj):
    """What the location, rotation and scale of an object are relative to, as a world matrix."""
    if obj.parent is None:
        return mathutils.Matrix.Identity(4)
    if obj.parent_type == 'OBJECT':
        return true_world(obj.parent) @ obj.matrix_parent_inverse
    if obj.parent_type == 'BONE' and not obj.visible_get() and obj.parent_bone in obj.parent.pose.bones:
        bone = obj.parent.pose.bones[obj.parent_bone]
        return obj.parent.matrix_world @ bone.matrix @ mathutils.Matrix.Translation((0, bone.length, 0)) @ \
            obj.matrix_parent_inverse
    try:
        return obj.matrix_world @ obj.matrix_basis.inverted()
    except ValueError:  # flattened to nothing along an axis
        return obj.matrix_world.copy()


def with_children(objects):
    result = {}
    for obj in objects:
        result[obj.name] = obj
        for child in obj.children_recursive:
            result[child.name] = child
    return list(result.values())


def role_of(obj):
    role = obj.get(ROLE_KEY)
    if role:
        return role
    return detection.name_role(obj.name)


class RestPose(object):
    """Holds the rig in its rest pose while parts are measured and attached, in Object mode."""

    def __init__(self, context, rig):
        self.context, self.rig = context, rig

    def __enter__(self):
        self.mode = self.rig.mode
        self.active = self.context.view_layer.objects.active
        self.context.view_layer.objects.active = self.rig
        if self.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        self.pose_position = self.rig.data.pose_position
        self.rig.data.pose_position = 'REST'
        self.context.view_layer.update()

    def __exit__(self, *_):
        if self.rig.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        self.rig.data.pose_position = self.pose_position
        if self.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode=self.mode)
        elif self.active is not None:
            self.context.view_layer.objects.active = self.active
        self.context.view_layer.update()


class Hinge(object):
    """A part to hang on a bone: where the bone sits, the axis it turns about and what hangs on it."""

    def __init__(self, name, head, axis, objects):
        self.name, self.head, self.axis, self.objects = name, mathutils.Vector(head), mathutils.Vector(axis), objects


def attach(context, rig, hinges):
    """Creates a bone per hinge, under the body, and hangs its objects on it without moving them."""
    if not hinges:
        return
    to_rig = rig.matrix_world.inverted()
    turn = to_rig.to_3x3()
    length = max(rig.data.bones['DEF-Body'].length * .08, 1e-3)
    spaces = {o.name: space_of(o) for h in hinges for o in h.objects}
    for hinge in hinges:
        # Set up again: the old bone goes, and what it carried returns to the body.
        if hinge.name in rig.data.bones:
            for child in [o for o in rig.children if o.parent_type == 'BONE' and o.parent_bone == hinge.name]:
                hang(context, rig, child, 'DEF-Body', space_of(child))
    bpy.ops.object.mode_set(mode='EDIT')
    bones = rig.data.edit_bones
    for hinge in hinges:
        bone = bones.get(hinge.name) or bones.new(hinge.name)
        bone.head = to_rig @ hinge.head
        bone.tail = bone.head + (turn @ hinge.axis).normalized() * length
        bone.roll = 0
        bone.use_deform = False
        bone.parent = bones['DEF-Body']
    bpy.ops.object.mode_set(mode='OBJECT')
    collection = rig.data.collections.get(PARTS_COLLECTION) or rig.data.collections.new(PARTS_COLLECTION)
    collection.is_visible = False
    context.view_layer.update()
    for hinge in hinges:
        bone = rig.data.bones[hinge.name]
        for other in list(bone.collections):
            other.unassign(bone)
        collection.assign(bone)
        pose_bone = rig.pose.bones[hinge.name]
        pose_bone.rotation_mode = 'XYZ'
        for path in ('rotation_euler', 'location'):
            pose_bone.driver_remove(path)
        for obj in hinge.objects:
            hang(context, rig, obj, hinge.name, spaces[obj.name])
    context.view_layer.update()


def hang(context, rig, obj, bone_name, space):
    """Parents an object to a bone. Its own location, rotation and scale, which it may have animation or drivers on,
    are left alone and stay relative to the given space."""
    if obj.constraints and not obj.get(HOLDER_KEY):
        # Constraints on the child of a bone take no notice of the bone, so an empty goes in between.
        holder = holder_of(context, rig, obj, bone_name)
        obj.parent = holder
        obj.parent_type = 'OBJECT'
        obj.matrix_parent_inverse = space
        return
    bone = rig.data.bones[bone_name]
    obj.parent = rig
    obj.parent_type = 'BONE'
    obj.parent_bone = bone_name
    # Children of a bone follow its tail.
    at_tail = rig.matrix_world @ bone.matrix_local @ mathutils.Matrix.Translation((0, bone.length, 0))
    obj.matrix_parent_inverse = at_tail.inverted() @ space


def holder_of(context, rig, obj, bone_name):
    """An empty at the world's origin, held by a bone, for parts with constraints."""
    holder = next((c for c in rig.children if c.get(HOLDER_KEY) == bone_name), None)
    if holder is None:
        holder = bpy.data.objects.new('%s %s holder' % (rig.name, bone_name), None)
        holder[HOLDER_KEY] = bone_name
        holder[ROLE_KEY] = 'NONE'
        holder.empty_display_size = .05
        (obj.users_collection or [context.collection])[0].objects.link(holder)
        holder.hide_set(True)
    hang(context, rig, holder, bone_name, mathutils.Matrix.Identity(4))
    context.view_layer.update()
    return holder


# --- doors, boot and bonnet ------------------------------------------------------------------------

def body_objects(rig):
    """Objects that move with the body, not with the wheels."""
    result = []
    for child in rig.children:
        if child.parent_type == 'BONE' and (child.parent_bone.startswith('DEF-Wheel')):
            continue
        result += with_children([child])
    return result


def top_named(objects, role):
    """The objects with a role, without those that already move with another one of them."""
    chosen = {o.name: o for o in objects if role_of(o) == role}
    result = []
    for obj in chosen.values():
        parent = obj.parent
        while parent is not None and parent.name not in chosen:
            parent = parent.parent
        if parent is None:
            result.append(obj)
    return result


def group_doors(context, objects, car_length, middle):
    """Doors as lists of (objects, points): the parts of one door overlap along the car, on one side of it."""
    groups = []
    for obj in top_named(objects, 'DOOR'):
        points = points_of([obj], context)
        if not len(points):
            continue
        low, high = points.min(axis=0), points.max(axis=0)
        side = 'L' if (low[0] + high[0]) / 2 > middle else 'R'
        groups.append([side, low[1], high[1], [obj], points])
    groups.sort(key=lambda g: g[1] - g[2])
    merged = []
    for group in groups:
        for other in merged:
            overlap = min(group[2], other[2]) - max(group[1], other[1])
            if group[0] == other[0] and overlap > .5 * (group[2] - group[1]):
                other[3] += group[3]
                other[4] = numpy.concatenate([other[4], group[4]])
                other[1], other[2] = min(group[1], other[1]), max(group[2], other[2])
                break
        else:
            merged.append(group)
    # A handle or a step named after a door that is part of the body is too small to be the door.
    return [g for g in merged if g[2] - g[1] > .12 * car_length]


def companions(context, objects, group, taken):
    """Glass, mirrors and handles that move with a door without being named after it."""
    side, back_low, back_high, own, points = group
    low, high = points.min(axis=0), points.max(axis=0)
    result = []
    for obj in objects:
        if obj.name in taken or obj.type not in MESH_TYPES or obj.get(ROLE_KEY):
            continue
        words = set(detection.tokens(obj.name))
        if not words & {'mirror', 'window', 'glass', 'handle'} or words & {'rear', 'interior', 'windshield', 'windscreen',
                                                                           'roof', 'quarter'}:
            continue
        its = points_of([obj], context)
        if not len(its):
            continue
        a, b = its.min(axis=0), its.max(axis=0)
        centre_x = (a[0] + b[0]) / 2
        near = low[0] - .1 < centre_x < high[0] + .35 if side == 'L' else low[0] - .35 < centre_x < high[0] + .1
        if near and a[1] > back_low - .15 and b[1] < back_high + .05:
            result.append(obj)
    return result


def edge_middle(points, axis, at_low, share=.06):
    """Middle of the points along one end of a part."""
    values = points[:, axis]
    low, high = values.min(), values.max()
    limit = low + share * (high - low) if at_low else high - share * (high - low)
    chosen = points[values <= limit] if at_low else points[values >= limit]
    return (chosen.min(axis=0) + chosen.max(axis=0)) / 2


def set_up_openings(context, rig, style='HINGED', angle=math.radians(62)):
    """Doors, boot and bonnet, opened by sliders on the rig. Returns what was set up."""
    objects = body_objects(rig)
    everything = points_of(objects, context)
    if not len(everything):
        return []
    low, high = everything.min(axis=0), everything.max(axis=0)
    # The rig's own middle: a mirror on one side only must not shift it.
    middle = (rig.matrix_world @ rig.data.bones['DEF-Body'].head_local).x
    wheels = [rig.matrix_world @ b.head_local for b in rig.data.bones if b.name.startswith('DEF-Wheel.')]
    if wheels:
        middle = sum(w.x for w in wheels) / len(wheels)
    hinges, motions, notes = [], [], []

    doors = group_doors(context, objects, high[1] - low[1], middle)
    taken = {o.name for g in doors for o in with_children(g[3])}
    names = {}
    for side in ('L', 'R'):
        row = sorted((g for g in doors if g[0] == side), key=lambda g: g[1])
        for index, group in enumerate(row):
            position = 'Ft' if index == 0 else 'Bk' if index == 1 else 'Bk.%03d' % (index - 1)
            names['Door.%s.%s' % (position, side)] = group
    for name, group in names.items():
        side, _, _, own, points = group
        more = companions(context, objects, group, taken)
        taken.update(o.name for o in more)
        outward = 1.0 if side == 'L' else -1.0
        front, back = edge_middle(points, 1, True), edge_middle(points, 1, False)
        if style == 'GULLWING':
            head, axis, turn = edge_middle(points, 2, False), Y, -outward
        elif style == 'SCISSOR':
            head, axis, turn = front, X, 1.0
        elif style == 'REAR_HINGED':
            head, axis, turn = back, UP, outward
        else:
            head, axis, turn = front, UP, -outward
        hinges.append(Hinge(name, head, axis, own + more))
        slide = (outward * .09, (points[:, 1].max() - points[:, 1].min()) * .92) if style == 'SLIDING' else None
        motions.append((name, turn * angle, slide))
    if names:
        notes.append('%d doors' % len(names))

    for role, name, label in (('BOOT', 'Boot', 'boot'), ('BONNET', 'Bonnet', 'bonnet')):
        chosen = [o for o in top_named(objects, role) if o.name not in taken]
        points = points_of(chosen, context)
        if not len(points) or points[:, 0].max() - points[:, 0].min() < .25 * (high[0] - low[0]):
            continue
        # The boot is hinged at its front edge and the bonnet, as on most cars, at its back edge.
        head = edge_middle(points, 1, role == 'BOOT', .04)
        hinges.append(Hinge(name, head, X, chosen))
        motions.append((name, math.radians(65) if role == 'BOOT' else -math.radians(50), None))
        notes.append(label)

    attach(context, rig, hinges)
    for name, turn, slide in motions:
        define_slider(rig, name, 'Opens it: 0 closed, 1 open')
        pose_bone = rig.pose.bones[name]
        if slide is None:
            add_expression_driver(pose_bone, 'rotation_euler', 1, rig, 'v * %.6f' % turn, v=name)
        else:
            to_bone = (rig.matrix_world @ pose_bone.bone.matrix_local).inverted().to_3x3()
            out, back = to_bone @ (X * slide[0]), to_bone @ (Y * slide[1])
            for index in range(3):
                # Out of its frame first, then along the side.
                add_expression_driver(pose_bone, 'location', index, rig,
                                      'min(v * 5, 1) * %.6f + max(v - 0.1, 0) / 0.9 * %.6f' % (out[index], back[index]),
                                      v=name)
    return notes


# --- steering wheel, pedals and gauges -------------------------------------------------------------

def principal_axes(points):
    """Axes of a part from its longest to its thinnest direction, with its middle."""
    middle = points.mean(axis=0)
    _, _, axes = numpy.linalg.svd(points - middle, full_matrices=False)
    return middle, [mathutils.Vector(a) for a in axes]


def towards_driver(axis):
    # The driver faces -Y, so the dials face +Y.
    return axis if axis.y > 0 else -axis


def needle_pivot(obj, points, along, hubs):
    """What a needle turns about: its hub, its origin when that sits near an end, or else its wider end."""
    middle = mathutils.Vector((points.min(axis=0) + points.max(axis=0)) / 2)
    size = numpy.linalg.norm(numpy.ptp(points, axis=0))
    near = min(hubs, key=lambda h: (mathutils.Vector(h) - middle).length, default=None)
    if near is not None and (mathutils.Vector(near) - middle).length < .8 * size:
        return mathutils.Vector(near)
    reach = (points - numpy.array(middle)) @ numpy.array(along)
    half = (reach.max() - reach.min()) / 2
    origin = true_world(obj).translation
    offset = origin - middle
    place = offset.dot(along)
    if (offset - along * place).length < .5 * half and .1 * half < abs(place) < 1.3 * half:
        return origin

    def spread(end):
        chosen = points[reach * end > .6 * half]
        return numpy.ptp(chosen, axis=0).max() if len(chosen) else 0
    return middle + along * half * .9 * (1 if spread(1) >= spread(-1) else -1)


def find_steering_wheel(context, rig, objects):
    """Parts called only 'wheel' that sit together in the cabin, well above the road wheels."""
    everything = points_of(objects, context)
    if not len(everything):
        return []
    low, high = everything.min(axis=0), everything.max(axis=0)
    road = [rig.matrix_world @ b.head_local for b in rig.data.bones if b.name.startswith('DEF-Wheel.')]
    parts = []
    for obj in objects:
        words = set(detection.tokens(obj.name))
        if obj.type not in MESH_TYPES or obj.get(ROLE_KEY) or not words & detection.WHEEL or \
                words & (detection.NOT_A_WHEEL - {'steering'}):
            continue
        points = points_of([obj], context)
        if len(points):
            centre = (points.min(axis=0) + points.max(axis=0)) / 2
            size = numpy.linalg.norm(numpy.ptp(points, axis=0))
            if centre[2] > low[2] + .4 * (high[2] - low[2]) and size < .16 * (high[1] - low[1]) and \
                    all((mathutils.Vector(centre) - w).length > 1.1 * w.z for w in road):
                parts.append((size, centre, obj))
    if not parts:
        return []
    parts.sort(key=lambda p: -p[0])
    size, centre, _ = parts[0]
    if size < .05 * (high[1] - low[1]):
        return []
    return [obj for _, at, obj in parts if numpy.linalg.norm(at - centre) < .6 * size]


def share_needles(context, objects, found):
    """Needles that don't say what they show: the longest is the speedometer, one nearly as long the rev counter."""
    spare = []
    for obj in top_named(objects, 'NEEDLE'):
        points = points_of([obj], context)
        if len(points):
            spare.append((numpy.linalg.norm(numpy.ptp(points, axis=0)), points[:, 0].mean(), obj))
    spare.sort(key=lambda s: -s[0])
    spare = [s for s in spare if s[0] > .55 * spare[0][0]]
    wanted = [role for role in ('NEEDLE_SPEED', 'NEEDLE_REVS') if not found[role]]
    if len(wanted) == 2 and len(spare) > 1 and spare[1][0] > .85 * spare[0][0]:
        # Two alike: revs on the driver's left, speed on the right. The driver faces -Y, so their right is -X.
        spare[:2] = sorted(spare[:2], key=lambda s: s[1])
    for role, (_, _, obj) in zip(wanted, spare):
        found[role] = [obj]
    return bool(wanted and spare)


def set_up_cockpit(context, rig):
    """Steering wheel, pedals and needles, moved by the baked drive. Returns what was set up."""
    objects = body_objects(rig)
    hinges, notes = [], []
    parts = {role: top_named(objects, role) for role in ('STEERING_WHEEL', 'PEDAL_THROTTLE', 'PEDAL_BRAKE',
                                                         'NEEDLE_SPEED', 'NEEDLE_REVS')}
    if not parts['STEERING_WHEEL']:
        parts['STEERING_WHEEL'] = find_steering_wheel(context, rig, objects)
    guessed = share_needles(context, objects, parts)
    hubs = [points_of([o], context) for o in objects if o.type in MESH_TYPES and
            {'needle', 'hub'} <= set(detection.tokens(o.name))]
    hubs = [(p.min(axis=0) + p.max(axis=0)) / 2 for p in hubs if len(p)]
    found = {}
    for role, chosen in parts.items():
        points = points_of(chosen, context)
        if not len(points):
            continue
        if role == 'STEERING_WHEEL':
            # The rim, the widest of its parts, tells the plane it turns in.
            rim = max((points_of([o], context) for o in chosen),
                      key=lambda p: numpy.linalg.norm(numpy.ptp(p, axis=0)) if len(p) else 0)
            _, axes = principal_axes(rim)
            axis = towards_driver(axes[2])
            head = (rim.min(axis=0) + rim.max(axis=0)) / 2
            name = 'Part.SteeringWheel'
        elif role.startswith('PEDAL'):
            head, axis = edge_middle(points, 2, False), X
            name = 'Part.Throttle' if role == 'PEDAL_THROTTLE' else 'Part.Brake'
        else:
            _, axes = principal_axes(points)
            axis = max((towards_driver(a) for a in axes[1:]), key=lambda a: a.y)
            head = needle_pivot(chosen[0], points, axes[0], hubs)
            name = 'Part.Speed' if role == 'NEEDLE_SPEED' else 'Part.Revs'
        found[role] = name
        hinges.append(Hinge(name, head, axis, chosen))
    attach(context, rig, hinges)

    if 'STEERING_WHEEL' in found and 'MCH-Steering' in rig.pose.bones:
        define_slider(rig, 'Steering.ratio', 'Turns of the steering wheel for each turn of the front wheels',
                      value=12.0, low=0.0, high=30.0)
        steering_up = (rig.matrix_world.to_3x3() @ rig.data.bones['MCH-Steering'].matrix_local.to_3x3().col[2]).z
        fcurve = add_expression_driver(rig.pose.bones[found['STEERING_WHEEL']], 'rotation_euler', 1, rig, '0',
                                       ratio='Steering.ratio')
        variable = fcurve.driver.variables.new()
        variable.name = 'steer'
        variable.type = 'TRANSFORMS'
        target = variable.targets[0]
        target.id = rig
        target.bone_target = 'MCH-Steering'
        target.transform_type = 'ROT_Z'
        target.transform_space = 'LOCAL_SPACE'
        # Turning left is counter-clockwise, both seen from above and from the driver's seat.
        fcurve.driver.expression = '%d * steer * ratio' % (1 if steering_up > 0 else -1)
        notes.append('steering wheel')
    pedals = 0
    for role, channel in (('PEDAL_THROTTLE', 'Car.throttle'), ('PEDAL_BRAKE', 'Car.brake')):
        if role in found:
            add_expression_driver(rig.pose.bones[found[role]], 'rotation_euler', 1, rig, 'v * -0.24', v=channel)
            pedals += 1
    if pedals:
        notes.append('%d pedals' % pedals if pedals > 1 else 'a pedal')
    if 'NEEDLE_SPEED' in found:
        define_slider(rig, 'Gauge.speed_max', 'Last speed on the dial, in the unit it shows', 260.0, 1.0, 1000.0)
        define_slider(rig, 'Gauge.speed_zero', 'Degrees to turn the needle back to zero, if it was made pointing '
                      'elsewhere', 0.0, -360.0, 360.0)
        define_slider(rig, 'Gauge.speed_sweep', 'Degrees the needle turns from zero to the last speed', 240.0, 1.0, 360.0)
        add_expression_driver(rig.pose.bones[found['NEEDLE_SPEED']], 'rotation_euler', 1, rig,
                              '-radians(zero + sweep * min(abs(v) / max(top, 1), 1))',
                              v='Car.speed', top='Gauge.speed_max', sweep='Gauge.speed_sweep', zero='Gauge.speed_zero')
        notes.append('speedometer')
    if 'NEEDLE_REVS' in found:
        define_slider(rig, 'Gauge.revs_sweep', 'Degrees the needle turns from zero to the red line', 220.0, 1.0, 360.0)
        define_slider(rig, 'Gauge.revs_zero', 'Degrees to turn the needle back to zero, if it was made pointing '
                      'elsewhere', 0.0, -360.0, 360.0)
        add_expression_driver(rig.pose.bones[found['NEEDLE_REVS']], 'rotation_euler', 1, rig,
                              '-radians(zero + sweep * v)', v='Car.revs', sweep='Gauge.revs_sweep',
                              zero='Gauge.revs_zero')
        notes.append('rev counter')
    if guessed:
        notes[-1] += ' (guessed from the needles: use Mark Part if it is another one)'
    return notes


# --- lights ----------------------------------------------------------------------------------------

def glowing_material(material, role, rig, cache, side=None):
    """A copy of a material with a glow driven by the rig, whatever nodes it is made of."""
    key = (material.name if material else None, role, side)
    if key in cache:
        return cache[key]
    glow_name = {'HEADLIGHT': 'Headlight', 'BRAKE_LIGHT': 'BrakeLight', 'REVERSE_LIGHT': 'ReverseLight',
                 'BLINKER': 'Blinker%s' % ('.' + side if side else '')}[role]
    if material is None:
        copy = bpy.data.materials.new('%s.%s' % (rig.name, glow_name))
    else:
        copy = material.copy()
        copy.name = '%s.%s' % (material.name, glow_name)
    if copy.node_tree is None:
        copy.use_nodes = True
    copy['rigacar_glow'] = role
    tree = copy.node_tree
    output = tree.get_output_node('ALL') or next((n for n in tree.nodes if n.type == 'OUTPUT_MATERIAL'), None) or \
        tree.nodes.new('ShaderNodeOutputMaterial')
    property_name, colour, strength = LAMPS[role]
    emission = tree.nodes.new('ShaderNodeEmission')
    emission.name = emission.label = 'Rigacar Glow'
    emission.inputs['Color'].default_value = (*colour, 1)
    emission.location = output.location + mathutils.Vector((-200, -160))
    surface = output.inputs['Surface']
    if surface.is_linked:
        source = surface.links[0].from_socket
        add = tree.nodes.new('ShaderNodeAddShader')
        add.name = 'Rigacar Add Glow'
        add.location = output.location + mathutils.Vector((-200, 0))
        tree.links.new(source, add.inputs[0])
        tree.links.new(emission.outputs[0], add.inputs[1])
        tree.links.new(add.outputs[0], surface)
    else:
        tree.links.new(emission.outputs[0], surface)
    if role == 'BRAKE_LIGHT':
        add_expression_driver(emission.inputs['Strength'], 'default_value', None, rig,
                              '%.3f * power * max(brake, tail * 0.2)' % strength,
                              brake='Lights.brake', tail='Lights.tail', power='Lights.power')
    elif role == 'BLINKER':
        on = {'L': 'left', 'R': 'right'}.get(side, 'max(left, right)')
        sides = {name: 'Lights.%s' % name for name in ('left', 'right') if name in on}
        add_expression_driver(emission.inputs['Strength'], 'default_value', None, rig,
                              '%.3f * power * %s * (%s < 0.5)' % (strength, on, FLASH), power='Lights.power', **sides,
                              **FLASH_CHANNELS)
    else:
        add_expression_driver(emission.inputs['Strength'], 'default_value', None, rig,
                              '%.3f * power * v' % strength, v=property_name, power='Lights.power')
    cache[key] = copy
    return copy


def lamp_nodes(material):
    """The nodes of a car's own lamp effect that follow the rig."""
    if material is None or material.node_tree is None:
        return []
    return [n for n in material.node_tree.nodes if n.type == 'VALUE' and n.name in LAMP_NODES]


def connect_own_lamps(objects, rig):
    """Connects the lamps that came with an effect of their own to the rig. Returns the channels they follow."""
    cache, used = {}, set()
    for obj in objects:
        for slot in obj.material_slots:
            material = slot.material
            nodes = lamp_nodes(material)
            if not nodes:
                continue
            used.update(n.name for n in nodes)
            if material.get('rigacar_glow'):
                continue
            if material.name not in cache:
                copy = material.copy()
                copy.name = '%s.%s' % (material.name, rig.name)
                copy['rigacar_glow'] = 'OWN'
                for node in lamp_nodes(copy):
                    expression, channels = LAMP_NODES[node.name]
                    add_expression_driver(node.outputs[0], 'default_value', None, rig, expression, **channels)
                cache[material.name] = copy
            slot.link = 'OBJECT'
            slot.material = cache[material.name]
    return used


def define_blinkers(rig):
    define_slider(rig, 'Lights.left', 'Blinkers on the left: 0 off, 1 flashing. Add Blinkers keys them for you')
    define_slider(rig, 'Lights.right', 'Blinkers on the right: 0 off, 1 flashing. Add Blinkers keys them for you')
    define_slider(rig, 'Lights.blink_rate', 'Flashes per second. Real cars flash one to two times', 1.5, .2, 10.0)
    define_slider(rig, 'Lights.blink_start', 'Frame the flashing is counted from', 0.0, -1048574.0, 1048574.0)


def blinker_side(points, middle, width):
    """L or R, or None for one mesh with the lamps of both sides, which can only flash together."""
    low, high = points[:, 0].min(), points[:, 0].max()
    if low < middle - .15 * width and high > middle + .15 * width:
        return None
    return 'L' if (low + high) / 2 > middle else 'R'


# What gives light inside a lamp, and what only holds it.
SOURCES = {'led', 'leds', 'drl', 'bulb', 'bulbs', 'lamp', 'lamps', 'light', 'lights', 'projector', 'proj', 'beam',
           'xenon', 'halogen', 'filament', 'lens'}
HOLDERS = {'box', 'bezel', 'frame', 'wall', 'floor', 'housing', 'barrel', 'case', 'casing', 'base', 'bracket', 'seal',
           'rubber', 'mirror', 'trim', 'ring', 'black', 'dark', 'chrome', 'indicator', 'signal', 'turn', 'amber', 'orange',
           'fog', 'cover', 'glass', 'marker'}


def look_of(material):
    """What a material looks like, as far as its shader says: any of dark, metal, clear and red."""
    look = set()
    if material is None or material.node_tree is None:
        return look
    nodes = material.node_tree.nodes
    shader = next((n for n in nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if shader is not None:
        def plain(name):
            socket = shader.inputs.get(name)
            return None if socket is None or socket.is_linked else socket.default_value
        colour, metallic, clear, alpha = (plain(n) for n in ('Base Color', 'Metallic', 'Transmission Weight', 'Alpha'))
        if (clear or 0) > .5 or (alpha if alpha is not None else 1) < .5:
            look.add('clear')
        if (metallic or 0) > .8:
            look.add('metal')
    else:
        shader = next((n for n in nodes if n.type in {'BSDF_GLASS', 'BSDF_REFRACTION'}), None)
        if shader is None:
            return look
        look.add('clear')
        colour = None if shader.inputs['Color'].is_linked else shader.inputs['Color'].default_value
    if colour is not None:
        red, green, blue = colour[:3]
        if red > .08 and red > 2.2 * max(green, blue):
            look.add('red')
        elif max(red, green, blue) < .03 and 'clear' not in look:
            look.add('dark')
    return look


def shining(context, objects, lamps):
    """Narrows lamps down to what gives the light: not the black housing, nor the clear glass in front of a bulb.
    Yields (role, object, slot numbers)."""
    result = []
    for role in LAMPS:
        slots = [(obj, i) for r, obj, only in lamps if r == role
                 for i in range(len(obj.material_slots)) if only is None or i == only]
        if not slots:
            continue
        chosen = slots
        looks = {(o.name, i): look_of(o.material_slots[i].material) for o, i in slots}
        marked = any(o.get(ROLE_KEY) for o, _ in slots)
        if role == 'BRAKE_LIGHT':
            chosen = [s for s in slots if 'red' in looks[s[0].name, s[1]]] or chosen
        elif role == 'HEADLIGHT' and not marked:
            chosen = lamps_inside(context, objects, [o for o, _ in slots]) or chosen
        if chosen is slots:
            for unwanted in ({'dark', 'metal'}, {'clear'}):
                chosen = [s for s in chosen if not looks[s[0].name, s[1]] & unwanted] or chosen
        by_object = {}
        for obj, index in chosen:
            by_object.setdefault(obj.name, (obj, []))[1].append(index)
        result += [(role, obj, indices) for obj, indices in by_object.values()]
    return result


def lamps_inside(context, objects, headlights):
    """Bulbs, light strips and projector lenses modelled apart, inside the headlights."""
    boxes = []
    for obj in {o.name: o for o in headlights}.values():
        points = points_of([obj], context)
        if len(points):
            low, high = points.min(axis=0), points.max(axis=0)
            pad = .06 * numpy.linalg.norm(high - low)
            boxes.append((low - pad, high + pad))
    result = []
    for obj in objects:
        words = set(detection.tokens(obj.name))
        if not words & SOURCES or words & HOLDERS or role_of(obj) is not None or not obj.material_slots:
            continue
        points = points_of([obj], context)
        if not len(points):
            continue
        low, high = points.min(axis=0), points.max(axis=0)
        if any((low >= a).all() and (high <= b).all() for a, b in boxes):
            for index, slot in enumerate(obj.material_slots):
                named = set(detection.tokens(slot.material.name)) if slot.material else set()
                if not look_of(slot.material) & {'dark', 'metal'} and not named & (HOLDERS - {'glass', 'cover'}):
                    result.append((obj, index))
    return result


def set_up_lights(context, rig, beams=True, beam_power=300.0):
    """Makes the lamps glow and adds headlight beams. Returns what was set up."""
    objects = [o for o in body_objects(rig) if o.type in MESH_TYPES]
    for name, description in (('Lights.head', 'Headlights: 0 off, 1 on'),
                              ('Lights.tail', 'Rear lights: 0 off, 1 on. Braking makes them brighter'),
                              ('Lights.brake', 'Brake lights. Baked with the car physics, or set by hand'),
                              ('Lights.reverse', 'Reversing lights. Baked with the car physics, or set by hand')):
        define_slider(rig, name, description)
    define_slider(rig, 'Lights.power', 'Brightness of every lamp', 1.0, 0.0, 10.0)
    if any(n.name in ('Lights.left', 'Lights.right', 'Lights.flash')
           for o in objects for s in o.material_slots for n in lamp_nodes(s.material)):
        define_blinkers(rig)
    own = connect_own_lamps(objects, rig)

    # Lamps by object first, then by the name of a material on a larger mesh.
    lamps = []
    for obj in objects:
        role = role_of(obj)
        if any(lamp_nodes(s.material) for s in obj.material_slots):
            continue
        if role in LAMPS:
            lamps.append((role, obj, None))
            continue
        if obj.get(ROLE_KEY):
            continue
        for index, slot in enumerate(obj.material_slots):
            material_role = detection.name_role(slot.material.name) if slot.material else None
            if material_role in LAMPS:
                lamps.append((material_role, obj, index))

    cache, counts, places = {}, {}, []
    for role, obj, only in lamps:
        if role == 'HEADLIGHT' and only is None:
            points = points_of([obj], context)
            if len(points):
                places.append((points.min(axis=0) + points.max(axis=0)) / 2)
        if not obj.material_slots and obj.data is not None:
            obj.data.materials.append(None)
    if any(role == 'BLINKER' for role, _, _ in lamps):
        define_blinkers(rig)
        everything = points_of(objects, context)
        car_width = everything[:, 0].max() - everything[:, 0].min()
        wheels = [(rig.matrix_world @ b.head_local).x for b in rig.data.bones if b.name.startswith('DEF-Wheel.')]
        car_middle = sum(wheels) / len(wheels) if wheels else (everything[:, 0].max() + everything[:, 0].min()) / 2
    for role, obj, slots in shining(context, objects, lamps):
        done, side = 0, None
        if role == 'BLINKER':
            points = points_of([obj], context)
            side = blinker_side(points, car_middle, car_width) if len(points) else None
        for index in slots:
            slot = obj.material_slots[index]
            if slot.material is not None and slot.material.get('rigacar_glow'):
                done += slot.material['rigacar_glow'] == role
                continue
            material = glowing_material(slot.material, role, rig, cache, side)
            # On the object, not its mesh: copies of the car sharing the mesh keep their own lamps.
            slot.link = 'OBJECT'
            slot.material = material
            done += 1
        if done:
            counts[role] = counts.get(role, 0) + 1

    notes = []
    if beams:
        guessed = add_beams(context, rig, objects, places, beam_power)
        if guessed:
            notes.append('headlight beams placed by the shape of the car, as no headlights were found')
    for role, label in (('HEADLIGHT', 'headlights'), ('BRAKE_LIGHT', 'brake lights'),
                        ('REVERSE_LIGHT', 'reversing lights'), ('BLINKER', 'blinkers')):
        if counts.get(role) or LAMPS[role][0] in own:
            notes.append(label)
    return notes


def add_beams(context, rig, objects, places, power):
    """A spot light in each headlight. Returns True when their places had to be guessed."""
    points = points_of(objects, context)
    if not len(points):
        return False
    low, high = points.min(axis=0), points.max(axis=0)
    middle = (low[0] + high[0]) / 2
    guessed = True
    spots = {}
    for side, sign in (('L', 1), ('R', -1)):
        # Only lamps at the front: a name can mislead.
        mine = [p for p in places if (p[0] - middle) * sign > .02 * (high[0] - low[0]) and p[1] < (low[1] + high[1]) / 2]
        if mine:
            spots[side] = numpy.mean(mine, axis=0)
            guessed = False
    if guessed and any(p[1] < (low[1] + high[1]) / 2 for p in places):
        # One lamp in the middle, as on a motorcycle, or both lamps in one mesh.
        centre = numpy.mean(places, axis=0)
        width = max(max(o.dimensions) for o in objects if role_of(o) == 'HEADLIGHT')
        guessed = False
        if width > .5 * (high[0] - low[0]):
            spots = {'L': centre + numpy.array((width * .42, 0, 0)), 'R': centre - numpy.array((width * .42, 0, 0))}
        else:
            spots = {'L': centre}
    if guessed:
        half = (high[0] - low[0]) * .33
        height = low[2] + (high[2] - low[2]) * .45
        spots = {'L': numpy.array((middle + half, low[1], height)), 'R': numpy.array((middle - half, low[1], height))}
    for side, place in spots.items():
        name = '%s.Beam.%s' % (rig.name, side)
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != 'LIGHT':
            obj = bpy.data.objects.new(name, bpy.data.lights.new(name, 'SPOT'))
            context.collection.objects.link(obj)
        light = obj.data
        light.spot_size = math.radians(58)
        light.spot_blend = .6
        light.shadow_soft_size = .04
        light.color = (1.0, .95, .86)
        add_expression_driver(light, 'energy', None, rig, '%.3f * power * v' % power, v='Lights.head',
                              power='Lights.power')
        # Just ahead of the nose, so the lamp's own glass does not shade it, and dipped a little.
        location = mathutils.Vector((place[0], low[1] - .03, place[2]))
        direction = mathutils.Vector((0, -1, -.07))
        world = mathutils.Matrix.Translation(location) @ direction.to_track_quat('-Z', 'Y').to_matrix().to_4x4()
        obj.matrix_basis = world
        hang(context, rig, obj, 'DEF-Body', mathutils.Matrix.Identity(4))
    return guessed


def set_up_all(context, rig, style='HINGED', angle=math.radians(62), beams=True):
    car_rig.ensure_physics_channels(rig)
    with RestPose(context, rig):
        notes = set_up_openings(context, rig, style, angle)
        notes += set_up_cockpit(context, rig)
        notes += set_up_lights(context, rig, beams)
    return notes


class OBJECT_OT_carSetUpParts(bpy.types.Operator):
    bl_idname = 'object.car_set_up_parts'
    bl_label = 'Set up doors, lights and dashboard'
    bl_description = ('Finds the doors, boot, bonnet, lights, steering wheel, pedals and gauges of the rigged car by '
                      'their names or marks, and makes them work. What the car does not have is left out')
    bl_options = {'REGISTER', 'UNDO'}

    door_style: bpy.props.EnumProperty(name='Doors', items=DOOR_STYLES, default='HINGED')
    door_angle: bpy.props.FloatProperty(name='Angle', default=math.radians(62), min=0, max=math.radians(120),
                                        subtype='ANGLE', description='How far the doors open')
    beams: bpy.props.BoolProperty(name='Headlight Beams', default=True,
                                  description='Adds a spot light in each headlight. They stay off until you switch '
                                              'the headlights on')

    @classmethod
    def poll(cls, context):
        obj = getattr(context, 'object', None)
        return bool(obj is not None and obj.type == 'ARMATURE' and obj.data.get('Car Rig') and
                    obj.mode in ('OBJECT', 'POSE'))

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop(self, 'door_style')
        row = layout.row()
        row.enabled = self.door_style != 'SLIDING'
        row.prop(self, 'door_angle')
        layout.prop(self, 'beams')

    def execute(self, context):
        rig = context.object
        # Marked parts selected along with the rig may not be attached to it yet.
        loose = [o for o in context.selected_objects if o is not rig and o.get(ROLE_KEY) and
                 o.type in MESH_TYPES and rig not in ancestors(o)]
        if loose:
            with RestPose(context, rig):
                for obj in loose:
                    hang(context, rig, obj, 'DEF-Body', space_of(obj))
                context.view_layer.update()
        notes = set_up_all(context, rig, self.door_style, self.door_angle, self.beams)
        if notes:
            self.report({'INFO'}, 'Set up: %s' % ', '.join(notes))
        else:
            self.report({'WARNING'}, 'No doors, lights or gauges recognised. Select a part and use Mark Part, '
                                     'then run this again')
        return {'FINISHED'}


class ANIM_OT_carBlinkers(bpy.types.Operator):
    bl_idname = 'anim.car_blinkers'
    bl_label = 'Add blinkers'
    bl_description = 'Makes the blinkers of one side flash from one frame to another. Use it once for each bend'
    bl_options = {'REGISTER', 'UNDO'}

    side: bpy.props.EnumProperty(
        name='Side', default='LEFT',
        items=[('LEFT', 'Left', 'Before turning left. The right side is switched off meanwhile'),
               ('RIGHT', 'Right', 'Before turning right. The left side is switched off meanwhile'),
               ('BOTH', 'Hazard Lights', 'Both sides together, as a warning'),
               ('OFF', 'Off', 'Takes the blinkers out of these frames')])
    frame_start: bpy.props.IntProperty(name='From Frame', default=1, description='The first flash starts here')
    frame_end: bpy.props.IntProperty(name='To Frame', default=72, description='The last frame with blinkers')

    @classmethod
    def poll(cls, context):
        obj = getattr(context, 'object', None)
        return bool(obj is not None and obj.type == 'ARMATURE' and obj.data.get('Car Rig') and 'Lights.left' in obj.keys())

    def invoke(self, context, event):
        # Three seconds from the current frame, to begin with.
        scene = context.scene
        self.frame_start = scene.frame_current
        self.frame_end = scene.frame_current + max(1, round(3 * scene.render.fps / scene.render.fps_base)) - 1
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop(self, 'side')
        col = layout.column(align=True)
        col.prop(self, 'frame_start')
        col.prop(self, 'frame_end')

    def execute(self, context):
        if self.frame_end < self.frame_start:
            self.report({'ERROR'}, 'The blinkers would stop before they start. Choose a later To Frame')
            return {'CANCELLED'}
        rig = context.object
        if rig.animation_data is None:
            rig.animation_data_create()
        if rig.animation_data.action is None:
            rig.animation_data.action = bpy.data.actions.new('%sAction' % rig.name)
        self._hold(rig, 'Lights.left', float(self.side in {'LEFT', 'BOTH'}))
        self._hold(rig, 'Lights.right', float(self.side in {'RIGHT', 'BOTH'}))
        if self.side != 'OFF':
            self._hold(rig, 'Lights.blink_start', float(self.frame_start))
        context.scene.frame_set(context.scene.frame_current)
        return {'FINISHED'}

    def _hold(self, rig, name, value):
        """Holds a channel at a value for these frames, and leaves it as it was before and after them."""
        path = '["%s"]' % name
        fcurve = bake_operators.find_rig_fcurve(rig, path)
        keyed = fcurve is not None and len(fcurve.keyframe_points)
        before, after = (fcurve.evaluate(f) if keyed else float(rig[name]) if name == 'Lights.blink_start' else 0.0
                         for f in (self.frame_start - 1, self.frame_end + 1))
        fcurve = fcurve or bake_operators.ensure_fcurve(rig, path, 0, 'Blinkers')
        bake_operators.remove_keyframes(fcurve, self.frame_start - 1, self.frame_end + 1)
        for frame, held in ((self.frame_start - 1, before), (self.frame_start, value), (self.frame_end + 1, after)):
            fcurve.keyframe_points.insert(frame, held, options={'FAST'}).interpolation = 'CONSTANT'
        fcurve.update()


def ancestors(obj):
    result = []
    while obj.parent is not None:
        obj = obj.parent
        result.append(obj)
    return result


def register():
    bpy.utils.register_class(OBJECT_OT_carSetUpParts)
    bpy.utils.register_class(ANIM_OT_carBlinkers)


def unregister():
    bpy.utils.unregister_class(ANIM_OT_carBlinkers)
    bpy.utils.unregister_class(OBJECT_OT_carSetUpParts)
