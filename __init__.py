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

# Read by Blender when installed as a legacy add-on; blender_manifest.toml replaces it for extensions.
bl_info = {
    "name": "Rigacar (Generates Car Rig)",
    "author": "David Gayerie, Webber Takken, Reuben Fernandes",
    "version": (9, 2, 0),
    "blender": (4, 0, 0),
    "location": "View3D > Add > Armature",
    "description": "Adds a deformation rig for vehicles, generates the animation rig and bakes wheels, steering, "
                   "drift and suspension physics.",
    "doc_url": "https://github.com/Reubencfernandes/rigacar#readme",
    "tracker_url": "https://github.com/Reubencfernandes/rigacar/issues",
    "category": "Rigging"
}

if "bpy" in locals():
    import importlib

    for module_name in ("physics", "detection", "bake_operators", "car_rig", "widgets", "effects", "equipment",
                        "setup_operators", "physics_operators"):
        if module_name in locals():
            importlib.reload(locals()[module_name])
else:
    import bpy
    from . import physics
    from . import bake_operators
    from . import car_rig
    from . import effects
    from . import equipment
    from . import setup_operators
    from . import physics_operators

# Kept here for scripts that imported it from the package before it moved to car_rig.
enumerate_ground_sensors = car_rig.enumerate_ground_sensors


class RIGACAR_PT_mixin:
    # Panels must not override __init__: Blender 4.4 and later construct them with arguments.

    @classmethod
    def is_car_rig(cls, context):
        obj = getattr(context, 'object', None)
        return obj is not None and obj.type == 'ARMATURE' and obj.data is not None and 'Car Rig' in obj.data

    @classmethod
    def is_car_rig_generated(cls, context):
        return cls.is_car_rig(context) and bool(context.object.data['Car Rig'])

    def prepare_layout(self):
        self.layout.use_property_split = True
        self.layout.use_property_decorate = False
        return self.layout

    def display_generate_section(self, context):
        self.layout.operator(car_rig.POSE_OT_carAnimationRigGenerate.bl_idname, text='Generate',
                             icon='OUTLINER_OB_ARMATURE')

    def display_bake_section(self, context):
        layout = self.layout
        layout.operator(physics_operators.ANIM_OT_carPhysicsBake.bl_idname, text='Bake Car Physics', icon='PHYSICS')
        col = layout.column(align=True)
        col.operator(bake_operators.ANIM_OT_carSteeringBake.bl_idname, text='Bake Steering Only')
        col.operator(bake_operators.ANIM_OT_carWheelsRotationBake.bl_idname, text='Bake Wheels Only')
        layout.operator(bake_operators.ANIM_OT_carClearSteeringWheelsRotation.bl_idname, icon='TRASH')

    def display_rig_props_section(self, context):
        self.layout.operator(physics_operators.OBJECT_OT_carRigFollowPath.bl_idname, text='Follow Path',
                             icon='CURVE_PATH')
        layout = self.prepare_layout().column()
        layout.prop(context.object, '["wheels_on_y_axis"]', text="Wheels on Y axis")
        layout.prop(context.object, '["suspension_factor"]', text="Pitch factor")
        layout.prop(context.object, '["suspension_rolling_factor"]', text="Roll factor")

    def display_physics_section(self, context):
        layout = self.prepare_layout()
        obj = context.object
        layout.operator(physics_operators.OBJECT_OT_carRigSetGround.bl_idname, text='Set Ground', icon='MESH_GRID')
        if all(name in obj.keys() for name in ('Body.pitch', 'Body.roll', 'Body.heave')):
            col = layout.column(align=True)
            col.prop(obj, '["Body.pitch"]', text='Body Pitch')
            col.prop(obj, '["Body.roll"]', text='Roll')
            col.prop(obj, '["Body.heave"]', text='Heave')
        else:
            layout.label(text='Physics channels appear on the first physics bake', icon='INFO')

    def display_ground_sensors_section(self, context):
        layout = self.prepare_layout()
        for ground_sensor in car_rig.enumerate_ground_sensors(context.object.pose.bones):
            ground_projection_constraint = ground_sensor.constraints.get('Ground projection')
            layout.label(text=ground_sensor.name, icon='BONE_DATA')
            if ground_projection_constraint is not None:
                layout.prop(ground_projection_constraint, 'target', text='Ground')
                if ground_projection_constraint.target is not None:
                    layout.prop(ground_projection_constraint, 'shrinkwrap_type')
                    if ground_projection_constraint.shrinkwrap_type == 'PROJECT':
                        layout.prop(ground_projection_constraint, 'project_limit')
                    slider = car_rig.ground_influence_property(ground_sensor)
                    if slider in context.object.keys():
                        layout.prop(context.object, '["%s"]' % slider, text='Influence')
                    else:
                        layout.prop(ground_projection_constraint, 'influence')
            ground_projection_limit_constraint = ground_sensor.constraints.get('Ground projection limitation')
            if ground_projection_limit_constraint is not None:
                layout.prop(ground_projection_limit_constraint, 'min_z', text='Min local Z')
                layout.prop(ground_projection_limit_constraint, 'max_z', text='Max local Z')
            layout.separator()


class RIGACAR_PT_rigProperties(bpy.types.Panel, RIGACAR_PT_mixin):
    bl_label = "Rigacar"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "data"
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return RIGACAR_PT_mixin.is_car_rig(context)

    def draw(self, context):
        if RIGACAR_PT_mixin.is_car_rig_generated(context):
            self.display_rig_props_section(context)
            self.layout.separator()
            self.display_bake_section(context)
        else:
            self.display_generate_section(context)


class RIGACAR_PT_physicsProperties(bpy.types.Panel, RIGACAR_PT_mixin):
    bl_label = "Physics"
    bl_parent_id = "RIGACAR_PT_rigProperties"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "data"

    @classmethod
    def poll(cls, context):
        return RIGACAR_PT_mixin.is_car_rig_generated(context)

    def draw(self, context):
        self.display_physics_section(context)


class RIGACAR_PT_groundSensorsProperties(bpy.types.Panel, RIGACAR_PT_mixin):
    bl_label = "Ground Sensors"
    bl_parent_id = "RIGACAR_PT_rigProperties"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "data"
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return RIGACAR_PT_mixin.is_car_rig_generated(context)

    def draw(self, context):
        self.display_ground_sensors_section(context)


class RIGACAR_PT_animationRigView(bpy.types.Panel, RIGACAR_PT_mixin):
    bl_category = "Rigacar"
    bl_label = "Animation Rig"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    @classmethod
    def poll(cls, context):
        return RIGACAR_PT_mixin.is_car_rig(context)

    def draw(self, context):
        if RIGACAR_PT_mixin.is_car_rig_generated(context):
            self.display_rig_props_section(context)
        else:
            self.display_generate_section(context)


class RIGACAR_PT_wheelsAnimationView(bpy.types.Panel, RIGACAR_PT_mixin):
    bl_category = "Rigacar"
    bl_label = "Bake Animation"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    @classmethod
    def poll(cls, context):
        return RIGACAR_PT_mixin.is_car_rig_generated(context)

    def draw(self, context):
        self.display_bake_section(context)


class RIGACAR_PT_physicsView(bpy.types.Panel, RIGACAR_PT_mixin):
    bl_category = "Rigacar"
    bl_label = "Physics"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    @classmethod
    def poll(cls, context):
        return RIGACAR_PT_mixin.is_car_rig_generated(context)

    def draw(self, context):
        self.display_physics_section(context)


class RIGACAR_PT_groundSensorsView(bpy.types.Panel, RIGACAR_PT_mixin):
    bl_category = "Rigacar"
    bl_label = "Ground Sensors"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return RIGACAR_PT_mixin.is_car_rig_generated(context)

    def draw(self, context):
        self.display_ground_sensors_section(context)


class RIGACAR_PT_setupView(bpy.types.Panel):
    """Always there, unlike the others: this is where a car without a rig starts."""
    bl_category = "Rigacar"
    bl_label = "Set Up a Car"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    @classmethod
    def poll(cls, context):
        return context.mode in {'OBJECT', 'EDIT_MESH'} and not RIGACAR_PT_mixin.is_car_rig(context)

    def draw(self, context):
        layout = self.layout
        if context.mode == 'OBJECT':
            col = layout.column(align=True)
            col.scale_y = 1.4
            col.operator(setup_operators.OBJECT_OT_carAutoSetup.bl_idname, text='Rig Car Automatically', icon='AUTO')
            if not context.selected_objects:
                layout.label(text='Select all the parts of a car', icon='INFO')
        layout.operator_menu_enum(setup_operators.OBJECT_OT_carMarkPart.bl_idname, 'role',
                                  text='Mark Selected Faces As' if context.mode == 'EDIT_MESH' else 'Mark Part As',
                                  icon='BOOKMARKS')
        obj = getattr(context, 'object', None)
        role = obj.get(setup_operators.ROLE_KEY) if obj is not None else None
        if role:
            label = next((item[1] for item in setup_operators.ROLE_ITEMS if item[0] == role), role)
            layout.label(text='%s: %s' % (obj.name, label), icon='CHECKMARK')


class RIGACAR_PT_partsView(bpy.types.Panel, RIGACAR_PT_mixin):
    bl_category = "Rigacar"
    bl_label = "Doors, Lights and Dashboard"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    @classmethod
    def poll(cls, context):
        return RIGACAR_PT_mixin.is_car_rig_generated(context)

    def draw(self, context):
        layout = self.prepare_layout()
        rig = context.object
        names = set(rig.keys())

        def sliders(title, icon, entries):
            shown = [(name, text) for name, text in entries if name in names]
            if shown:
                layout.label(text=title, icon=icon)
                col = layout.column(align=True)
                for name, text in shown:
                    col.prop(rig, '["%s"]' % name, text=text)

        layout.operator(equipment.OBJECT_OT_carSetUpParts.bl_idname, text='Set Up Doors, Lights and Dashboard',
                        icon='MODIFIER')
        sides = {'L': 'Left', 'R': 'Right'}
        doors = sorted((n for n in names if n.startswith('Door.')), key=lambda n: (n.split('.')[1] != 'Ft', n))
        sliders('Doors', 'HOME', [(n, '%s %s' % ('Front' if '.Ft.' in n else 'Back', sides[n[-1]])) for n in doors] +
                [('Boot', 'Boot'), ('Bonnet', 'Bonnet')])
        if 'Lights.power' in names:
            sliders('Lights', 'LIGHT', [('Lights.head', 'Headlights'), ('Lights.tail', 'Rear Lights'),
                                        ('Lights.brake', 'Brake Lights'),
                                        ('Lights.reverse', 'Reversing'),
                                        ('Lights.left', 'Left Blinkers'), ('Lights.right', 'Right Blinkers'),
                                        ('Lights.blink_rate', 'Flashes per Second'),
                                        ('Lights.power', 'Brightness')])
        if 'Lights.left' in names:
            layout.operator(equipment.ANIM_OT_carBlinkers.bl_idname, text='Add Blinkers…', icon='KEY_HLT')
        sliders('Dashboard', 'DRIVER', [('Car.speed', 'Speed'), ('Car.revs', 'Revs'), ('Car.throttle', 'Accelerator'),
                                        ('Car.brake', 'Brake'), ('Steering.ratio', 'Steering Ratio'),
                                        ('Gauge.speed_max', 'Dial Ends At'), ('Gauge.speed_zero', 'Speed Zero'),
                                        ('Gauge.speed_sweep', 'Speed Sweep'), ('Gauge.revs_zero', 'Rev Zero'),
                                        ('Gauge.revs_sweep', 'Rev Sweep')])


class RIGACAR_PT_effectsView(bpy.types.Panel, RIGACAR_PT_mixin):
    bl_category = "Rigacar"
    bl_label = "Effects"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    @classmethod
    def poll(cls, context):
        return RIGACAR_PT_mixin.is_car_rig_generated(context)

    def draw(self, context):
        layout = self.prepare_layout()
        settings = context.object.rigacar

        layout.prop(settings, 'marks_on')
        if settings.marks_on:
            col = layout.column(align=True)
            for name in ('marks_wheels', 'marks_style', 'marks_start', 'marks_width', 'marks_opacity', 'marks_softness',
                         'marks_tread', 'marks_fade', 'marks_auto_colour'):
                col.prop(settings, name)
            row = col.row()
            row.enabled = not settings.marks_auto_colour
            row.prop(settings, 'marks_colour')
        layout.separator()
        layout.prop(settings, 'smoke_on')
        if settings.smoke_on:
            col = layout.column(align=True)
            for name in ('smoke_kind', 'smoke_start', 'smoke_amount', 'smoke_density', 'smoke_size', 'smoke_life',
                         'smoke_seed', 'smoke_auto_colour'):
                col.prop(settings, name)
            row = col.row()
            row.enabled = not settings.smoke_auto_colour
            row.prop(settings, 'smoke_colour')
        layout.separator()
        if (settings.marks_on or settings.smoke_on) and not effects.is_baked(context.object):
            layout.label(text='Bake the car physics first', icon='INFO')
        layout.operator(effects.OBJECT_OT_carUpdateEffects.bl_idname, text='Update Effects', icon='FILE_REFRESH')


def menu_entries(menu, context):
    menu.layout.operator(car_rig.OBJECT_OT_armatureCarDeformationRig.bl_idname, text="Car (deformation rig)",
                         icon='AUTO')


classes = (
    RIGACAR_PT_rigProperties,
    RIGACAR_PT_physicsProperties,
    RIGACAR_PT_groundSensorsProperties,
    RIGACAR_PT_setupView,
    RIGACAR_PT_animationRigView,
    RIGACAR_PT_wheelsAnimationView,
    RIGACAR_PT_physicsView,
    RIGACAR_PT_effectsView,
    RIGACAR_PT_partsView,
    RIGACAR_PT_groundSensorsView,
)


def register():
    if bpy.app.version < (4, 0, 0):
        raise RuntimeError('Rigacar needs Blender 4.0 or newer, and this is Blender %s. '
                           'Please upgrade Blender: it is free, at blender.org/download.' % bpy.app.version_string)
    bpy.types.VIEW3D_MT_armature_add.append(menu_entries)
    for c in classes:
        bpy.utils.register_class(c)
    car_rig.register()
    bake_operators.register()
    effects.register()
    equipment.register()
    setup_operators.register()
    physics_operators.register()


def unregister():
    physics_operators.unregister()
    setup_operators.unregister()
    equipment.unregister()
    effects.unregister()
    bake_operators.unregister()
    car_rig.unregister()
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
    bpy.types.VIEW3D_MT_armature_add.remove(menu_entries)


if __name__ == "__main__":
    register()
