"""Renders the realistic pictures of the documentation, in docs/images, with Cycles. No window needed.

Every car is set up, driven and baked by the add-on's own operators. RIGACAR_CAR names a .blend file holding
nothing but an unrigged car; without it, Kenney's sedan from the tests stands in.
    RIGACAR_CAR=car.blend blender --background --factory-startup --python docs/render.py -- [picture ...]
Pictures: doors lights dashboard smoke surfaces mud version. The GIFs need ffmpeg.
'version' makes blender-<version>.gif, proof that the add-on works in the Blender it is run with.
"""
import math
import os
import shutil
import subprocess
import sys

import bpy
from mathutils import Vector

DOCS = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(DOCS)
IMAGES = os.path.join(DOCS, 'images')
CAR = os.environ.get('RIGACAR_CAR')
# Another folder, and a share of the size, for drafts.
OUTPUT = os.environ.get('RIGACAR_OUTPUT', IMAGES)
PERCENT = int(os.environ.get('RIGACAR_PERCENT', '100'))
FPS = 24
sys.path.insert(0, os.path.join(REPO, 'tests'))
import e2e  # noqa: E402

SURFACES = (('ASPHALT', 'ASPHALT', (.06, .062, .066)), ('GRAVEL', 'GRAVEL', (.26, .23, .18)),
            ('MUD', 'MUD', (.10, .062, .035)), ('ICE', 'ICE', (.50, .64, .74)))


def log(message):
    print('[render] %s' % message, flush=True)


def fresh_scene(samples=48, width=1600, height=900):
    e2e.reset_scene()
    for block in list(bpy.data.materials) + list(bpy.data.lights) + list(bpy.data.worlds):
        bpy.data.batch_remove([block])
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.use_persistent_data = True
    preferences = bpy.context.preferences.addons['cycles'].preferences
    for kind in ('OPTIX', 'CUDA', 'HIP', 'ONEAPI', 'METAL'):
        try:
            preferences.compute_device_type = kind
        except TypeError:
            continue
        preferences.get_devices()
        if any(d.type == kind for d in preferences.devices):
            scene.cycles.device = 'GPU'
            break
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = PERCENT
    scene.render.fps = FPS
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = 0
    camera = bpy.data.objects.new('Camera', bpy.data.cameras.new('Camera'))
    camera.data.clip_start, camera.data.clip_end = .02, 3000
    scene.collection.objects.link(camera)
    scene.camera = camera
    return scene


def sky(elevation=32.0, turn=215.0, strength=.09):
    """Daylight from Blender's own sky."""
    world = bpy.data.worlds.new('Sky')
    bpy.context.scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    tree = world.node_tree
    background = next(n for n in tree.nodes if n.type == 'BACKGROUND')
    node = tree.nodes.new('ShaderNodeTexSky')
    kinds = {item.identifier for item in node.bl_rna.properties['sky_type'].enum_items}
    node.sky_type = 'MULTIPLE_SCATTERING' if 'MULTIPLE_SCATTERING' in kinds else 'NISHITA'
    node.sun_elevation, node.sun_rotation = math.radians(elevation), math.radians(turn)
    node.sun_size = math.radians(1.2)
    tree.links.new(node.outputs[0], background.inputs[0])
    background.inputs[1].default_value = strength


def look(eye, target, lens):
    camera = bpy.context.scene.camera
    camera.location = eye
    camera.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat('-Z', 'Y').to_euler()
    camera.data.lens = lens


def ground(name, size, location, colour, roughness=.85, grain=.3, scale=6.0, bump=.15):
    bpy.ops.mesh.primitive_plane_add(size=size, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(ground_material(name, colour, roughness, grain, scale, bump))
    return obj


def ground_material(name, colour, roughness, grain, scale, bump):
    material = bpy.data.materials.new(name)
    if material.node_tree is None:
        material.use_nodes = True
    tree = material.node_tree
    shader = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
    shader.inputs['Roughness'].default_value = roughness
    place = tree.nodes.new('ShaderNodeNewGeometry')
    fine, coarse = (tree.nodes.new('ShaderNodeTexNoise') for _ in range(2))
    for node, size in ((fine, scale * 6), (coarse, scale / 12)):
        node.inputs['Scale'].default_value = size
        node.inputs['Detail'].default_value = 8
        tree.links.new(place.outputs['Position'], node.inputs['Vector'])
    mixed = tree.nodes.new('ShaderNodeMath')
    mixed.operation = 'ADD'
    tree.links.new(fine.outputs[0], mixed.inputs[0])
    tree.links.new(coarse.outputs[0], mixed.inputs[1])
    ramp = tree.nodes.new('ShaderNodeMapRange')
    ramp.inputs['From Min'].default_value, ramp.inputs['From Max'].default_value = .7, 1.3
    ramp.inputs['To Min'].default_value, ramp.inputs['To Max'].default_value = 1 - grain, 1 + grain
    tree.links.new(mixed.outputs[0], ramp.inputs['Value'])
    tint = tree.nodes.new('ShaderNodeVectorMath')
    tint.operation = 'SCALE'
    tint.inputs[0].default_value = colour
    tree.links.new(ramp.outputs[0], tint.inputs['Scale'])
    tree.links.new(tint.outputs[0], shader.inputs['Base Color'])
    relief = tree.nodes.new('ShaderNodeBump')
    relief.inputs['Strength'].default_value = bump
    relief.inputs['Distance'].default_value = .02
    tree.links.new(fine.outputs[0], relief.inputs['Height'])
    tree.links.new(relief.outputs[0], shader.inputs['Normal'])
    return material


def load_car():
    """An unrigged car, rigged by one press of Rig Car Automatically."""
    if CAR:
        with bpy.data.libraries.load(CAR) as (source, target):
            target.objects = source.objects
        parts = [o for o in target.objects if o is not None]
        for obj in parts:
            bpy.context.scene.collection.objects.link(obj)
    else:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(REPO, 'tests', 'fixtures', 'sedan-sports.glb'))
        parts = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    shown = [o for o in parts if o.visible_get()]
    e2e.select_only(shown, shown[0])
    bpy.ops.object.car_auto_setup('EXEC_DEFAULT', resize=not CAR, car_length=4.5)
    rig = bpy.context.object
    rig.show_in_front = False
    return rig


def put(rig, sliders):
    """Moves sliders of the rig, given by the names of their properties. Those this car lacks are skipped."""
    for name, value in sliders.items():
        if name in rig.keys():
            rig[name] = float(value)
    rig.update_tag()
    scene = bpy.context.scene
    scene.frame_set(scene.frame_current)


def bone_at(rig, name, frame=None):
    if frame is not None:
        bpy.context.scene.frame_set(frame)
    evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return evaluated.matrix_world @ evaluated.pose.bones[name].matrix


def render(name):
    scene = bpy.context.scene
    scene.render.filepath = os.path.join(OUTPUT, name)
    bpy.ops.render.render(write_still=True)
    log('saved %s' % name)


def bend_path(lead, radius, leave, origin=(0, 0)):
    """Straight ahead (-Y), through a 90 degree left-hander, then along +X. Returns the curve and its length."""
    handle = radius * 4 / 3 * math.tan(math.pi / 8)
    ahead, along = Vector((0, -1, 0)), Vector((1, 0, 0))
    start = Vector((*origin, 0))
    first, second = start + ahead * lead, start + ahead * (lead + radius) + along * radius
    end = second + along * leave
    data = bpy.data.curves.new('Path', 'CURVE')
    data.dimensions = '3D'
    data.resolution_u = 64
    spline = data.splines.new('BEZIER')
    spline.bezier_points.add(3)
    for point, (co, before, after) in zip(spline.bezier_points, (
            (start, -ahead * lead / 3, ahead * lead / 3), (first, -ahead * lead / 3, ahead * handle),
            (second, -along * handle, along * leave / 3), (end, -along * leave / 3, along * leave / 3))):
        point.handle_left_type = point.handle_right_type = 'FREE'
        point.co, point.handle_left, point.handle_right = co, co + before, co + after
    path = bpy.data.objects.new('Path', data)
    bpy.context.scene.collection.objects.link(path)
    return path, lead + math.pi / 2 * radius + leave


def drive(rig, path, bake, **follow):
    e2e.select_only([rig], rig)
    bpy.ops.object.car_rig_follow_path('EXEC_DEFAULT', curve=path.name, frame_start=1, **follow)
    end = bpy.context.scene.frame_end if follow.get('easing') == 'SPEED' else follow['frame_end']
    bpy.context.scene.frame_end = end
    bpy.ops.anim.car_physics_bake('EXEC_DEFAULT', frame_start=1, frame_end=end, **bake)
    return end


# ---------------------------------------------------------------------------------------------------------------
# Pictures

def picture_doors():
    fresh_scene()
    sky()
    ground('Floor', 400, (0, 0, 0), (.09, .09, .095))
    rig = load_car()
    put(rig, {'Door.Ft.L': 1, 'Door.Ft.R': 1, 'Door.Bk.L': 1, 'Door.Bk.R': 1})
    look((5.0, -5.6, 2.3), (0, .05, .62), 45)
    render('gtr-doors.png')


def picture_lights():
    scene = fresh_scene(samples=64, width=1200, height=675)
    sky(elevation=-1.0, turn=200, strength=.5)
    ground('Floor', 400, (0, 0, 0), (.09, .09, .095))
    rig = load_car()
    put(rig, {'Lights.head': 1, 'Lights.tail': 1})
    look((2.9, -6.9, 1.25), (.1, -1.5, .5), 42)
    render('gtr-headlights.png')
    put(rig, {'Lights.brake': 1})
    look((2.6, 6.3, 1.3), (0, 1.2, .62), 45)
    render('gtr-brakelights.png')


def picture_dashboard():
    scene = fresh_scene(samples=64, width=1200, height=675)
    sky(elevation=40, turn=20, strength=.16)
    scene.view_settings.exposure = .8
    ground('Floor', 400, (0, 0, 0), (.09, .09, .095))
    rig = load_car()
    wheel = rig.data.bones.get('Part.SteeringWheel')
    if wheel is None:
        log('no steering wheel: skipped the dashboard')
        return
    # The dials of the GT-R end at 340 km/h, and at 10,000 rpm.
    put(rig, {'Car.speed': 130, 'Car.revs': .62, 'Gauge.speed_max': 340, 'Gauge.speed_sweep': 265,
              'Gauge.revs_sweep': 265, 'Lights.head': 1})
    rig.pose.bones['Steering'].location.x = -.1
    put(rig, {})
    at = rig.matrix_world @ wheel.head_local
    look(at + Vector((0, .52, .27)), at + Vector((-.0, -.25, .02)), 26)
    render('gtr-dashboard.png')


def picture_smoke():
    scene = fresh_scene()
    sky(turn=150, strength=.075)
    ground('Road', 600, (0, 0, 0), (.05, .05, .054))
    rig = load_car()
    path, _ = bend_path(18, 13, 20)
    drive(rig, path, dict(surface='ASPHALT', tyre_marks=True, smoke=True, drift_strength=1.6, drift_onset=.7,
                          roll_per_g=math.radians(2)),
          easing='SPEED', speed=48, cornering=1.25, acceleration=.9, braking=.8)
    frame = max(range(1, scene.frame_end), key=lambda f: abs((scene.frame_set(f),
                                                              rig.pose.bones['Drift'].rotation_euler.z)[1])) + 9
    world = bone_at(rig, 'DEF-Body', frame)
    at = world.translation
    heading = (bone_at(rig, 'DEF-Wheel.Ft.L').translation - bone_at(rig, 'DEF-Wheel.Bk.L').translation).normalized()
    side = heading.cross(Vector((0, 0, 1)))
    look(at + heading * 4.2 - side * 6.2 + Vector((0, 0, 3.0)), at - heading * 2.2 + side * .1 + Vector((0, 0, -.75)), 32)
    render('gtr-smoke.png')


def picture_surfaces():
    """The same bend at the same speed on four surfaces, as a trail of the car seen from above."""
    scene = fresh_scene(samples=32, width=1400, height=1400)
    sky(elevation=50, turn=300, strength=.035)
    spacing = 30.0
    rig = load_car()
    copy = frozen_car(rig)
    rest = (rig.matrix_world @ rig.data.bones['DEF-Body'].matrix_local).inverted()
    ghosts = []
    for index, (surface, title, colour) in enumerate(SURFACES):
        origin = Vector(((index % 2) * spacing, -(index // 2) * spacing, 0))
        ground('Ground.' + surface, spacing - .8, origin + Vector((11, -13, 0)), colour,
               roughness=.25 if surface == 'ICE' else .9, scale=3)
        path, length = bend_path(12, 10, 12, origin[:2])
        # 8.5 m/s through a 10 m bend asks for 0.74 g of grip: asphalt holds it, looser ground lets go.
        end = drive(rig, path, dict(surface=surface, roughness=0, sink=0) if surface == 'CUSTOM' else
                    dict(surface=surface), easing='LINEAR', frame_end=int(round(length / 8.5 * FPS)))
        for frame in range(12, end - 6, 15):
            ghosts.append(bone_at(rig, 'DEF-Body', frame) @ rest)
        write(title, origin + Vector((17.5, -3.6, .06)), dark=surface not in {'MUD', 'ASPHALT'})
        bpy.ops.anim.car_clear_steering_wheels_rotation('EXEC_DEFAULT')
    for matrix in ghosts:
        ghost = bpy.data.objects.new('Ghost', copy)
        ghost.matrix_world = matrix
        scene.collection.objects.link(ghost)
    for obj in [rig, *rig.children_recursive]:
        obj.hide_render = True
    camera = scene.camera
    camera.data.type = 'ORTHO'
    camera.data.ortho_scale = 60
    look((26, -28, 80), (26, -28, 0), 50)
    camera.rotation_euler = (0, 0, 0)
    render('drift-surfaces.png')


def frozen_car(rig):
    """All the visible meshes of the car in one, in world space, as it stands."""
    import bmesh
    depsgraph = bpy.context.evaluated_depsgraph_get()
    whole, materials = bmesh.new(), []
    for obj in rig.children_recursive:
        if obj.type != 'MESH' or obj.hide_render or not obj.visible_get():
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = bpy.data.meshes.new_from_object(evaluated)
        mesh.transform(evaluated.matrix_world)
        slots = []
        for slot in obj.material_slots:
            if slot.material not in materials:
                materials.append(slot.material)
            slots.append(materials.index(slot.material))
        if slots:
            numbers = [slots[min(p.material_index, len(slots) - 1)] for p in mesh.polygons]
            while len(mesh.materials) < len(materials):
                mesh.materials.append(None)
            mesh.polygons.foreach_set('material_index', numbers)
        whole.from_mesh(mesh)
        bpy.data.meshes.remove(mesh)
    result = bpy.data.meshes.new('Frozen car')
    whole.to_mesh(result)
    whole.free()
    for material in materials:
        result.materials.append(material)
    return result


def write(text, location, dark):
    data = bpy.data.curves.new(text, 'FONT')
    data.body, data.size, data.align_x = text, 2.2, 'CENTER'
    colour = (.02, .02, .025) if dark else (.8, .8, .8)
    material = bpy.data.materials.new(text)
    if material.node_tree is None:
        material.use_nodes = True
    next(n for n in material.node_tree.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Base Color'].default_value = \
        (*colour, 1)
    data.materials.append(material)
    obj = bpy.data.objects.new(text, data)
    obj.location = location
    bpy.context.scene.collection.objects.link(obj)


def picture_mud():
    """The car sliding through a muddy, bumpy bend, throwing up mud and leaving tracks, as a GIF."""
    fresh_scene(samples=16, width=800, height=450)
    # The sun stays behind the camera: looking into it, wet ground glares white.
    sky(elevation=30, turn=30, strength=.075)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=400, y_subdivisions=400, size=140, location=(12, -16, 0))
    terrain = bpy.context.object
    terrain.name = 'Terrain'
    physics = sys.modules['rigacar'].physics
    for vertex in terrain.data.vertices:
        vertex.co.z = physics.road_height(vertex.co.x, vertex.co.y, .10, 5.0, 3)
    terrain.data.polygons.foreach_set('use_smooth', [True] * len(terrain.data.polygons))
    terrain.data.update()
    terrain.data.materials.append(ground_material('Mud ground', (.10, .062, .035), .7, .45, 3, .6))
    rig = load_car()
    e2e.select_only([rig], rig)
    bpy.ops.object.car_rig_set_ground('EXEC_DEFAULT', ground=terrain.name, travel=.35)
    path, _ = bend_path(12, 12, 15, (0, -2))
    end = drive(rig, path, dict(surface='MUD', tyre_marks=True, smoke=True), easing='SPEED', speed=36, cornering=.8,
                acceleration=.45, braking=.5)
    eye = Vector((13, -13.5, 3.6))

    def follow(frame):
        at = bone_at(rig, 'DEF-Body', frame).translation
        look(eye, at + Vector((0, 0, .2)), max(24, min(60, 5.2 * (at - eye).length)))
    animate('mud-drift.gif', range(1, end + 1, 2), follow, 560)


def picture_version():
    """A launch, a slide and a stop, set up and driven by the Blender this runs in, with its version written on it."""
    scene = fresh_scene(samples=12, width=480, height=270)
    sky(turn=150, strength=.075)
    ground('Road', 600, (0, 0, 0), (.05, .05, .054))
    rig = load_car()
    path, _ = bend_path(12, 11, 9)
    end = drive(rig, path, dict(surface='ASPHALT', tyre_marks=True, smoke=True, drift_strength=1.8, drift_onset=.6,
                                roll_per_g=math.radians(2)),
                easing='SPEED', speed=45, cornering=1.2, acceleration=.95, braking=.95)
    caption = bpy.data.curves.new('Caption', 'FONT')
    caption.body = 'Blender %d.%d.%d' % bpy.app.version
    caption.size = 1
    glow = bpy.data.materials.new('Caption')
    if glow.node_tree is None:
        glow.use_nodes = True
    shader = next(n for n in glow.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    shader.inputs['Emission Color'].default_value = (1, 1, 1, 1)
    shader.inputs['Emission Strength'].default_value = 1.5
    caption.materials.append(glow)
    text = bpy.data.objects.new('Caption', caption)
    scene.collection.objects.link(text)
    text.parent = scene.camera
    eye = Vector((9.5, -16.5, 1.7))

    def follow(frame):
        at = bone_at(rig, 'DEF-Body', frame).translation
        # Zoomed to keep the car the same size, with the caption held in the top left corner.
        lens = max(24, min(80, 3.7 * (at - eye).length))
        look(eye, at + Vector((0, 0, .15)), lens)
        half = 18 / lens
        text.location = (-half * .94, half * 9 / 16 * .92 - half * .1, -1)
        text.scale = [half * .13] * 3
    animate('blender-%d.%d.gif' % bpy.app.version[:2], range(1, end + 1, 2), follow, 480)


def animate(name, frames, prepare, width):
    """Renders frames and joins them into a GIF. Finished frames are kept, so a long one can be continued."""
    scene = bpy.context.scene
    folder = os.path.join(OUTPUT, os.path.splitext(name)[0] + '-frames')
    os.makedirs(folder, exist_ok=True)
    for number, frame in enumerate(frames):
        picture = os.path.join(folder, 'frame_%04d.png' % number)
        if os.path.exists(picture):
            continue
        prepare(frame)
        scene.render.filepath = picture
        bpy.ops.render.render(write_still=True)
        log('%s: frame %d of %d' % (name, number + 1, len(frames)))
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        log('ffmpeg not found: skipped the GIF')
        return
    graph = ('fps=%d,scale=%d:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=256:stats_mode=full[p];'
             '[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle' % (FPS // 2, width))
    subprocess.run([ffmpeg, '-y', '-loglevel', 'error', '-framerate', str(FPS // 2), '-i',
                    os.path.join(folder, 'frame_%04d.png'), '-vf', graph, '-loop', '0',
                    os.path.join(OUTPUT, name)], check=True)
    if OUTPUT == IMAGES:
        shutil.rmtree(folder)
    log('saved %s (%.1f MB)' % (name, os.path.getsize(os.path.join(OUTPUT, name)) / 1e6))


def main():
    e2e.import_addon()
    pictures = {name[8:]: make for name, make in globals().items() if name.startswith('picture_')}
    wanted = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else list(pictures)
    os.makedirs(OUTPUT, exist_ok=True)
    for name in wanted:
        pictures[name]()
    log('done')
    sys.stdout.flush()
    os._exit(0)


main()
