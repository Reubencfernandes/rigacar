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

"""Automatic set-up: finds a car's wheels and other parts, gathers them for Rigacar and rigs the car.

Nothing is joined and no mesh changes, unless wheels have to be cut out of a mesh they share with the
rest of the car. Parts are gathered under empties, so modifiers, materials and names all stay.
"""

import math

import bmesh
import bpy
import mathutils
import numpy

from . import car_rig
from . import detection
from . import equipment

ROLE_KEY = 'rigacar_role'

WHEEL_ROLES = (
    ('WHEEL_FT_L', 'Front Left Wheel', 'Turns and steers'),
    ('WHEEL_FT_R', 'Front Right Wheel', 'Turns and steers'),
    ('WHEEL_BK_L', 'Back Left Wheel', 'Turns'),
    ('WHEEL_BK_R', 'Back Right Wheel', 'Turns'),
    ('CALIPER', 'Brake Caliper', 'Steers with the nearest wheel without turning'),
)
OTHER_ROLES = (
    ('DOOR', 'Door', 'Opens. Mark everything that moves with it: glass, handle, mirror'),
    ('BOOT', 'Boot Lid', 'Opens at the back'),
    ('BONNET', 'Bonnet', 'Opens at the front'),
    ('HEADLIGHT', 'Headlight', 'Glows and lights the road'),
    ('BRAKE_LIGHT', 'Brake Light', 'Glows when braking'),
    ('REVERSE_LIGHT', 'Reversing Light', 'Glows when reversing'),
    ('BLINKER', 'Blinker', 'Flashes on its side of the car'),
    ('STEERING_WHEEL', 'Steering Wheel', 'Turns with the front wheels'),
    ('PEDAL_THROTTLE', 'Accelerator Pedal', 'Moves with the acceleration'),
    ('PEDAL_BRAKE', 'Brake Pedal', 'Moves with the braking'),
    ('NEEDLE_SPEED', 'Speedometer Needle', 'Shows the speed'),
    ('NEEDLE_REVS', 'Rev Counter Needle', 'Shows the engine speed'),
    ('BODY', 'Part of the Body', 'Moves with the body, whatever its name says'),
    ('NONE', 'Not Marked', 'Back to automatic detection'),
)
ROLE_ITEMS = WHEEL_ROLES + OTHER_ROLES
MESH_TYPES = {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'}


def world_points(obj, depsgraph, limit=20000):
    """World positions of an object's vertices, modifiers included, thinned out on heavy meshes."""
    evaluated = obj.evaluated_get(depsgraph)
    try:
        mesh = evaluated.to_mesh()
    except RuntimeError:
        return numpy.empty((0, 3))
    if mesh is None or not len(mesh.vertices):
        evaluated.to_mesh_clear()
        return numpy.empty((0, 3))
    points = numpy.empty(len(mesh.vertices) * 3, dtype=numpy.float32)
    mesh.vertices.foreach_get('co', points)
    points = points.reshape(-1, 3).astype(numpy.float64)
    evaluated.to_mesh_clear()
    low, high = points.min(axis=0), points.max(axis=0)
    if len(points) > limit:
        # Thinning may drop the outermost vertices, and with them the true size: keep those.
        ends = numpy.concatenate([points.argmin(axis=0), points.argmax(axis=0)])
        points = numpy.concatenate([points[::len(points) // limit + 1], points[ends]])
    matrix = numpy.array(equipment.true_world(obj))
    return points @ matrix[:3, :3].T + matrix[:3, 3]


DIRECTIONS = numpy.array([(math.cos(a), math.sin(a)) for a in numpy.linspace(0, 2 * math.pi, 48, endpoint=False)])


def roundness(points, axis):
    """How round points look along an axis: the smallest reach from their middle over the largest.

    1 for a circle, .92 for an octagon and .71 for a square, whatever the number of vertices.
    """
    flat = numpy.delete(points, axis, axis=1)
    middle = (flat.min(axis=0) + flat.max(axis=0)) / 2
    reach = ((flat - middle) @ DIRECTIONS.T).max(axis=0)
    return float(reach.min() / reach.max()) if reach.max() > 1e-9 else 0.0


def make_part(key, name, points):
    low, high = points.min(axis=0), points.max(axis=0)
    return detection.Part(key, name, tuple(map(float, low)), tuple(map(float, high)),
                          roundness(points, 0), roundness(points, 1))


def loose_pieces(vertex_count, edges):
    """Label of the loose piece each vertex belongs to, by pointer jumping over the edges."""
    labels = numpy.arange(vertex_count)
    if not len(edges):
        return labels
    a, b = edges[:, 0], edges[:, 1]
    while True:
        la, lb = labels[a], labels[b]
        if (la == lb).all():
            return labels
        low, high = numpy.minimum(la, lb), numpy.maximum(la, lb)
        numpy.minimum.at(labels, high, low)
        # Shorten every chain, so even a long strip settles in a few rounds.
        while True:
            shorter = labels[labels]
            if (shorter == labels).all():
                break
            labels = shorter


class VisibleObjects(object):
    """Shows hidden objects for a while: Blender leaves the transforms of hidden ones out of date."""

    def __init__(self, context, objects):
        self.context, self.objects = context, objects

    def __enter__(self):
        self.state = []
        for obj in self.objects:
            hidden = obj.hide_get() if obj.name in self.context.view_layer.objects else False
            self.state.append((obj, obj.hide_viewport, hidden))
            obj.hide_viewport = False
            if hidden:
                obj.hide_set(False)
        self.context.view_layer.update()
        return self

    def __exit__(self, *_):
        for obj, viewport, hidden in self.state:
            obj.hide_viewport = viewport
            if hidden and obj.name in self.context.view_layer.objects:
                obj.hide_set(True)


def with_descendants(objects):
    seen, stack = {}, list(objects)
    while stack:
        obj = stack.pop()
        if obj.name not in seen:
            seen[obj.name] = obj
            stack.extend(obj.children)
    return list(seen.values())


def parent_keeping_place(child, parent):
    """Changes the parent and nothing else: the location, rotation and scale of the child, which may have
    animation or drivers of their own, stay as they are."""
    space = equipment.space_of(child)
    child.parent = parent
    child.parent_type = 'OBJECT'
    child.matrix_parent_inverse = parent.matrix_world.inverted() @ space


def new_empty(context, name, location, size, display='PLAIN_AXES'):
    empty = bpy.data.objects.new(name, None)
    empty.empty_display_type = display
    empty.empty_display_size = size
    context.collection.objects.link(empty)
    empty.location = location
    context.view_layer.update()
    return empty


def free_prefix(wanted):
    """A name for the car whose parts don't clash with those of a car already in the file."""
    prefix, count = wanted, 1
    while any(o.name.startswith(prefix + '.') for o in bpy.data.objects):
        count += 1
        prefix = '%s%d' % (wanted, count)
    return prefix


class OBJECT_OT_carAutoSetup(bpy.types.Operator):
    bl_idname = 'object.car_auto_setup'
    bl_label = 'Rig car automatically'
    bl_description = ('Finds the wheels, brakes, doors, lights and dashboard of the selected car, whatever its parts '
                      'are called, then rigs it. Parts marked with Mark Part are taken as marked')
    bl_options = {'REGISTER', 'UNDO'}

    facing: bpy.props.EnumProperty(
        name='Front', default='AUTO',
        items=[('AUTO', 'Automatic', 'From the names of the parts, or else from the shape of the car'),
               ('-Y', '-Y', 'The car faces -Y, towards you in the front view'),
               ('+Y', '+Y', 'The car faces +Y'), ('-X', '-X', 'The car faces -X'), ('+X', '+X', 'The car faces +X')],
        description='Which way the car faces now. The car is turned to face -Y, as the rig needs')
    on_floor: bpy.props.BoolProperty(name='Stand on the Floor', default=True,
                                     description='Moves the car up or down so its wheels touch the floor (Z = 0)')
    resize: bpy.props.BoolProperty(name='Resize', default=False,
                                   description='Scales the car to a real length. Physics works in metres, so a '
                                               'toy-sized car would bounce and slide like a toy')
    car_length: bpy.props.FloatProperty(name='Length', default=4.5, min=.5, max=40, subtype='DISTANCE',
                                        description='Length of the real car')
    hidden_parts: bpy.props.BoolProperty(name='Hidden Parts Too', default=True,
                                         description='Brings along hidden objects inside the car, which stay hidden')
    extras: bpy.props.BoolProperty(name='Doors, Lights and Dashboard', default=True,
                                   description='Also rigs the doors, boot, bonnet, lights, steering wheel, pedals and '
                                               'gauges it can find')
    car_name: bpy.props.StringProperty(name='Name', default='Car', description='Name of the new rig and its parts')

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and bool(getattr(context, 'selected_objects', None))

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop(self, 'car_name')
        layout.prop(self, 'facing')
        layout.prop(self, 'on_floor')
        layout.prop(self, 'resize')
        row = layout.row()
        row.enabled = self.resize
        row.prop(self, 'car_length')
        layout.prop(self, 'hidden_parts')
        layout.prop(self, 'extras')

    def execute(self, context):
        everything = with_descendants(context.selected_objects)
        problem = self._cannot_rig(everything)
        if problem:
            self.report({'ERROR'}, problem)
            return {'CANCELLED'}
        # Lights and cameras standing around the car are not part of it unless they are attached to it.
        everything = [o for o in everything if o.type not in {'CAMERA', 'LIGHT', 'LIGHT_PROBE', 'SPEAKER'} or o.parent]
        try:
            with VisibleObjects(context, everything):
                rig, notes = self._set_up(context, everything)
        except detection.DetectionError as error:
            self.report({'ERROR'}, '%s.' % error)
            return {'CANCELLED'}
        self.report({'INFO'}, '%s rigged: %s' % (rig.name, ', '.join(notes)))
        return {'FINISHED'}

    @staticmethod
    def _cannot_rig(objects):
        for obj in objects:
            if obj.type == 'ARMATURE' and 'Car Rig' in obj.data:
                return '%s is already a Rigacar rig. Select the parts of a car without one.' % obj.name
        if any(o.library or (o.data and o.data.library) for o in objects):
            return 'The car is linked from another file. Make it local first: Object > Relations > Make Local.'
        meshes = [o for o in objects if o.type in MESH_TYPES]
        if not meshes:
            if any(o.instance_type == 'COLLECTION' for o in objects):
                return 'The car is a collection instance. Use Object > Apply > Make Instances Real first.'
            return 'Select the parts of the car first.'
        skinned = [o for o in meshes if any(m.type == 'ARMATURE' and m.object for m in o.modifiers)]
        if skinned:
            return ('%s is deformed by another armature. Apply or remove its Armature modifier first.'
                    % skinned[0].name)
        return None

    # --- finding the parts

    def _set_up(self, context, everything):
        notes = []
        self._mover = None
        depsgraph = context.evaluated_depsgraph_get()
        parts, roles = [], {}
        for obj in everything:
            if obj.type not in MESH_TYPES:
                continue
            points = world_points(obj, depsgraph)
            if len(points):
                parts.append(make_part(obj.name, obj.name, points))
                if obj.get(ROLE_KEY):
                    roles[obj.name] = obj[ROLE_KEY]

        facing = {'-Y': (0, -1), '+Y': (0, 1), '-X': (-1, 0), '+X': (1, 0)}.get(self.facing)
        try:
            layout = self._detect(parts, roles, facing)
        except detection.DetectionError as first_error:
            # The wheels may be loose pieces of a larger mesh: cut them out and look again.
            cut = self._cut_out_wheels(context, everything)
            if not cut:
                raise first_error
            depsgraph = context.evaluated_depsgraph_get()
            everything.extend(cut)
            known = {o.name: o for o in everything}
            parts = [make_part(o.name, o.name, world_points(o, depsgraph)) for o in known.values()
                     if o.type in MESH_TYPES and len(world_points(o, depsgraph))]
            layout = self._detect(parts, roles, facing)
            notes.append('%d wheels cut out of a shared mesh' % len(cut))

        car = set(p.key for p in detection.without_scenery(parts))
        scenery = {p.key for p in parts} - car
        everything = [o for o in everything if o.name not in scenery]
        if not layout.facing_sure:
            notes.append('front guessed from the shape: choose Front below if it is wrong')

        if self.hidden_parts:
            unseen = self._hidden_neighbours(context, everything, [p for p in parts if p.key in car])
            if unseen:
                everything = everything + unseen
                notes.append('%d hidden parts brought along' % len(unseen))
        scale = self._place(context, everything, layout, [p for p in parts if p.key in car])
        if abs(scale - 1) > 1e-6:
            notes.append('scaled by %.3g' % scale)
        length = self._length([p for p in parts if p.key in car], layout) * scale * \
            (context.scene.unit_settings.scale_length or 1.0)
        if not .9 < length < 30:
            notes.append('it is %.2g m long, so turn on Resize for true physics' % length)

        prefix = free_prefix(self.car_name.strip() or 'Car')
        targets, wheels = self._gather(context, everything, layout, roles, prefix)
        if self._mover is not None:
            bpy.data.objects.remove(self._mover)
            self._mover = None
        rig = self._rig(context, targets, prefix)
        notes.insert(0, '%d wheels' % wheels)
        if self.extras:
            notes += equipment.set_up_all(context, rig)
        return rig, notes

    def _detect(self, parts, roles, facing):
        """Detects the layout, with the wheels marked by hand taking the place of those found by shape."""
        marked = {}
        for part in parts:
            role = roles.get(part.key, '')
            if role.startswith('WHEEL_'):
                marked.setdefault(role, []).append(part)
        candidates = []
        for part in parts:
            role = roles.get(part.key)
            if role and role.startswith('WHEEL_'):
                continue
            if role and role != 'CALIPER':
                # Marked as something else: never a wheel, however round.
                part = part._replace(round_x=0.0, round_y=0.0)
            candidates.append(part)
        if not marked:
            return detection.detect_layout(candidates, facing)

        # Marked wheels say which way the car faces, by themselves.
        def middle(names):
            found = [p for n in names for p in marked.get(n, [])]
            if not found:
                return None
            low, high = detection.union_bounds(found)
            return [(a + b) / 2 for a, b in zip(low, high)]
        front, back = middle(('WHEEL_FT_L', 'WHEEL_FT_R')), middle(('WHEEL_BK_L', 'WHEEL_BK_R'))
        if front and back and facing is None:
            dx, dy = front[0] - back[0], front[1] - back[1]
            facing = (math.copysign(1.0, dx), 0.0) if abs(dx) > abs(dy) else (0.0, math.copysign(1.0, dy))
        # One round part stands for each marked wheel, whatever its shape.
        standing = {}
        for role, found in marked.items():
            low, high = detection.union_bounds(found)
            key = found[0].key
            standing[key] = [p.key for p in found]
            # Marked is marked: a square one stands in as the round wheel it means to be.
            half = max(b - a for a, b in zip(low, high)) / 2
            thin = 0 if high[0] - low[0] < high[1] - low[1] else 1
            middle_of = [(a + b) / 2 for a, b in zip(low, high)]
            candidates.append(detection.Part(
                key, 'wheel', tuple(low[i] if i == thin else middle_of[i] - half for i in range(3)),
                tuple(high[i] if i == thin else middle_of[i] + half for i in range(3)), 1.0, 1.0))
        layout = detection.detect_layout(candidates, facing)
        for axle in layout.axles:
            for side, wheel in axle.items():
                extra = [k for key in wheel.parts if key in standing for k in standing[key] if k != key]
                axle[side] = wheel._replace(parts=wheel.parts + extra)
        return layout

    def _cut_out_wheels(self, context, everything):
        """Separates wheels that are loose pieces of a larger mesh. Returns the new objects."""
        meshes = [o for o in everything if o.type == 'MESH' and len(o.data.polygons)]
        pieces, owners = [], {}
        for obj in meshes:
            mesh = obj.data
            if len(mesh.vertices) > 3000000:
                continue
            edges = numpy.empty(len(mesh.edges) * 2, dtype=numpy.int32)
            mesh.edges.foreach_get('vertices', edges)
            points = numpy.empty(len(mesh.vertices) * 3, dtype=numpy.float32)
            mesh.vertices.foreach_get('co', points)
            matrix = numpy.array(equipment.true_world(obj))
            points = points.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
            # Vertices split along seams, as in imported models, still touch: join pieces sharing a position.
            size = max(float(numpy.ptp(points, axis=0).max()), 1e-9)
            _, same = numpy.unique(numpy.round(points / (size * 1e-6)).astype(numpy.int64), axis=0, return_inverse=True)
            same = same.reshape(-1)
            first = numpy.full(same.max() + 1, len(points))
            numpy.minimum.at(first, same, numpy.arange(len(points)))
            touching = numpy.stack([numpy.arange(len(points)), first[same]], axis=1)
            labels = loose_pieces(len(points), numpy.concatenate([edges.reshape(-1, 2), touching]))
            order = numpy.argsort(labels, kind='stable')
            starts = numpy.flatnonzero(numpy.r_[True, numpy.diff(labels[order]) != 0])
            if len(starts) < 2 or len(starts) > 20000:
                continue
            for group in numpy.split(order, starts[1:]):
                if len(group) < 3:
                    continue
                key = '%s/%d' % (obj.name, labels[group[0]])
                pieces.append(make_part(key, 'piece', points[group]))
                owners[key] = (obj, group)
        if not pieces:
            return []
        others = [make_part(o.name, 'piece', world_points(o, context.evaluated_depsgraph_get()))
                  for o in everything if o.type in MESH_TYPES and
                  not any(owner is o for owner, _ in owners.values()) and
                  len(world_points(o, context.evaluated_depsgraph_get()))]
        try:
            layout = detection.detect_layout(pieces + others)
        except detection.DetectionError:
            return []

        created = []
        for wheel in layout.wheels:
            for keys, kind in ((wheel.parts, 'wheel'), (wheel.brakes, 'caliper')):
                by_owner = {}
                for key in keys:
                    if key in owners:
                        obj, group = owners[key]
                        by_owner.setdefault(obj.name, (obj, []))[1].append(group)
                for obj, groups in by_owner.values():
                    created.append((obj, kind, numpy.concatenate(groups)))
        result = []
        for name in {obj.name for obj, _, _ in created}:
            obj = bpy.data.objects[name]
            result += self._separate(context, obj, [(kind, group) for o, kind, group in created if o is obj])
        return result

    @staticmethod
    def _separate(context, obj, groups):
        """Moves sets of vertices of a mesh to new objects, keeping its UVs, normals and materials."""
        # A mirror modifier would grow a second wheel from each one cut out, and a shared mesh would lose
        # the wheels of the car's copies: work on a mesh of its own, with modifiers applied.
        if obj.modifiers:
            mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(context.evaluated_depsgraph_get()),
                                                   preserve_all_data_layers=True,
                                                   depsgraph=context.evaluated_depsgraph_get())
            if len(mesh.vertices) != len(obj.data.vertices):
                raise detection.DetectionError('The wheels are part of %s, which has modifiers. Apply them first'
                                               % obj.name)
            obj.modifiers.clear()
            obj.data = mesh
        elif obj.data.users > 1:
            obj.data = obj.data.copy()
        created = []
        marker = 'rigacar_cut'
        attribute = obj.data.attributes.new(marker, 'INT', 'POINT')
        values = numpy.zeros(len(obj.data.vertices), dtype=numpy.int32)
        for i, (_, group) in enumerate(groups, 1):
            values[group] = i
        attribute.data.foreach_set('value', values)
        whole = obj.data
        for i, (kind, _) in enumerate(groups, 1):
            piece = obj.copy()
            piece.data = whole.copy()
            piece.name = '%s.%s' % (obj.name, kind)
            for collection in obj.users_collection:
                collection.objects.link(piece)
            bm = bmesh.new()
            bm.from_mesh(piece.data)
            layer = bm.verts.layers.int[marker]
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if v[layer] != i], context='VERTS')
            bm.to_mesh(piece.data)
            bm.free()
            created.append(piece)
        bm = bmesh.new()
        bm.from_mesh(whole)
        layer = bm.verts.layers.int[marker]
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v[layer]], context='VERTS')
        bm.to_mesh(whole)
        bm.free()
        for target in [whole] + [o.data for o in created]:
            found = target.attributes.get(marker)
            if found is not None:
                target.attributes.remove(found)
        context.view_layer.update()
        return created

    # --- preparing the car

    @staticmethod
    def _length(parts, layout):
        low, high = detection.union_bounds(parts)
        along = 1 - layout.axis
        return high[along] - low[along]

    @staticmethod
    def _hidden_neighbours(context, everything, parts):
        """Hidden objects within the car, which the user could not see to select."""
        low, high = detection.union_bounds(parts)
        chosen = {o.name for o in everything}
        result = []
        for obj in context.view_layer.objects:
            if obj.type != 'MESH' or obj.name in chosen or obj.visible_get() or obj.name.startswith('WGT'):
                continue
            world = equipment.true_world(obj)
            corners = [world @ mathutils.Vector(c) for c in obj.bound_box]
            if all(low[i] - .01 <= sum(c[i] for c in corners) / 8 <= high[i] + .01 for i in range(3)) and \
                    max(c.x for c in corners) - min(c.x for c in corners) < 1.05 * (high[0] - low[0]) + .01:
                result.append(obj)
        return result

    def _place(self, context, everything, layout, parts):
        """Turns the car to face -Y, stands it on the floor and scales it. Returns the scale."""
        scale = 1.0
        if self.resize:
            scale = self.car_length / max(self._length(parts, layout), 1e-6)
        # The angle that brings the way it faces onto -Y.
        turn = -math.pi / 2 - math.atan2(layout.facing[1], layout.facing[0])
        centres = [w.centre for w in layout.wheels]
        middle = mathutils.Vector([sum(c) / len(centres) for c in zip(*centres)])
        ground = min(w.centre[2] - w.radius for w in layout.wheels)
        pivot = mathutils.Vector((middle.x, middle.y, ground))
        target = pivot.copy()
        if self.on_floor:
            target.z = 0
        transform = mathutils.Matrix.Translation(target) @ mathutils.Matrix.Rotation(turn, 4, 'Z') @ \
            mathutils.Matrix.Scale(scale, 4) @ mathutils.Matrix.Translation(-pivot)
        self._transform = transform
        names = {o.name for o in everything}
        change = transform - mathutils.Matrix.Identity(4)
        if max(abs(value) for row in change for value in row) > 1e-6:
            # Moved through a parent, as animation or drivers of their own would undo a change to the parts.
            # Every part gets its final parent later.
            self._mover = new_empty(context, 'Rigacar mover', (0, 0, 0), .1)
            for obj in everything:
                if obj.parent is None or obj.parent.name not in names:
                    space = transform @ equipment.space_of(obj)
                    obj.parent = self._mover
                    obj.parent_type = 'OBJECT'
                    obj.matrix_parent_inverse = space
            context.view_layer.update()
        return scale

    def _gather(self, context, everything, layout, roles, prefix):
        """Hangs the parts on one empty per wheel, caliper and body. Returns (empties to rig, number of wheels)."""
        known = {o.name: o for o in everything}
        transform = self._transform
        scale = transform.to_scale().x
        targets, assigned, wheels = [], set(), 0

        def gather(name, centre, radius, keys):
            empty = new_empty(context, '%s.%s' % (prefix, name), centre, radius * .3)
            for key in keys:
                parent_keeping_place(known[key], empty)
                assigned.add(key)
            targets.append(empty)
            return empty

        calipers = [name for name, role in roles.items() if role == 'CALIPER' and name in known]
        for axles, position in zip(detection.split_axles(layout.axles), ('Ft', 'Bk')):
            for index, axle in enumerate(axles):
                extra = '' if index == 0 else '.%03d' % index
                for side, wheel in axle.items():
                    centre = transform @ mathutils.Vector(wheel.centre)
                    radius = wheel.radius * scale
                    # A wheel on the centre line is rigged as the left one, beside a right one with nothing on it.
                    suffix = '%s.%s%s' % (position, 'L' if side == 'C' else side, extra)
                    brakes = list(wheel.brakes)
                    for name in list(calipers):
                        near = mathutils.Vector(equipment.true_world(known[name]) @ mathutils.Vector(
                            [sum(c) / 8 for c in zip(*known[name].bound_box)]))
                        if (near - centre).length < 1.2 * radius:
                            brakes.append(name)
                            calipers.remove(name)
                    brakes = list(dict.fromkeys(brakes))
                    gather('Wheel.' + suffix, centre, radius, [k for k in wheel.parts if k not in brakes])
                    wheels += 1
                    if brakes:
                        gather('WheelBrake.' + suffix, centre, radius, brakes)
                    if side == 'C':
                        gather('Wheel.' + suffix.replace('.L', '.R', 1), centre - mathutils.Vector((radius * .2, 0, 0)),
                               radius, [])

        # What hangs from a wheel without being part of it goes back to the body, with everything else.
        rest = [o for o in everything if o.name not in assigned]
        points = [world @ mathutils.Vector(c) for o, world in ((o, equipment.true_world(o)) for o in rest
                                                               if o.type in MESH_TYPES) for c in o.bound_box]
        if points:
            middle = mathutils.Vector([(min(c) + max(c)) / 2 for c in zip(*points)])
        else:
            middle = sum((t.matrix_world.translation for t in targets), mathutils.Vector()) / len(targets)
        body = new_empty(context, '%s.Body' % prefix, middle, .3)
        for obj in rest:
            if obj.parent is None or obj.parent.name not in known or obj.parent.name in assigned:
                parent_keeping_place(obj, body)
        targets.append(body)
        context.view_layer.update()
        return targets, wheels

    @staticmethod
    def _rig(context, targets, prefix):
        for obj in list(context.selected_objects):
            obj.select_set(False)
        for obj in targets:
            obj.select_set(True)
        context.view_layer.objects.active = targets[-1]
        cursor = context.scene.cursor.matrix.copy()
        context.scene.cursor.matrix = mathutils.Matrix.Identity(4)
        try:
            bpy.ops.object.armature_car_deformation_rig('EXEC_DEFAULT')
            rig = context.object
            bpy.ops.pose.car_animation_rig_generate('EXEC_DEFAULT')
            bpy.ops.object.mode_set(mode='OBJECT')
        finally:
            context.scene.cursor.matrix = cursor
        rig.name = '%s Rig' % prefix
        rig.show_in_front = True
        for obj in targets:
            obj.hide_set(True)
        return rig


class OBJECT_OT_carMarkPart(bpy.types.Operator):
    bl_idname = 'object.car_mark_part'
    bl_label = 'Mark part'
    bl_description = ('Says what the selected objects are, for parts Rigacar cannot recognise. In Edit mode it cuts out '
                      'the selected faces first, for a car made of one mesh; lamps stay in place with their own material')
    bl_options = {'REGISTER', 'UNDO'}

    role: bpy.props.EnumProperty(name='Part', items=ROLE_ITEMS, default='DOOR')

    @classmethod
    def poll(cls, context):
        return context.mode in {'OBJECT', 'EDIT_MESH'} and bool(getattr(context, 'selected_objects', None) or
                                                                context.mode == 'EDIT_MESH')

    def execute(self, context):
        if context.mode == 'EDIT_MESH':
            objects = self._cut_out(context)
            if not objects:
                self.report({'ERROR'}, 'Select the faces of the part first')
                return {'CANCELLED'}
        else:
            objects = [o for o in context.selected_objects if o.type in MESH_TYPES]
        if not objects:
            self.report({'ERROR'}, 'Select mesh objects to mark')
            return {'CANCELLED'}
        for obj in objects:
            if self.role == 'NONE':
                if ROLE_KEY in obj:
                    del obj[ROLE_KEY]
            else:
                obj[ROLE_KEY] = self.role
        label = next(item[1] for item in ROLE_ITEMS if item[0] == self.role)
        self.report({'INFO'}, '%d objects marked: %s' % (len(objects), label))
        return {'FINISHED'}

    @staticmethod
    def _cut_out(context):
        before = set(o.name for o in bpy.data.objects)
        for obj in context.objects_in_mode_unique_data:
            obj.update_from_editmode()
        if not any(p.select for o in context.objects_in_mode_unique_data for p in o.data.polygons):
            return []
        bpy.ops.mesh.separate(type='SELECTED')
        bpy.ops.object.mode_set(mode='OBJECT')
        return [o for o in bpy.data.objects if o.name not in before]


classes = (OBJECT_OT_carAutoSetup, OBJECT_OT_carMarkPart)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
