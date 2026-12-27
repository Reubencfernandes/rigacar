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

"""Operators that put physics on a generated car rig: the physics bake and the ground set-up."""

import math

import bpy
import mathutils

from . import physics
from . import car_rig
from . import effects
from .bake_operators import (BakingOperator, WheelsBakeMixin, SteeringBakeMixin, DRIFT_DATA_PATH, DRIFT_INDEX,
                             clear_baked_drift, clear_property_animation, create_property_animation, cursor,
                             ensure_fcurve, frames_per_second, metres_per_unit, write_keyframes)

WORLD_UP = mathutils.Vector((0, 0, 1))


def is_generated_car_rig(context):
    obj = getattr(context, 'object', None)
    return bool(obj is not None and obj.type == 'ARMATURE' and obj.data is not None and obj.data.get('Car Rig'))


def sample_bones(context, obj, bone_names, frames):
    """World-space (matrix, head, tail) of pose bones at each frame, as evaluated with constraints and drivers."""
    scene = context.scene
    samples = {name: [] for name in bone_names}
    for frame in frames:
        scene.frame_set(frame)
        evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
        world = evaluated.matrix_world
        for name in bone_names:
            pose_bone = evaluated.pose.bones[name]
            matrix = world @ pose_bone.matrix
            samples[name].append((matrix, matrix.translation.copy(), world @ pose_bone.tail))
    return samples


def smoothed_vector_derivative(points, dt, radius):
    derived = physics.vector_derivative([tuple(p) for p in points], dt)
    columns = [physics.smooth(list(column), radius) for column in zip(*derived)] if derived else [[], [], []]
    return [mathutils.Vector(v) for v in zip(*columns)]


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def apply_surface_preset(self, context):
    preset = physics.SURFACES.get(self.surface)
    if preset is None:
        return
    _, grip, roughness, bump_size, sink, _ = preset
    # Presets are in metres; the operator's distances are in scene units.
    unit = context.scene.unit_settings.scale_length or 1.0
    self.grip = grip
    self.roughness = roughness / unit
    self.bump_size = bump_size / unit
    self.sink = sink / unit


SURFACE_ITEMS = [(key, value[0], value[5]) for key, value in physics.SURFACES.items()] + \
                [('CUSTOM', 'Custom', 'Set grip, roughness and sink yourself')]


class ANIM_OT_carPhysicsBake(bpy.types.Operator, BakingOperator, WheelsBakeMixin, SteeringBakeMixin):
    bl_idname = 'anim.car_physics_bake'
    bl_label = 'Bake car physics'
    bl_description = ('Simulates drift, wheel slip, road bumps and a sprung body from the Root bone motion, '
                      'for the chosen surface, and bakes them')
    bl_options = {'REGISTER', 'UNDO'}

    surface: bpy.props.EnumProperty(name='Surface', items=SURFACE_ITEMS, default='ASPHALT',
                                    update=apply_surface_preset,
                                    description='What the car drives on. Sets grip, roughness and sink')
    grip: bpy.props.FloatProperty(name='Grip', min=.02, max=1.5, default=1.0,
                                  description='Friction of the tyres on the surface: 1 on dry asphalt, '
                                              '0.35 in mud, 0.1 on ice')
    roughness: bpy.props.FloatProperty(name='Roughness', min=0, max=1, default=0, subtype='DISTANCE',
                                       description='Height of the bumps of rough ground')
    bump_size: bpy.props.FloatProperty(name='Bump Size', min=.05, max=50, default=2, subtype='DISTANCE',
                                       description='Distance between bumps of rough ground')
    sink: bpy.props.FloatProperty(name='Tyre Sink', min=0, max=1, default=0, subtype='DISTANCE',
                                  description='How deep the tyres sink into soft ground such as mud, sand or snow')
    seed: bpy.props.IntProperty(name='Seed', min=0, default=0, description='Changes the pattern of the bumps')

    bake_drift: bpy.props.BoolProperty(name='Drift', default=True,
                                       description='Slide the rear out in corners taken faster than the grip allows. '
                                                   'Replaces the Drift keys inside the frame range')
    bake_steering: bpy.props.BoolProperty(name='Steering', default=True,
                                          description='Steer the front wheels along the path')
    bake_wheels: bpy.props.BoolProperty(name='Wheels', default=True,
                                        description='Spin the wheels, with wheelspin and lock-up on loose ground')
    bake_suspension: bpy.props.BoolProperty(name='Suspension', default=True,
                                            description='Let the sprung body pitch, roll and bounce, and the wheels '
                                                        'ride over rough ground')

    drift_strength: bpy.props.FloatProperty(name='Strength', min=0, max=5, default=1,
                                            description='How quickly the slide grows once grip runs out')
    drift_max_angle: bpy.props.FloatProperty(name='Max Angle', min=0, max=math.radians(90),
                                             default=math.radians(40), subtype='ANGLE',
                                             description='Largest drift angle')
    drift_onset: bpy.props.FloatProperty(name='Onset', min=.1, max=3, default=.8,
                                         description='Fraction of the grip a corner may use before the rear slides. '
                                                     'Lower drifts sooner')
    rotation_factor: bpy.props.FloatProperty(name='Steering Factor', min=.1, default=1,
                                             description='Scales the baked steering')
    steering_smoothing: bpy.props.IntProperty(name='Smoothing', min=0, max=48, default=2,
                                              description='Frames on each side to average the steering over. '
                                                          'Stops the front wheels twitching on paths with uneven '
                                                          'curvature')

    drive: bpy.props.EnumProperty(name='Drive', default='RWD',
                                  items=[('RWD', 'Rear', 'Rear-wheel drive'),
                                         ('FWD', 'Front', 'Front-wheel drive'),
                                         ('AWD', 'All', 'All-wheel drive')],
                                  description='Which wheels the engine drives: those spin on loose ground')
    wheelspin: bpy.props.FloatProperty(name='Wheelspin', min=0, max=5, default=1,
                                       description='How much driven wheels spin when accelerating on loose ground')
    brake_lock: bpy.props.FloatProperty(name='Brake Lock', min=0, max=5, default=1,
                                        description='How much wheels lock when slowing down on slippery ground')
    drift_spin: bpy.props.FloatProperty(name='Drift Spin', min=0, max=5, default=1,
                                        description='How much driven wheels spin while sliding sideways')

    suspension_frequency: bpy.props.FloatProperty(name='Frequency', min=.3, max=6, default=1.5,
                                                  description='Bounces per second of the body on its springs: '
                                                              'about 1 for a soft saloon, 2.5 for a race car')
    suspension_damping: bpy.props.FloatProperty(name='Damping', min=.05, max=2, default=.45,
                                                description='How quickly a bounce dies out: '
                                                            'low keeps bouncing, 1 settles without overshoot')
    pitch_per_g: bpy.props.FloatProperty(name='Pitch per g', min=0, max=math.radians(20),
                                         default=math.radians(3.5), subtype='ANGLE',
                                         description='How far the nose rises under 1 g of acceleration '
                                                     'and dips under braking')
    roll_per_g: bpy.props.FloatProperty(name='Roll per g', min=0, max=math.radians(20),
                                        default=math.radians(5), subtype='ANGLE',
                                        description='How far the body leans out of a 1 g corner')

    bake_driving: bpy.props.BoolProperty(name='Dashboard', default=True,
                                         description='Works out the speed, the engine revs, the pedals, and the brake '
                                                     'and reversing lights from the motion of the car')
    speed_unit: bpy.props.EnumProperty(name='Speed In', default='KMH',
                                       items=[('KMH', 'km/h', 'Kilometres an hour'), ('MPH', 'mph', 'Miles an hour')],
                                       description='Unit of the baked speed, to match the dial of the car')
    engine_top_speed: bpy.props.FloatProperty(name='Top Speed', min=10, max=600, default=250,
                                              description='Speed at the red line in top gear, which sets when the '
                                                          'engine changes gear')
    stop_lights: bpy.props.BoolProperty(name='Brake Lights When Stopped', default=True,
                                        description='Keeps the brake lights on while the car stands still')

    tyre_marks: bpy.props.BoolProperty(name='Tyre Marks', default=False, options={'SKIP_SAVE'},
                                       description='Leaves marks where the tyres slide. Their look is set in the '
                                                   'Effects panel')
    smoke: bpy.props.BoolProperty(name='Smoke and Dust', default=False, options={'SKIP_SAVE'},
                                  description='Throws up smoke, dust, spray or mud to suit the surface. Its look is '
                                              'set in the Effects panel')

    def invoke(self, context, event):
        # The effects this car already has stay on.
        settings = context.object.rigacar
        self.tyre_marks, self.smoke = settings.marks_on, settings.smoke_on
        return BakingOperator.invoke(self, context, event)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        col = layout.column(align=True)
        col.prop(self, 'frame_start')
        col.prop(self, 'frame_end')

        box = layout.box()
        box.label(text='Surface', icon='WORLD')
        box.prop(self, 'surface')
        col = box.column(align=True)
        # A preset decides these; Custom lets them be edited, starting from the last preset.
        col.enabled = self.surface == 'CUSTOM'
        col.prop(self, 'grip')
        col.prop(self, 'roughness')
        col.prop(self, 'bump_size')
        col.prop(self, 'sink')
        box.prop(self, 'seed')

        box = layout.box()
        box.prop(self, 'bake_drift', text='Drift', icon='FORCE_VORTEX')
        col = box.column(align=True)
        col.active = self.bake_drift
        col.prop(self, 'drift_strength')
        col.prop(self, 'drift_max_angle')
        col.prop(self, 'drift_onset')

        box = layout.box()
        box.prop(self, 'bake_steering', text='Steering', icon='DRIVER_ROTATIONAL_DIFFERENCE')
        col = box.column(align=True)
        col.active = self.bake_steering
        col.prop(self, 'rotation_factor')
        col.prop(self, 'steering_smoothing')

        box = layout.box()
        box.prop(self, 'bake_wheels', text='Wheels', icon='MESH_CYLINDER')
        col = box.column(align=True)
        col.active = self.bake_wheels
        col.prop(self, 'drive')
        col.prop(self, 'wheelspin')
        col.prop(self, 'brake_lock')
        col.prop(self, 'drift_spin')

        box = layout.box()
        box.prop(self, 'bake_suspension', text='Suspension', icon='MOD_PHYSICS')
        col = box.column(align=True)
        col.active = self.bake_suspension
        col.prop(self, 'suspension_frequency')
        col.prop(self, 'suspension_damping')
        col.prop(self, 'pitch_per_g')
        col.prop(self, 'roll_per_g')

        box = layout.box()
        box.prop(self, 'bake_driving', icon='AUTO')
        col = box.column(align=True)
        col.active = self.bake_driving
        col.prop(self, 'speed_unit')
        col.prop(self, 'engine_top_speed')
        col.prop(self, 'stop_lights')

        box = layout.box()
        box.label(text='Effects', icon='PARTICLES')
        col = box.column(align=True)
        col.active = self.bake_wheels
        col.prop(self, 'tyre_marks')
        col.prop(self, 'smoke')

        layout.prop(self, 'keyframe_tolerance')

    def execute(self, context):
        if self.frame_end <= self.frame_start:
            self.report({'ERROR'}, 'The end frame must come after the start frame')
            return {'CANCELLED'}
        if self._only_armature_object_moves(context):
            return {'CANCELLED'}
        if self.surface != 'CUSTOM':
            apply_surface_preset(self, context)
        self._ensure_action(context)
        rig = context.object
        car_rig.ensure_physics_channels(rig)

        scene = context.scene
        frame_current = scene.frame_current
        frames = list(range(self.frame_start, self.frame_end + 1))
        dt = 1.0 / frames_per_second(scene)
        notes = []
        try:
            motion = self._root_motion(context, frames, dt)
            if self.bake_drift:
                notes.append('drift up to %.0f°' % math.degrees(self._bake_drift(context, frames, dt, motion)))
            if self.bake_steering:
                self._bake_steering(context)
            if self.bake_wheels:
                rig['wheels_on_y_axis'] = False
                self._bake_wheels_rotation(context, slip=physics.WheelSlip(
                    grip=self.grip, drive=self.drive, wheelspin=self.wheelspin, brake_lock=self.brake_lock,
                    drift_spin=self.drift_spin))
            if self.bake_suspension:
                pitch, roll = self._bake_suspension(context, frames, dt)
                notes.append('pitch up to %.1f°, roll up to %.1f°' % (math.degrees(pitch), math.degrees(roll)))
            if self.bake_driving:
                notes.append('top speed %.0f %s' % self._bake_driving(context, frames, dt, motion))
            rig.rigacar.surface = self.surface
            rig.rigacar.marks_on, rig.rigacar.smoke_on = self.tyre_marks, self.smoke
            if self.bake_wheels or not (self.tyre_marks or self.smoke):
                notes += effects.update_effects(context, rig, self.frame_start, self.frame_end)
        finally:
            scene.frame_set(frame_current)

        surface = dict((item[0], item[1]) for item in SURFACE_ITEMS)[self.surface]
        self.report({'INFO'}, 'Baked car physics on %s%s' % (surface, (': ' + ', '.join(notes)) if notes else ''))
        asked = max((abs(a) for a in motion[0]), default=0.0) / physics.GRAVITY
        if asked > max(1.5 * self.grip, .3) and asked > self.grip + .3:
            self.report({'WARNING'}, 'The tightest corner is taken at %.1f g, far beyond what tyres hold here (%.2g g). '
                                     'Drive slower or widen the bend: Follow Path can set the speed for you'
                        % (asked, self.grip))
        return {'FINISHED'}

    def _smoothing(self, dt):
        """Frames on each side to average accelerations over, about a tenth of a second."""
        return max(1, int(round(.08 / dt)))

    def _root_motion(self, context, frames, dt):
        """(sideways acceleration, forward speed, forward acceleration) of the car's path at each frame, in SI units."""
        rig = context.object
        if 'Root' not in rig.pose.bones:
            zeros = [0.0] * len(frames)
            return zeros, zeros, zeros
        unit = context.scene.unit_settings.scale_length or 1.0
        samples = sample_bones(context, rig, ['Root'], frames)['Root']
        positions = [head * unit for _, head, _ in samples]
        radius = self._smoothing(dt)
        velocities = smoothed_vector_derivative(positions, dt, radius)
        accelerations = smoothed_vector_derivative(velocities, dt, radius)

        lateral, forward_speed, forward_acceleration = [], [], []
        for (matrix, _, _), velocity, acceleration in zip(samples, velocities, accelerations):
            # The car faces -Y: its heading is the Root bone's -Y axis, flattened onto the ground.
            heading = -matrix.col[1].xyz
            heading.z = 0
            if heading.length < 1e-6:
                lateral.append(0.0)
                forward_speed.append(0.0)
                forward_acceleration.append(0.0)
                continue
            heading.normalize()
            right = heading.cross(WORLD_UP)
            lateral.append(acceleration.dot(right))
            forward_speed.append(velocity.dot(heading))
            forward_acceleration.append(acceleration.dot(heading))
        return lateral, forward_speed, forward_acceleration

    @cursor('WAIT')
    def _bake_drift(self, context, frames, dt, motion):
        """Keys the Drift control from how much each corner asks of the tyres. Returns the largest angle."""
        rig = context.object
        drift = rig.pose.bones.get('Drift')
        if drift is None or 'Root' not in rig.pose.bones:
            return 0.0
        if drift.rotation_mode in ('QUATERNION', 'AXIS_ANGLE'):
            drift.rotation_mode = 'ZYX'
        clear_baked_drift(rig, frames[0], frames[-1], keyframe_type=None)
        lateral, forward_speed, forward_acceleration = motion

        angles = physics.drift_angles(lateral, forward_speed, dt, self.grip, self.drift_strength,
                                      self.drift_max_angle, self.drift_onset,
                                      longitudinal_acceleration=forward_acceleration)

        # Drift turns about its own Z axis, which points down in Rigacar's rigs: flip to the world's sense.
        drift_z = rig.matrix_world.to_3x3() @ rig.data.bones['Drift'].matrix_local.to_3x3().col[2]
        sign = 1.0 if drift_z.dot(WORLD_UP) >= 0 else -1.0
        keys = physics.reduce_keys([(f, sign * a) for f, a in zip(frames, angles)],
                                   math.radians(.05) * max(self.keyframe_tolerance, 1e-4) / .01)
        fcurve = ensure_fcurve(rig, DRIFT_DATA_PATH, DRIFT_INDEX, 'Drift')
        write_keyframes(fcurve, keys)
        return max((abs(a) for a in angles), default=0.0)

    @cursor('WAIT')
    def _bake_suspension(self, context, frames, dt):
        """Keys Body.pitch/roll/heave and Wheel.bump.* from a spring-damper body on the surface.

        Returns the largest pitch and roll it baked.
        """
        rig = context.object
        scene = context.scene
        unit = scene.unit_settings.scale_length or 1.0
        to_local = 1.0 / metres_per_unit(rig, scene)
        pose_bones = rig.pose.bones
        if 'MCH-Axis' not in pose_bones:
            return 0.0, 0.0

        suffixes = [s for s in car_rig.wheel_suffixes(rig) if 'GroundSensor.%s' % s in pose_bones]
        sensor_names = ['GroundSensor.%s' % s for s in suffixes]
        samples = sample_bones(context, rig, ['MCH-Axis'] + sensor_names, frames)

        # The kinematic chassis the rig already moves the body with.
        positions, forwards, rights = [], [], []
        kin_heave, kin_pitch, kin_roll = [], [], []
        for matrix, head, tail in samples['MCH-Axis']:
            # MCH-Axis runs from the front suspension to the back one.
            forward = (head - tail).normalized()
            up = matrix.col[2].xyz.normalized()
            right = forward.cross(up).normalized()
            centre = (head + tail) / 2 * unit
            positions.append(centre)
            forwards.append(forward)
            rights.append(right)
            kin_heave.append(centre.z)
            kin_pitch.append(math.asin(physics.clamp(forward.z, -1, 1)))
            kin_roll.append(math.asin(physics.clamp(-right.z, -1, 1)))

        radius = self._smoothing(dt)
        accelerations = smoothed_vector_derivative(smoothed_vector_derivative(positions, dt, radius), dt, radius)
        g = physics.GRAVITY
        pitch_target = [physics.soft_limit(self.pitch_per_g * a.dot(f) / g, 2 * self.pitch_per_g)
                        for a, f in zip(accelerations, forwards)]
        # Cornering pushes the body out of the turn: towards its right in a left turn.
        roll_target = [physics.soft_limit(-self.roll_per_g * a.dot(r) / g, 2 * self.roll_per_g)
                       for a, r in zip(accelerations, rights)]

        # Rough ground lifts each wheel; soft ground lets it sink. Both are fixed in the world.
        roughness, bump_size, sink = self.roughness * unit, self.bump_size * unit, self.sink * unit
        bumps = {}
        for suffix, sensor_name in zip(suffixes, sensor_names):
            bumps[suffix] = [physics.road_height(head.x * unit, head.y * unit, roughness, bump_size, self.seed) - sink
                             for _, head, _ in samples[sensor_name]]

        def group_mean(predicate, i):
            return mean(bumps[s][i] for s in suffixes if predicate(s))

        wheelbase, track = self._wheelbase_and_track(rig, suffixes, unit)
        heave_base, pitch_base, roll_base = [], [], []
        for i in range(len(frames)):
            front = group_mean(lambda s: s.startswith('Ft'), i)
            rear = group_mean(lambda s: s.startswith('Bk'), i)
            left = group_mean(lambda s: '.L' in s, i)
            right = group_mean(lambda s: '.R' in s, i)
            heave_base.append(kin_heave[i] + group_mean(lambda s: True, i))
            pitch_base.append(kin_pitch[i] + math.atan2(front - rear, wheelbase))
            roll_base.append(kin_roll[i] + math.atan2(left - right, track))

        frequency, damping = self.suspension_frequency, self.suspension_damping
        heave = physics.simulate_spring(heave_base, [0.0] * len(frames), dt, frequency, damping)
        pitch = physics.simulate_spring(pitch_base, pitch_target, dt, frequency, damping)
        roll = physics.simulate_spring(roll_base, roll_target, dt, frequency, damping)

        angle_tolerance = 1e-4 * max(self.keyframe_tolerance, 1e-4) / .01
        distance_tolerance = 2e-4 * to_local * max(self.keyframe_tolerance, 1e-4) / .01
        channels = (
            ('Body.pitch', [p - k for p, k in zip(pitch, kin_pitch)], angle_tolerance),
            ('Body.roll', [r - k for r, k in zip(roll, kin_roll)], angle_tolerance),
            ('Body.heave', [(h - k) * to_local for h, k in zip(heave, kin_heave)], distance_tolerance),
        )
        channels += tuple(('Wheel.bump.%s' % s, [b * to_local for b in bumps[s]], distance_tolerance)
                          for s in suffixes)
        for property_name, values, tolerance in channels:
            clear_property_animation(context, property_name)
            if any(abs(v) > 1e-9 for v in values):
                fcurve = create_property_animation(context, property_name, group_name='Physics')
                write_keyframes(fcurve, physics.reduce_keys(list(zip(frames, values)), tolerance))

        return max(abs(v) for v in channels[0][1]), max(abs(v) for v in channels[1][1])

    @cursor('WAIT')
    def _bake_driving(self, context, frames, dt, motion):
        """Keys what the driver does and the dashboard shows. Returns the top speed and its unit."""
        _, speeds, accelerations = motion
        factor, unit = (3.6, 'km/h') if self.speed_unit == 'KMH' else (2.236936, 'mph')
        throttle, brake = physics.pedals(speeds, accelerations, full_brake=max(6.0 * self.grip, 1.5),
                                         full_throttle=max(5.0 * min(self.grip, 1.0), 1.0))
        revs = physics.engine_revs(speeds, throttle, self.engine_top_speed / factor, dt)
        smoothing = max(1, int(round(.06 / dt)))
        channels = (
            ('Car.speed', [abs(v) * factor for v in speeds], .05),
            ('Car.throttle', physics.smooth(throttle, smoothing), .004),
            ('Car.brake', physics.smooth(brake, smoothing), .004),
            ('Car.revs', revs, .003),
            ('Lights.brake', physics.brake_lights(brake, speeds, dt, stopped=self.stop_lights), 0),
            ('Lights.reverse', [1.0 if v < -.1 else 0.0 for v in speeds], 0),
        )
        for property_name, values, tolerance in channels:
            clear_property_animation(context, property_name)
            fcurve = create_property_animation(context, property_name, group_name='Driving')
            points = list(zip(frames, values))
            if tolerance:
                write_keyframes(fcurve, physics.reduce_keys(points, tolerance))
            else:
                # A lamp is on or off: a key at each change, held until the next.
                write_keyframes(fcurve, [p for k, p in enumerate(points) if k == 0 or p[1] != points[k - 1][1]])
                for point in fcurve.keyframe_points:
                    point.interpolation = 'CONSTANT'
        return max(channels[0][1], default=0.0), unit

    @staticmethod
    def _wheelbase_and_track(rig, suffixes, unit):
        """Distance between the axles and between the sides, in metres, from the rest pose."""
        world = rig.matrix_world
        heads = {s: world @ rig.data.bones['GroundSensor.%s' % s].head_local * unit for s in suffixes}

        def centre(predicate):
            points = [p for s, p in heads.items() if predicate(s)]
            return sum(points, mathutils.Vector()) / len(points) if points else None

        front, rear = centre(lambda s: s.startswith('Ft')), centre(lambda s: s.startswith('Bk'))
        left, right = centre(lambda s: '.L' in s), centre(lambda s: '.R' in s)
        wheelbase = (front - rear).length if front is not None and rear is not None else 0.0
        track = (left - right).length if left is not None and right is not None else 0.0
        return max(wheelbase, .1), max(track, .1)


class OBJECT_OT_carRigSetGround(bpy.types.Operator):
    bl_idname = 'object.car_rig_set_ground'
    bl_label = 'Set ground'
    bl_description = 'Makes every ground sensor follow one ground object, so the wheels ride over bumps and slopes'
    bl_options = {'REGISTER', 'UNDO'}

    ground: bpy.props.StringProperty(name='Ground',
                                     description='Mesh the car drives on. Leave empty to drive on the flat floor')
    method: bpy.props.EnumProperty(
        name='Method', default='PROJECT',
        items=[('PROJECT', 'Raycast', 'Casts each sensor straight down onto the ground, or up when it sits '
                                      'below it: best for bumps, ramps and hills'),
               ('NEAREST_SURFACE', 'Nearest Surface', "Snaps each sensor to the closest point of the ground, "
                                                      "as Rigacar always did")],
        description='How sensors find the ground')
    travel: bpy.props.FloatProperty(name='Suspension Travel', min=0, max=10, default=.2, subtype='DISTANCE',
                                    description='How far each wheel may move up or down from its axle to follow '
                                                'bumps. The axles themselves follow the larger slopes')

    @classmethod
    def poll(cls, context):
        return is_generated_car_rig(context)

    def invoke(self, context, event):
        rig = context.object
        candidates = [o for o in context.selected_objects if o is not rig and o.type == 'MESH']
        current = None
        for sensor in car_rig.enumerate_ground_sensors(rig.pose.bones):
            cns = sensor.constraints.get('Ground projection')
            if cns is not None and cns.target is not None:
                current = cns
                break
        if candidates:
            self.ground = candidates[0].name
        elif current is not None:
            self.ground = current.target.name
            self.method = current.shrinkwrap_type if current.shrinkwrap_type == 'PROJECT' else 'NEAREST_SURFACE'
        for sensor in car_rig.enumerate_ground_sensors(rig.pose.bones):
            limit = sensor.constraints.get('Ground projection limitation')
            if limit is not None:
                self.travel = max(limit.max_z, -limit.min_z)
                break
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop_search(self, 'ground', context.scene, 'objects', icon='MESH_DATA')
        layout.prop(self, 'method')
        layout.prop(self, 'travel')

    def execute(self, context):
        rig = context.object
        ground = None
        if self.ground:
            ground = context.scene.objects.get(self.ground)
            if ground is None or ground.type != 'MESH':
                self.report({'ERROR'}, 'The ground must be a mesh object of this scene')
                return {'CANCELLED'}
            if ground is rig or ground.parent is rig:
                self.report({'ERROR'}, 'The car cannot drive on itself')
                return {'CANCELLED'}

        count = 0
        for sensor in car_rig.enumerate_ground_sensors(rig.pose.bones):
            cns = sensor.constraints.get('Ground projection')
            if cns is not None:
                cns.target = ground
                cns.shrinkwrap_type = self.method
                cns.project_axis_space = 'LOCAL'
                cns.project_axis = 'NEG_Z'
                cns.use_project_opposite = True
                cns.cull_face = 'OFF'
                cns.project_limit = 0
                car_rig.set_ground_lift(rig, sensor, ground is not None and self.method == 'PROJECT')
                count += 1
            limit = sensor.constraints.get('Ground projection limitation')
            if limit is not None:
                limit.min_z = -self.travel
                limit.max_z = self.travel
        if ground is None:
            self.report({'INFO'}, 'Ground cleared from %d sensors: the car drives on the flat floor' % count)
        else:
            self.report({'INFO'}, '%d sensors follow %s' % (count, ground.name))
        return {'FINISHED'}


def path_points(context, curve):
    """World positions along the first spline of a curve, as Follow Path drives it, and whether it is closed."""
    copy = curve.copy()
    copy.data = curve.data.copy()
    try:
        # Only the line itself: no thickness and no modifiers.
        copy.modifiers.clear()
        data = copy.data
        data.bevel_depth = data.extrude = data.offset = 0
        data.bevel_object = data.taper_object = None
        data.bevel_mode = 'ROUND'
        for spline in list(data.splines)[1:]:
            data.splines.remove(spline)
        if not len(data.splines):
            return [], False
        cyclic = data.splines[0].use_cyclic_u
        world = curve.matrix_world
        context.scene.collection.objects.link(copy)
        evaluated = copy.evaluated_get(context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        points = [world @ v.co for v in mesh.vertices] if mesh is not None else []
        evaluated.to_mesh_clear()
        if cyclic and points:
            points.append(points[0].copy())
        return points, cyclic
    finally:
        data = copy.data
        bpy.data.objects.remove(copy)
        bpy.data.curves.remove(data)


class OBJECT_OT_carRigFollowPath(bpy.types.Operator):
    bl_idname = 'object.car_rig_follow_path'
    bl_label = 'Follow path'
    bl_description = ('Drives the car along a curve: puts a Follow Path constraint on the Root bone and keys its '
                      'progress, with the car sitting exactly on the curve')
    bl_options = {'REGISTER', 'UNDO'}

    curve: bpy.props.StringProperty(name='Path', description='Curve the car drives along')
    frame_start: bpy.props.IntProperty(name='Start Frame', min=0, default=1)
    frame_end: bpy.props.IntProperty(name='End Frame', min=1, default=120)
    easing: bpy.props.EnumProperty(name='Speed', default='EASE',
                                   items=[('EASE', 'Ease In and Out', 'Pull away and stop smoothly'),
                                          ('LINEAR', 'Constant', 'Same speed from start to end'),
                                          ('SPEED', 'Real Speed', 'Drives at a speed you choose, and the last frame '
                                                                  'follows from it')],
                                   description='How the speed changes along the path')
    speed: bpy.props.FloatProperty(name='Speed', min=1, max=600, default=60,
                                   description='Fastest speed along the path')
    speed_unit: bpy.props.EnumProperty(name='In', default='KMH', items=[('KMH', 'km/h', 'Kilometres an hour'),
                                                                        ('MPH', 'mph', 'Miles an hour')])
    slow_for_bends: bpy.props.BoolProperty(name='Slow Down for Bends', default=True,
                                           description='Brakes before each bend to the speed it can be taken at')
    cornering: bpy.props.FloatProperty(name='Cornering', min=.05, max=3, default=.7,
                                       description='Sideways pull allowed in bends, in g. 0.4 is a calm drive and 0.9 '
                                                   'the limit on dry asphalt; more makes the car drift')
    acceleration: bpy.props.FloatProperty(name='Acceleration', min=.02, max=3, default=.35,
                                          description='In g. 0.2 is a calm start and 0.8 a sports car flat out')
    braking: bpy.props.FloatProperty(name='Braking', min=.02, max=3, default=.6,
                                     description='In g. 0.3 is gentle and 1 an emergency stop')
    start_stopped: bpy.props.BoolProperty(name='Start From Rest', default=True)
    end_stopped: bpy.props.BoolProperty(name='Stop at the End', default=True)
    fit_scene: bpy.props.BoolProperty(name='Fit Scene Length', default=True,
                                      description='Ends the scene when the car arrives')
    reverse: bpy.props.BoolProperty(name='Reverse', default=False,
                                    description='Drive from the end of the curve to its start')

    @classmethod
    def poll(cls, context):
        return is_generated_car_rig(context) and context.object.mode in ('OBJECT', 'POSE')

    def invoke(self, context, event):
        rig = context.object
        curves = [o for o in context.selected_objects if o is not rig and o.type == 'CURVE']
        if curves:
            self.curve = curves[0].name
        self.frame_start, self.frame_end = context.scene.frame_start, context.scene.frame_end
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop_search(self, 'curve', context.scene, 'objects', icon='CURVE_DATA')
        col = layout.column(align=True)
        col.prop(self, 'frame_start')
        if self.easing != 'SPEED':
            col.prop(self, 'frame_end')
        layout.prop(self, 'easing')
        layout.prop(self, 'reverse')
        if self.easing == 'SPEED':
            box = layout.box()
            row = box.row(align=True)
            row.prop(self, 'speed')
            row.prop(self, 'speed_unit', text='')
            box.prop(self, 'slow_for_bends')
            col = box.column(align=True)
            col.prop(self, 'acceleration')
            col.prop(self, 'braking')
            row = col.row()
            row.enabled = self.slow_for_bends
            row.prop(self, 'cornering')
            col = box.column(align=True)
            col.prop(self, 'start_stopped')
            col.prop(self, 'end_stopped')
            col.prop(self, 'fit_scene')

    def execute(self, context):
        rig = context.object
        curve = context.scene.objects.get(self.curve)
        if curve is None or curve.type != 'CURVE':
            self.report({'ERROR'}, 'Choose a curve object for the path')
            return {'CANCELLED'}
        timing, top = None, 0.0
        if self.easing == 'SPEED':
            timing, top = self._drive(context, curve)
            if timing is None:
                self.report({'ERROR'}, 'The curve is too short to drive along')
                return {'CANCELLED'}
            self.frame_end = self.frame_start + len(timing) - 1
            if self.frame_end - self.frame_start > 100000:
                self.report({'ERROR'}, 'That would take over 100,000 frames. Drive faster or shorten the curve')
                return {'CANCELLED'}
        if self.frame_end <= self.frame_start:
            self.report({'ERROR'}, 'The end frame must come after the start frame')
            return {'CANCELLED'}

        root = rig.pose.bones['Root']
        for cns in [c for c in root.constraints if c.type == 'FOLLOW_PATH']:
            root.constraints.remove(cns)
        # Follow Path adds the curve to wherever the bone already is, armature object included: with any offset
        # the car would run a parallel curve and crab through bends. So the car starts from the world origin.
        root.matrix_basis.identity()
        scale = rig.matrix_world.to_scale()
        rig.matrix_world = mathutils.Matrix.Diagonal((scale.x, scale.y, scale.z, 1.0))

        # Follow Path needs the curve's path animation, off for curves made by scripts or converted from meshes.
        curve.data.use_path = True
        cns = root.constraints.new('FOLLOW_PATH')
        cns.name = 'Follow Path'
        cns.target = curve
        cns.use_curve_follow = True
        cns.use_fixed_location = True
        cns.forward_axis = 'TRACK_NEGATIVE_Y'
        cns.up_axis = 'UP_Z'

        if rig.animation_data is None:
            rig.animation_data_create()
        if rig.animation_data.action is None:
            rig.animation_data.action = bpy.data.actions.new('%sAction' % rig.name)
        data_path = cns.path_from_id('offset_factor')
        start, end = (1.0, 0.0) if self.reverse else (0.0, 1.0)
        fcurve = ensure_fcurve(rig, data_path, 0, 'Root')
        # Keys of an earlier drive, over other frames, would run on after this one.
        fcurve.keyframe_points.clear()
        if timing is not None:
            keys = [(self.frame_start + i, start + (end - start) * share) for i, share in enumerate(timing)]
            for frame, factor in keys:
                key = fcurve.keyframe_points.insert(frame, factor, options={'FAST'})
                key.interpolation = 'LINEAR'
            fcurve.update()
            if self.fit_scene:
                context.scene.frame_end = max(self.frame_end, context.scene.frame_start + 1)
        else:
            for frame, factor in ((self.frame_start, start), (self.frame_end, end)):
                fcurve.keyframe_points.insert(frame, factor)
            for point in fcurve.keyframe_points:
                point.interpolation = 'BEZIER' if self.easing == 'EASE' else 'LINEAR'
                point.handle_left_type = point.handle_right_type = 'AUTO_CLAMPED'
            fcurve.update()

        curve_scale = curve.matrix_world.to_scale()
        if max(abs(abs(s) - 1.0) for s in curve_scale) > 1e-3:
            self.report({'WARNING'}, '%s is scaled, which distorts the car in bends: apply its scale '
                                     '(Object > Apply > Scale)' % curve.name)
        elif timing is not None:
            seconds = (self.frame_end - self.frame_start) / frames_per_second(context.scene)
            self.report({'INFO'}, '%s follows %s in %.1f seconds, up to %.0f %s, until frame %d' % (
                rig.name, curve.name, seconds, top, 'km/h' if self.speed_unit == 'KMH' else 'mph', self.frame_end))
        else:
            self.report({'INFO'}, '%s follows %s from frame %d to %d' % (rig.name, curve.name, self.frame_start,
                                                                         self.frame_end))
        return {'FINISHED'}

    def _drive(self, context, curve):
        """(share of the path travelled at each frame, top speed reached), or (None, 0) on too short a path."""
        unit = context.scene.unit_settings.scale_length or 1.0
        points, cyclic = path_points(context, curve)
        lengths = [0.0]
        for a, b in zip(points, points[1:]):
            lengths.append(lengths[-1] + (b - a).length * unit)
        total = lengths[-1]
        if total < .5:
            return None, 0.0
        # Evenly spaced points, about every quarter of a metre.
        count = max(8, min(20000, int(round(total / .25))))
        spacing = total / count
        even, k = [], 0
        for i in range(count + 1):
            distance = min(i * spacing, total)
            while k < len(lengths) - 2 and lengths[k + 1] < distance:
                k += 1
            span = lengths[k + 1] - lengths[k]
            even.append(points[k].lerp(points[k + 1], (distance - lengths[k]) / span if span > 0 else 0.0) * unit)
        if self.reverse:
            even.reverse()

        # How sharply the path turns, measured over a couple of metres so the curve's own facets don't count as bends.
        reach = max(1, int(round(1.0 / spacing)))
        curvatures = []
        for i in range(count + 1):
            if cyclic:
                before, after = even[(i - reach) % count], even[(i + reach) % count]
            else:
                before, after = even[max(0, i - reach)], even[min(count, i + reach)]
            a, b = even[i] - before, after - even[i]
            a.z = b.z = 0
            if a.length < 1e-6 or b.length < 1e-6:
                curvatures.append(0.0)
                continue
            curvatures.append(abs(a.angle(b)) / ((a.length + b.length) / 2))
        curvatures = physics.smooth(curvatures, reach)

        g = physics.GRAVITY
        factor = 3.6 if self.speed_unit == 'KMH' else 2.236936
        speeds = physics.speed_profile(
            curvatures if self.slow_for_bends else [0.0] * len(curvatures), spacing, self.speed / factor,
            self.acceleration * g, self.braking * g, self.cornering * g,
            0.0 if self.start_stopped else None, 0.0 if self.end_stopped else None,
            cyclic and not (self.start_stopped or self.end_stopped))
        travelled = physics.distances_over_time(speeds, spacing, 1.0 / frames_per_second(context.scene))
        return [d / total for d in travelled], max(speeds) * factor


classes = (
    ANIM_OT_carPhysicsBake,
    OBJECT_OT_carRigSetGround,
    OBJECT_OT_carRigFollowPath,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
