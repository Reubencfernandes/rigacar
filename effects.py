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

"""Tyre marks, smoke and dust, made from what the physics bake found each tyre doing.

Both are plain objects: a mesh of ribbons, and a cloud of points that geometry nodes turn into puffs.
They follow the timeline by themselves, so they render on a farm without this add-on.
"""

import math
import random

import bpy
import mathutils

from . import car_rig
from . import physics
from .bake_operators import default_bake_frame_range, find_rig_fcurve, frames_per_second

MARKS_KEY = 'rigacar_marks'
SMOKE_KEY = 'rigacar_smoke'

# What loose or burning rubber throws up on each surface:
#   kind, colour, share thrown up by speed alone (nothing needs to slide on loose ground)
SURFACE_CLOUDS = {
    'ASPHALT': ('SMOKE', (.78, .79, .82), 0.0),
    'WET': ('SPRAY', (.72, .77, .82), .8),
    'GRAVEL': ('DUST', (.55, .50, .43), .45),
    'DIRT': ('DUST', (.47, .35, .23), .7),
    'MUD': ('CLODS', (.05, .031, .018), .35),
    'SAND': ('DUST', (.72, .58, .39), .6),
    'SNOW': ('DUST', (.93, .95, .98), .6),
    'ICE': ('SPRAY', (.85, .92, .97), .1),
    'CUSTOM': ('SMOKE', (.78, .79, .82), 0.0),
}
# On soft ground a wheel leaves a track wherever it rolls.
SURFACE_TRACKS = {'MUD', 'SAND', 'SNOW', 'DIRT', 'GRAVEL'}
SURFACE_MARK_COLOURS = {'MUD': (.05, .032, .02), 'SAND': (.42, .33, .21), 'SNOW': (.55, .62, .70),
                        'DIRT': (.16, .11, .07), 'GRAVEL': (.22, .2, .17), 'ICE': (.75, .85, .92)}

KINDS = (
    ('AUTO', 'From the Surface', 'Smoke on asphalt, spray on wet roads, dust on dirt and sand, clods on mud'),
    ('SMOKE', 'Tyre Smoke', 'Rises and spreads, only where a tyre slides'),
    ('DUST', 'Dust', 'Hangs low and spreads wide'),
    ('SPRAY', 'Water Spray', 'Fine and short-lived'),
    ('CLODS', 'Mud and Stones', 'Small lumps thrown back that fall to the ground'),
)
# kind: (rise in m/s, falls with gravity, growth over its life, backward throw, soft edge)
KIND_MOTION = {'SMOKE': (.55, False, 3.2, .12, 1.0), 'DUST': (.28, False, 3.6, .10, 1.0),
               'SPRAY': (.9, True, 2.2, .30, 1.0), 'CLODS': (2.3, True, 1.0, .32, 0.0)}


def material_inputs(settings, context):
    """Colours and strengths change the finished effect at once; shapes wait for Update Effects."""
    rig = settings.id_data
    marks, smoke = find_effect(rig, MARKS_KEY), find_effect(rig, SMOKE_KEY)
    if marks is not None and marks.active_material:
        set_value(marks.active_material, 'Mark Colour', (*settings.marks_colour, 1))
        set_value(marks.active_material, 'Mark Opacity', settings.marks_opacity)
        set_value(marks.active_material, 'Mark Softness', settings.marks_softness)
        set_value(marks.active_material, 'Mark Tread', settings.marks_tread)
        set_value(marks.active_material, 'Mark Fade', settings.marks_fade * frames_per_second(context.scene))
    if smoke is not None and smoke.active_material:
        set_value(smoke.active_material, 'Puff Colour', (*settings.smoke_colour, 1))
        set_value(smoke.active_material, 'Puff Density', settings.smoke_density)


def set_value(material, label, value):
    node = material.node_tree.nodes.get(label)
    if node is not None:
        node.outputs[0].default_value = value


def show_effects(settings, _context):
    """The switches hide an effect that exists; making a missing one is Update Effects' job."""
    for key, shown in ((MARKS_KEY, settings.marks_on), (SMOKE_KEY, settings.smoke_on)):
        obj = find_effect(settings.id_data, key)
        if obj is not None:
            obj.hide_viewport = obj.hide_render = not shown


class RigacarEffects(bpy.types.PropertyGroup):
    surface: bpy.props.StringProperty(default='ASPHALT', options={'HIDDEN'})

    marks_on: bpy.props.BoolProperty(name='Tyre Marks', default=False, update=show_effects,
                                     description='Marks on the ground where the tyres slide, spin or lock')
    marks_wheels: bpy.props.EnumProperty(
        name='Wheels', default='ALL',
        items=[('ALL', 'All Wheels', 'Every tyre can leave a mark'), ('FRONT', 'Front Wheels', 'Only the front tyres'),
               ('REAR', 'Back Wheels', 'Only the back tyres')])
    marks_style: bpy.props.EnumProperty(
        name='Where', default='AUTO',
        items=[('AUTO', 'From the Surface', 'Skid marks on hard ground, continuous tracks on soft ground'),
               ('SKIDS', 'Where Tyres Slide', 'Only where a tyre slides, spins or locks'),
               ('TRACKS', 'Everywhere', 'A track wherever a wheel rolls, darker where it slides')])
    marks_auto_colour: bpy.props.BoolProperty(name='Match the Surface', default=True,
                                              description='Black rubber on asphalt, dark mud on mud, and so on')
    marks_colour: bpy.props.FloatVectorProperty(name='Colour', subtype='COLOR', min=0, max=1, size=3,
                                                default=(.012, .012, .013), update=material_inputs)
    marks_opacity: bpy.props.FloatProperty(name='Darkness', min=0, max=1, default=.85, subtype='FACTOR',
                                           update=material_inputs)
    marks_width: bpy.props.FloatProperty(name='Width', min=.1, max=3, default=.9, subtype='FACTOR',
                                         description='Width of a mark, as a share of its tyre')
    marks_start: bpy.props.FloatProperty(name='Starts At', min=0, max=20, default=.9, unit='VELOCITY',
                                         description='How fast a tyre must scrub over the ground to leave a mark. '
                                                     'Lower marks sooner')
    marks_softness: bpy.props.FloatProperty(name='Soft Edges', min=0, max=1, default=.35, subtype='FACTOR',
                                            update=material_inputs)
    marks_tread: bpy.props.FloatProperty(name='Tread', min=0, max=1, default=.4, subtype='FACTOR',
                                         update=material_inputs, description='How much the grooves of the tyre show')
    marks_fade: bpy.props.FloatProperty(name='Fade After', min=0, max=600, default=0, update=material_inputs,
                                        description='Seconds until a mark has faded away. 0 keeps marks for good')

    smoke_on: bpy.props.BoolProperty(name='Smoke and Dust', default=False, update=show_effects,
                                     description='Smoke, dust, spray or mud thrown up by the tyres')
    smoke_kind: bpy.props.EnumProperty(name='Kind', items=KINDS, default='AUTO')
    smoke_auto_colour: bpy.props.BoolProperty(name='Match the Surface', default=True,
                                              description='Grey smoke on asphalt, brown dust on dirt, and so on')
    smoke_colour: bpy.props.FloatVectorProperty(name='Colour', subtype='COLOR', min=0, max=1, size=3,
                                                default=(.78, .79, .82), update=material_inputs)
    smoke_amount: bpy.props.FloatProperty(name='Amount', min=0, max=10, default=1, description='How many puffs')
    smoke_density: bpy.props.FloatProperty(name='Thickness', min=0, max=1, default=.35, subtype='FACTOR',
                                           update=material_inputs, description='How much each puff hides')
    smoke_size: bpy.props.FloatProperty(name='Size', min=.05, max=10, default=1, description='Size of the puffs')
    smoke_life: bpy.props.FloatProperty(name='Lasts', min=.1, max=20, default=1.6,
                                        description='Seconds until a puff has dissolved')
    smoke_start: bpy.props.FloatProperty(name='Starts At', min=0, max=30, default=2.5, unit='VELOCITY',
                                         description='How fast a tyre must scrub over the ground to smoke')
    smoke_seed: bpy.props.IntProperty(name='Seed', min=0, default=0, description='Changes the pattern of the puffs')


def find_effect(rig, key):
    """The rig's effect object. Found by a pointer, so it can be renamed."""
    obj = rig.get(key)
    return obj if isinstance(obj, bpy.types.Object) and obj.name in bpy.data.objects else None


def remove_effect(rig, key):
    obj = find_effect(rig, key)
    if key in rig.keys():
        del rig[key]
    if obj is None:
        return False
    data, materials = obj.data, [s.material for s in obj.material_slots if s.material]
    groups = [m.node_group for m in obj.modifiers if m.type == 'NODES' and m.node_group]
    bpy.data.objects.remove(obj)
    if data.users == 0:
        bpy.data.meshes.remove(data)
    for group in groups:
        if group.users == 0:
            bpy.data.node_groups.remove(group)
    for material in materials:
        if material.users == 0:
            bpy.data.materials.remove(material)
    return True


def slip_property(suffix):
    return 'Tyre.slip.%s' % suffix


def is_baked(rig):
    return any(find_rig_fcurve(rig, '["%s"]' % slip_property(s)) is not None for s in car_rig.wheel_suffixes(rig))


# --- what the tyres do -----------------------------------------------------------------------------

class TyrePath(object):
    """One wheel's contact with the ground, frame by frame, in scene units and world space."""

    def __init__(self, suffix, width, radius):
        self.suffix, self.width, self.radius = suffix, width, radius
        self.points, self.axes, self.slips = [], [], []


def wheel_sizes(context, rig):
    """(width, radius) of every tyre, measured from the car's own wheels in the rest pose."""
    position = rig.data.pose_position
    rig.data.pose_position = 'REST'
    context.view_layer.update()
    sizes = {}
    try:
        for suffix in car_rig.wheel_suffixes(rig):
            bone = rig.data.bones.get('MCH-Wheel.%s' % suffix)
            scale = rig.matrix_world.to_scale().x
            radius = abs(bone.head_local.z) * scale if bone else .3
            width = radius * .65
            for child in rig.children:
                if child.parent_type == 'BONE' and child.parent_bone == 'DEF-Wheel.%s' % suffix:
                    xyz = car_rig.object_bounds_xyz(child)
                    if xyz is not None and xyz[1] > xyz[0]:
                        # Across the car as it stands; the rig may be turned about Z.
                        side = (rig.matrix_world.to_3x3() @ mathutils.Vector((1, 0, 0))).normalized()
                        width = abs(side.x) * (xyz[1] - xyz[0]) + abs(side.y) * (xyz[3] - xyz[2])
                        radius = (xyz[5] - xyz[4]) / 2
                    break
            # A wheel's bounds include hubs and discs that stick out of the tyre.
            sizes[suffix] = (min(width, radius * 1.1), radius)
    finally:
        rig.data.pose_position = position
        context.view_layer.update()
    return sizes


def sample_tyres(context, rig, frames):
    scene = context.scene
    sizes = wheel_sizes(context, rig)
    # With no ground mesh to follow, the road is the plane the car was set down on, which the Root bone carries along.
    # A radius below the hub would be under it: tyres stand a little flattened, and sink into soft ground.
    root = rig.data.bones.get('Root')
    floor = root.matrix_local.inverted() if root is not None and ground_of(rig) is None else None
    paths = {s: TyrePath(s, *sizes[s]) for s in sizes}
    curves = {s: find_rig_fcurve(rig, '["%s"]' % slip_property(s)) for s in sizes}
    current = scene.frame_current
    try:
        for frame in frames:
            scene.frame_set(frame)
            evaluated = rig.evaluated_get(context.evaluated_depsgraph_get())
            for suffix, path in paths.items():
                matrix = evaluated.matrix_world @ evaluated.pose.bones['MCH-Wheel.%s' % suffix].matrix
                axis = matrix.col[0].xyz.normalized()
                # Straight down the wheel, whichever way it leans.
                down = mathutils.Vector((0, 0, -1))
                down = (down - axis * down.dot(axis)).normalized()
                point = matrix.translation + down * path.radius
                if floor is not None:
                    point = on_plane(point, evaluated.matrix_world @ evaluated.pose.bones['Root'].matrix @ floor)
                path.points.append(point)
                path.axes.append(axis)
                path.slips.append(curves[suffix].evaluate(frame) if curves[suffix] else 0.0)
    finally:
        scene.frame_set(current)
    return paths


def on_plane(point, plane):
    """The spot of a plane, given as the matrix of its XY plane, straight above or below a point."""
    normal = plane.col[2].xyz.normalized()
    if abs(normal.z) < .1:
        return point
    return mathutils.Vector((point.x, point.y, point.z - (point - plane.translation).dot(normal) / normal.z))


def ground_of(rig):
    for sensor in car_rig.enumerate_ground_sensors(rig.pose.bones):
        constraint = sensor.constraints.get('Ground projection')
        if constraint is not None and constraint.target is not None:
            return constraint.target
    return None


class Ground(object):
    """Drops points onto the ground mesh the car follows, or leaves them alone on the flat floor."""

    def __init__(self, context, rig, reach):
        self.target = ground_of(rig)
        self.reach = reach
        if self.target is not None:
            self.evaluated = self.target.evaluated_get(context.evaluated_depsgraph_get())
            self.world = self.target.matrix_world.copy()
            self.local = self.world.inverted()

    def drop(self, point):
        if self.target is None:
            return point
        start = self.local @ (point + mathutils.Vector((0, 0, self.reach)))
        end = self.local @ (point - mathutils.Vector((0, 0, self.reach)))
        hit, location, _, _ = self.evaluated.ray_cast(start, (end - start).normalized(), distance=(end - start).length)
        return self.world @ location if hit else point


def catmull(a, b, c, d, t):
    return .5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)


# --- tyre marks ------------------------------------------------------------------------------------

def build_marks(context, rig, paths, frames):
    settings = rig.rigacar
    unit = context.scene.unit_settings.scale_length or 1.0
    track = settings.marks_style == 'TRACKS' or (settings.marks_style == 'AUTO' and settings.surface in SURFACE_TRACKS)
    vertices, faces, strengths, births, coordinates = [], [], [], [], []
    ground = None
    substeps = 4
    for path in paths.values():
        if (settings.marks_wheels == 'FRONT' and not path.suffix.startswith('Ft')) or \
                (settings.marks_wheels == 'REAR' and not path.suffix.startswith('Bk')):
            continue
        ground = ground or Ground(context, rig, path.radius)
        count = len(path.points)
        rows, travelled, last = [], 0.0, None
        for i in range(count - 1):
            a, b, c, d = (path.points[max(0, min(count - 1, k))] for k in (i - 1, i, i + 1, i + 2))
            for step in range(substeps + (1 if i == count - 2 else 0)):
                t = step / substeps
                point = catmull(a, b, c, d, t)
                axis = path.axes[i].lerp(path.axes[i + 1], t)
                slip = path.slips[i] + (path.slips[i + 1] - path.slips[i]) * t
                strength = physics.slip_intensity(slip, settings.marks_start, settings.marks_start * 3 + .6)
                if track:
                    strength = .45 + .55 * strength
                if last is not None:
                    moved = (point - last).length
                    if moved < .04 * path.width:
                        # Spinning or standing on the spot: one row, as dark as it gets.
                        rows[-1][2] = max(rows[-1][2], strength)
                        continue
                    travelled += moved
                rows.append([point, axis, strength, frames[i] + t * (frames[i + 1] - frames[i]), travelled])
                last = point

        previous = None
        lift = .004 / unit + path.width * .004
        for k, (point, axis, strength, birth, distance) in enumerate(rows):
            near = [rows[n][2] for n in (k - 1, k + 1) if 0 <= n < len(rows)]
            if strength <= .003 and max(near, default=0) <= .003:
                previous = None
                continue
            ahead, behind = rows[min(k + 1, len(rows) - 1)][0], rows[max(k - 1, 0)][0]
            travel = ahead - behind
            travel.z = 0
            if travel.length < 1e-9:
                previous = None
                continue
            travel.normalize()
            across = mathutils.Vector((-travel.y, travel.x, 0))
            flat_axis = mathutils.Vector((axis.x, axis.y, 0))
            facing = min(1.0, abs(flat_axis.normalized().dot(across))) if flat_axis.length > 1e-6 else 1.0
            # A tyre sliding sideways drags the length of its contact patch, not its width.
            patch = path.radius * .42
            half = settings.marks_width / 2 * (path.width * facing + patch * math.sqrt(1 - facing * facing))
            index = len(vertices)
            for side in (-1, 1):
                corner = ground.drop(point + across * half * side)
                vertices.append((corner.x, corner.y, corner.z + lift))
                strengths.append(strength)
                births.append(birth)
                coordinates.append(((side + 1) / 2, distance / max(path.width, 1e-6)))
            if previous is not None:
                faces.append((previous, index, index + 1, previous + 1))
            previous = index

    remove_effect(rig, MARKS_KEY)
    if not faces:
        return None
    mesh = bpy.data.meshes.new('%s Tyre Marks' % rig.name)
    mesh.from_pydata(vertices, [], faces)
    for name, values in (('strength', strengths), ('birth', births)):
        mesh.attributes.new(name, 'FLOAT', 'POINT').data.foreach_set('value', values)
    layer = mesh.uv_layers.new(name='UVMap')
    layer.data.foreach_set('uv', [c for loop in mesh.loops for c in coordinates[loop.vertex_index]])
    mesh.update()
    if mesh.polygons[0].normal.z < 0:
        mesh.flip_normals()
    obj = bpy.data.objects.new(mesh.name, mesh)
    context.scene.collection.objects.link(obj)
    if settings.marks_auto_colour:
        settings['marks_colour'] = SURFACE_MARK_COLOURS.get(settings.surface, (.012, .012, .013))
    mesh.materials.append(marks_material(context, settings, mesh.name))
    obj.visible_shadow = False
    obj.hide_select = True
    rig[MARKS_KEY] = obj
    return obj


class Nodes(object):
    """Shorthand to build node trees."""

    def __init__(self, tree):
        self.tree = tree
        self.count = 0

    def add(self, kind, label=None, **values):
        node = self.tree.nodes.new(kind)
        node.location = ((self.count % 9) * 190 - 900, -(self.count // 9) * 230)
        self.count += 1
        if label:
            node.name = node.label = label
        for key, value in values.items():
            setattr(node, key, value)
        return node

    def link(self, source, target):
        self.tree.links.new(source, target)

    def value(self, label, value):
        node = self.add('ShaderNodeValue', label)
        node.outputs[0].default_value = value
        return node.outputs[0]

    def math(self, operation, *inputs, clamp=False):
        node = self.add('ShaderNodeMath', operation=operation, use_clamp=clamp)
        for socket, value in zip(node.inputs, inputs):
            if isinstance(value, (int, float)):
                socket.default_value = value
            else:
                self.link(value, socket)
        return node.outputs[0]

    def attribute(self, name):
        return self.add('ShaderNodeAttribute', attribute_name=name).outputs['Fac']


def see_through(material):
    """Blended transparency in Eevee, by its name in each version of Blender."""
    if hasattr(material, 'surface_render_method'):
        material.surface_render_method = 'BLENDED'
    elif hasattr(material, 'blend_method'):
        material.blend_method = 'BLEND'
        material.shadow_method = 'NONE'
    if hasattr(material, 'use_transparency_overlap'):
        material.use_transparency_overlap = True


def marks_material(context, settings, name):
    material = bpy.data.materials.new(name)
    if material.node_tree is None:
        material.use_nodes = True
    see_through(material)
    material.diffuse_color = (*settings.marks_colour, settings.marks_opacity)
    tree = material.node_tree
    tree.nodes.clear()
    n = Nodes(tree)
    colour = n.add('ShaderNodeRGB', 'Mark Colour')
    colour.outputs[0].default_value = (*settings.marks_colour, 1)
    opacity = n.value('Mark Opacity', settings.marks_opacity)
    softness = n.value('Mark Softness', settings.marks_softness)
    tread = n.value('Mark Tread', settings.marks_tread)
    fade = n.value('Mark Fade', settings.marks_fade * frames_per_second(context.scene))
    now = n.add('ShaderNodeValue', 'Frame')
    now.outputs[0].driver_add('default_value').driver.expression = 'frame'

    uv = n.add('ShaderNodeUVMap', uv_map='UVMap')
    split = n.add('ShaderNodeSeparateXYZ')
    n.link(uv.outputs[0], split.inputs[0])
    age = n.math('SUBTRACT', now.outputs[0], n.attribute('birth'))
    shown = n.math('GREATER_THAN', age, -.001)
    fading = n.math('SUBTRACT', 1.0, n.math('DIVIDE', age, n.math('MAXIMUM', fade, .001)), clamp=True)
    kept = n.math('MAXIMUM', fading, n.math('LESS_THAN', fade, .001))
    # 0 at the edges of the ribbon, 1 along its middle.
    middle = n.math('SUBTRACT', 1.0, n.math('ABSOLUTE', n.math('SUBTRACT', n.math('MULTIPLY', split.outputs[0], 2.0), 1.0)))
    edge = n.math('DIVIDE', middle, n.math('MAXIMUM', softness, .01), clamp=True)
    # Four ribs along the tyre.
    ribs = n.math('ABSOLUTE', n.math('SINE', n.math('MULTIPLY', split.outputs[0], math.pi * 4)))
    grooves = n.math('SUBTRACT', 1.0, n.math('MULTIPLY', tread, n.math('LESS_THAN', ribs, .35)))
    noise = n.add('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 7.0
    noise.inputs['Detail'].default_value = 5.0
    geometry = n.add('ShaderNodeNewGeometry')
    n.link(geometry.outputs['Position'], noise.inputs['Vector'])
    worn = n.math('ADD', .62, n.math('MULTIPLY', noise.outputs[0], .7), clamp=True)
    alpha = n.math('MULTIPLY', n.attribute('strength'), opacity)
    for factor in (shown, kept, edge, grooves, worn):
        alpha = n.math('MULTIPLY', alpha, factor, clamp=True)

    shader = n.add('ShaderNodeBsdfPrincipled')
    n.link(colour.outputs[0], shader.inputs['Base Color'])
    n.link(alpha, shader.inputs['Alpha'])
    shader.inputs['Roughness'].default_value = .95
    # A film on the road, not a surface of its own: no highlights.
    specular = shader.inputs.get('Specular IOR Level') or shader.inputs.get('Specular')
    specular.default_value = 0
    output = n.add('ShaderNodeOutputMaterial')
    n.link(shader.outputs[0], output.inputs[0])
    return material


# --- smoke and dust --------------------------------------------------------------------------------

def cloud_kind(settings):
    kind, colour, by_speed = SURFACE_CLOUDS.get(settings.surface, SURFACE_CLOUDS['ASPHALT'])
    if settings.smoke_kind != 'AUTO':
        by_speed = {'SMOKE': 0.0, 'DUST': .6, 'SPRAY': .7, 'CLODS': .3}[settings.smoke_kind]
        kind = settings.smoke_kind
    return kind, colour, by_speed


def build_smoke(context, rig, paths, frames):
    settings = rig.rigacar
    scene = context.scene
    fps = frames_per_second(scene)
    unit = scene.unit_settings.scale_length or 1.0
    kind, colour, by_speed = cloud_kind(settings)
    rise, falls, _, throw, _ = KIND_MOTION[kind]
    # Puffs a second from one tyre at full tilt.
    rate = {'SMOKE': 64, 'DUST': 56, 'SPRAY': 60, 'CLODS': 90}[kind] * settings.smoke_amount
    rng = random.Random(settings.smoke_seed)
    puffs = []
    ground_lift = .02 / unit
    for path in paths.values():
        velocities = physics.vector_derivative([tuple(p) for p in path.points], 1.0 / fps)
        owed = 0.0
        for i in range(len(path.points) - 1):
            velocity = mathutils.Vector(velocities[i])
            speed = velocity.length * unit
            strength = physics.slip_intensity(path.slips[i], settings.smoke_start, settings.smoke_start * 3 + 1)
            strength = max(strength, by_speed * physics.slip_intensity(speed, 3, 22))
            owed += rate * strength / fps
            while owed >= 1:
                owed -= 1
                t = rng.random()
                point = path.points[i].lerp(path.points[i + 1], t)
                sideways = mathutils.Vector((rng.gauss(0, 1), rng.gauss(0, 1), 0)) * (.25 / unit)
                # Carried along by the air behind the car, less than the car itself moves.
                drift = velocity * ((.16 if kind != 'CLODS' else .45) * rng.uniform(.6, 1.2) - throw)
                up = rise * rng.uniform(.5, 1.4) / unit
                if kind == 'CLODS':
                    up *= .6 + speed / 16
                motion = drift + sideways * (1.0 if kind != 'CLODS' else 2.5) + mathutils.Vector((0, 0, up))
                offset = path.axes[i] * rng.uniform(-.4, .4) * path.width
                size = {'SMOKE': .26, 'DUST': .30, 'SPRAY': .16, 'CLODS': .021}[kind] / unit
                size *= settings.smoke_size * rng.uniform(.6, 1.6)
                life = settings.smoke_life * {'SMOKE': 1, 'DUST': 1.3, 'SPRAY': .45, 'CLODS': .7}[kind]
                puffs.append((point + offset + mathutils.Vector((0, 0, ground_lift + size * (.35 if size > .05 else 0))),
                              motion, frames[i] + t * (frames[i + 1] - frames[i]), size, life * rng.uniform(.7, 1.25),
                              min(1.0, .25 + .75 * strength), rng.random(), point.z))

    remove_effect(rig, SMOKE_KEY)
    if not puffs:
        return None
    # Thin out rather than freeze the viewport on a long drive with everything turned up.
    limit = 12000
    if len(puffs) > limit:
        puffs = sorted(rng.sample(puffs, limit), key=lambda p: p[2])
    mesh = bpy.data.meshes.new('%s Smoke' % rig.name)
    mesh.from_pydata([p[0] for p in puffs], [], [])
    mesh.attributes.new('motion', 'FLOAT_VECTOR', 'POINT').data.foreach_set('vector', [c for p in puffs for c in p[1]])
    for index, name in ((2, 'birth'), (3, 'size'), (4, 'life'), (5, 'strength'), (6, 'seed'), (7, 'floor')):
        mesh.attributes.new(name, 'FLOAT', 'POINT').data.foreach_set('value', [p[index] for p in puffs])
    obj = bpy.data.objects.new(mesh.name, mesh)
    context.scene.collection.objects.link(obj)
    if settings.smoke_auto_colour:
        settings['smoke_colour'] = colour
    material = puff_material(settings, mesh.name, KIND_MOTION[kind][4] > 0, unit)
    mesh.materials.append(material)
    modifier = obj.modifiers.new('Puffs', 'NODES')
    modifier.node_group = puff_nodes(mesh.name, kind, fps, unit, material)
    obj.hide_select = True
    obj.visible_shadow = kind != 'SPRAY'
    rig[SMOKE_KEY] = obj
    return obj


def puff_nodes(name, kind, fps, unit, material):
    """Geometry nodes that age, move and grow each puff from its birth, and drop it before and after."""
    group = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    group.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    group.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    n = Nodes(group)
    _, falls, growth, _, soft = KIND_MOTION[kind]

    def named(attribute, data_type='FLOAT'):
        node = n.add('GeometryNodeInputNamedAttribute', data_type=data_type)
        node.inputs['Name'].default_value = attribute
        return next(s for s in node.outputs if s.enabled and s.name == 'Attribute')

    source = n.add('NodeGroupInput')
    clock = n.add('GeometryNodeInputSceneTime')
    age = n.math('DIVIDE', n.math('SUBTRACT', clock.outputs['Frame'], named('birth')), fps)
    share = n.math('DIVIDE', age, n.math('MAXIMUM', named('life'), .01))

    # Not born yet, or gone.
    waiting = n.math('LESS_THAN', share, 0.0)
    gone = n.math('GREATER_THAN', share, 1.0)
    delete = n.add('GeometryNodeDeleteGeometry', domain='POINT')
    n.link(source.outputs[0], delete.inputs['Geometry'])
    n.link(n.math('MAXIMUM', waiting, gone), delete.inputs['Selection'])

    # Air slows a puff down; clods and drops fly on and fall.
    drag = {'SMOKE': 1.6, 'DUST': 2.0, 'SPRAY': 1.2, 'CLODS': .25}[kind]
    carried = n.math('DIVIDE', n.math('SUBTRACT', 1.0, n.math('EXPONENT', n.math('MULTIPLY', age, -drag))), drag)
    travel = n.add('ShaderNodeVectorMath', operation='SCALE')
    n.link(named('motion', 'FLOAT_VECTOR'), travel.inputs[0])
    n.link(carried, travel.inputs['Scale'])
    offset = travel.outputs[0]
    if falls:
        strength = (4.905 if kind == 'CLODS' else 1.6) / unit
        fall = n.add('ShaderNodeCombineXYZ')
        n.link(n.math('MULTIPLY', n.math('MULTIPLY', age, age), -strength), fall.inputs[2])
        total = n.add('ShaderNodeVectorMath', operation='ADD')
        n.link(offset, total.inputs[0])
        n.link(fall.outputs[0], total.inputs[1])
        offset = total.outputs[0]
    move = n.add('GeometryNodeSetPosition')
    n.link(delete.outputs[0], move.inputs['Geometry'])
    n.link(offset, move.inputs['Offset'])

    fading = n.math('POWER', n.math('SUBTRACT', 1.0, share, clamp=True), 1.4)
    appearing = n.math('MULTIPLY', share, 9.0, clamp=True)
    fade = n.math('MULTIPLY', n.math('MULTIPLY', fading, appearing), named('strength'))
    if not soft:
        fade = n.math('ADD', 1.0, 0.0)
    keep = n.add('GeometryNodeStoreNamedAttribute', data_type='FLOAT', domain='POINT')
    keep.inputs['Name'].default_value = 'fade'
    n.link(move.outputs[0], keep.inputs['Geometry'])
    n.link(fade, next(s for s in keep.inputs if s.enabled and s.name == 'Value'))

    ball = n.add('GeometryNodeMeshIcoSphere')
    ball.inputs['Radius'].default_value = 1.0
    ball.inputs['Subdivisions'].default_value = 3 if soft else 1
    smooth = n.add('GeometryNodeSetShadeSmooth')
    n.link(ball.outputs['Mesh'], smooth.inputs['Geometry'])
    grow = n.math('MULTIPLY', named('size'),
                  n.math('ADD', 1.0, n.math('MULTIPLY', n.math('SQRT', n.math('MAXIMUM', share, 0.0)), growth - 1)))
    spin = n.add('ShaderNodeCombineXYZ')
    seed = named('seed')
    for index, turns in enumerate((37.0, 71.0, 113.0)):
        n.link(n.math('ADD', n.math('MULTIPLY', seed, turns), n.math('MULTIPLY', age, .5 if soft else 9.0)),
               spin.inputs[index])
    instance = n.add('GeometryNodeInstanceOnPoints')
    n.link(keep.outputs[0], instance.inputs['Points'])
    n.link(smooth.outputs[0], instance.inputs['Instance'])
    n.link(grow, instance.inputs['Scale'])
    # Blender 4.1 and later take a rotation here and convert the angles by themselves.
    n.link(spin.outputs[0], instance.inputs['Rotation'])
    real = n.add('GeometryNodeRealizeInstances')
    n.link(instance.outputs[0], real.inputs['Geometry'])
    paint = n.add('GeometryNodeSetMaterial')
    paint.inputs['Material'].default_value = material
    n.link(real.outputs[0], paint.inputs['Geometry'])
    result = n.add('NodeGroupOutput')
    n.link(paint.outputs[0], result.inputs[0])
    return group


def puff_material(settings, name, soft, unit):
    material = bpy.data.materials.new(name)
    if material.node_tree is None:
        material.use_nodes = True
    material.diffuse_color = (*settings.smoke_colour, settings.smoke_density if soft else 1)
    tree = material.node_tree
    tree.nodes.clear()
    n = Nodes(tree)
    colour = n.add('ShaderNodeRGB', 'Puff Colour')
    colour.outputs[0].default_value = (*settings.smoke_colour, 1)
    output = n.add('ShaderNodeOutputMaterial')
    if not soft:
        shader = n.add('ShaderNodeBsdfPrincipled')
        shader.inputs['Roughness'].default_value = .8
        # In a low sun the usual sheen would turn dark mud pale.
        shader.inputs['Specular IOR Level'].default_value = .15
        n.link(colour.outputs[0], shader.inputs['Base Color'])
        n.link(shader.outputs[0], output.inputs[0])
        return material

    see_through(material)
    density = n.value('Puff Density', settings.smoke_density)
    facing = n.add('ShaderNodeLayerWeight')
    facing.inputs['Blend'].default_value = .5
    # Thick in the middle and thinning out smoothly to nothing at the rim, like a ball of haze seen from any side.
    body = n.math('POWER', n.math('SUBTRACT', 1.0, facing.outputs['Facing'], clamp=True), 3.6)
    seed = n.attribute('seed')
    geometry = n.add('ShaderNodeNewGeometry')
    shift = n.add('ShaderNodeVectorMath', operation='ADD')
    n.link(geometry.outputs['Position'], shift.inputs[0])
    spread = n.add('ShaderNodeCombineXYZ')
    n.link(n.math('MULTIPLY', seed, 50.0), spread.inputs[2])
    n.link(spread.outputs[0], shift.inputs[1])
    noise = n.add('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 3.2 * unit
    noise.inputs['Detail'].default_value = 6.0
    n.link(shift.outputs[0], noise.inputs['Vector'])
    wisps = n.math('MULTIPLY', n.math('SUBTRACT', noise.outputs[0], .34), 3.2, clamp=True)
    # Thinner towards the ground, or the road would cut each puff along a hard line.
    height = n.add('ShaderNodeSeparateXYZ')
    n.link(geometry.outputs['Position'], height.inputs[0])
    above = n.math('DIVIDE', n.math('SUBTRACT', height.outputs[2], n.attribute('floor')), .4 / unit, clamp=True)
    alpha = n.math('MULTIPLY', n.attribute('fade'), density)
    for factor in (body, wisps, above, n.math('SUBTRACT', 1.0, geometry.outputs['Backfacing'])):
        alpha = n.math('MULTIPLY', alpha, factor, clamp=True)

    # Lit from every side, as smoke is: half of the light comes through it.
    front, through = n.add('ShaderNodeBsdfDiffuse'), n.add('ShaderNodeBsdfTranslucent')
    n.link(colour.outputs[0], front.inputs['Color'])
    n.link(colour.outputs[0], through.inputs['Color'])
    lit, mix = n.add('ShaderNodeMixShader'), n.add('ShaderNodeMixShader')
    lit.inputs[0].default_value = .5
    n.link(front.outputs[0], lit.inputs[1])
    n.link(through.outputs[0], lit.inputs[2])
    clear = n.add('ShaderNodeBsdfTransparent')
    n.link(alpha, mix.inputs[0])
    n.link(clear.outputs[0], mix.inputs[1])
    n.link(lit.outputs[0], mix.inputs[2])
    n.link(mix.outputs[0], output.inputs[0])
    return material


def update_effects(context, rig, frame_start=None, frame_end=None):
    """Makes or removes the effects as the rig's settings ask. Returns notes for the user."""
    settings = rig.rigacar
    notes = []
    if not settings.marks_on:
        remove_effect(rig, MARKS_KEY)
    if not settings.smoke_on:
        remove_effect(rig, SMOKE_KEY)
    if not (settings.marks_on or settings.smoke_on):
        return notes
    if frame_start is None:
        frame_start, frame_end = default_bake_frame_range(rig, context.scene)
    frames = list(range(frame_start, frame_end + 1))
    if len(frames) < 2:
        return ['nothing to do on a single frame']
    paths = sample_tyres(context, rig, frames)
    if settings.marks_on:
        notes.append('tyre marks' if build_marks(context, rig, paths, frames) else
                     'no tyre marks, as no tyre slides enough')
    if settings.smoke_on:
        made = build_smoke(context, rig, paths, frames)
        notes.append('%d puffs' % len(made.data.vertices) if made else 'no smoke, as no tyre slides enough')
        scene = context.scene
        # Cycles stops at 8 layers of transparency by default and draws the puffs behind them black.
        if made and hasattr(scene, 'cycles') and scene.cycles.transparent_max_bounces < 48:
            scene.cycles.transparent_max_bounces = 48
    return notes


class OBJECT_OT_carUpdateEffects(bpy.types.Operator):
    bl_idname = 'object.car_update_effects'
    bl_label = 'Update effects'
    bl_description = 'Makes the tyre marks, smoke and dust again with the settings below'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = getattr(context, 'object', None)
        return bool(obj is not None and obj.type == 'ARMATURE' and obj.data.get('Car Rig'))

    def execute(self, context):
        rig = context.object
        settings = rig.rigacar
        if (settings.marks_on or settings.smoke_on) and not is_baked(rig):
            self.report({'ERROR'}, 'Press Bake Car Physics first: it finds out where the tyres slide')
            return {'CANCELLED'}
        notes = update_effects(context, rig)
        self.report({'INFO'}, ', '.join(notes).capitalize() if notes else 'Effects removed')
        return {'FINISHED'}


classes = (RigacarEffects, OBJECT_OT_carUpdateEffects)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Object.rigacar = bpy.props.PointerProperty(type=RigacarEffects)


def unregister():
    del bpy.types.Object.rigacar
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
