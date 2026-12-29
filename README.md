# Rigacar

[![Works on Blender 5.2 LTS](https://img.shields.io/badge/Blender-5.2_LTS_%E2%9C%93-2ea44f)](#which-blender-versions-work)
[![Works on Blender 4.5 LTS](https://img.shields.io/badge/Blender-4.5_LTS_%E2%9C%93-2ea44f)](#which-blender-versions-work)
[![Works on Blender 4.2 LTS](https://img.shields.io/badge/Blender-4.2_LTS_%E2%9C%93-2ea44f)](#which-blender-versions-work)

**Car rigs for Blender in seconds, now with physics.** Rigacar finds the wheels, doors and lights of your car model and builds a
complete animation rig from them. Then it animates the wheels, the steering, drifts, the suspension, tyre marks and smoke for you, on
any surface from dry asphalt to mud and ice.

![A blue GT-R style sedan drifting through two bends, its motion baked by Rigacar](docs/images/gtr-drift.gif)

*The car follows a curve, and one physics bake on asphalt adds the rest: the slides, the counter-steer, the spinning wheels and the
body leaning on its springs. [See how it was set up](#example-drifting-a-gt-r).*

## Which Blender versions work

Each animation was rigged, driven, baked and rendered in the Blender version written on it.

| Blender 5.2 LTS | Blender 4.5 LTS | Blender 4.2 LTS |
|:---:|:---:|:---:|
| ![The GT-R drifting, made in Blender 5.2](docs/images/blender-5.2.gif) | ![The same drift, made in Blender 4.5](docs/images/blender-4.5.gif) | ![The same drift, made in Blender 4.2](docs/images/blender-4.2.gif) |
| ✅ Works: 352 of 352 checks | ✅ Works: 352 of 352 checks | ✅ Works: 352 of 352 checks |

| Blender | Status |
|---|---|
| **5.2 LTS** (5.2.2) | ✅ Tested, every feature |
| **4.5 LTS** (4.5.5) | ✅ Tested, every feature |
| **4.2 LTS** (4.2.23) | ✅ Tested, every feature |
| 4.3, 4.4, 5.0, 5.1 | ✅ Tested: all 352 checks pass (4.3.2, 4.4.3, 5.0.1, 5.1.2) |
| 4.0, 4.1 | ✅ Tested: all 352 checks pass (4.0.2, 4.1.1). Installed as a legacy add-on |
| 3.x and older | ❌ Doesn't work. Please upgrade: [download the latest Blender](https://www.blender.org/download/), it's free |

---

## Contents

- [Which Blender versions work](#which-blender-versions-work)
- [Try it with this car](#try-it-with-this-car)
- [What's new](#whats-new)
- [Install](#install)
- [Quick start](#quick-start)
- [Example: drifting a GT-R](#example-drifting-a-gt-r)
- [Automatic set-up](#automatic-set-up)
- [Preparing a car by hand](#preparing-a-car-by-hand)
- [The rig and its controls](#the-rig-and-its-controls)
- [Driving the car](#driving-the-car)
- [Bumpy roads and terrain](#bumpy-roads-and-terrain)
- [Car physics](#car-physics)
- [Tyre marks, smoke and dust](#tyre-marks-smoke-and-dust)
- [Doors, lights and dashboard](#doors-lights-and-dashboard)
- [Baked channels](#baked-channels)
- [Scripting and render farms](#scripting-and-render-farms)
- [Troubleshooting](#troubleshooting)
- [Development and tests](#development-and-tests)
- [Changelog](#changelog)
- [Credits and licence](#credits-and-licence)

---

## Try it with this car

| | |
|:---:|:---:|
| ![A cream hatchback with its right blinkers on](docs/images/hatchback.png) | ![Its rear lights at night: left blinkers, then braking](docs/images/hatchback-lights.gif) |

**[Download the hatchback](https://github.com/Reubencfernandes/rigacar/releases/download/v9.2.0/rigacar-hatchback.blend)** (35 MB), a free
car with a full interior, ready to be rigged:

1. [Install Rigacar](#install) 9.2 and open the file.
2. Press **A** in the 3D viewport to select the whole car.
3. Press **N**, open the **Rigacar** tab and press **Rig Car Automatically**.

It finds the wheels, 4 doors, the boot, the bonnet, the steering wheel, the pedals, the headlights, the brake lights and the
blinkers. Then [drive it along a curve](#driving-the-car), bake the physics and [add blinkers](#blinkers) before the bends. The car has
1.6 million triangles, so an older computer may be slow with it.

The car is by Reuben Fernandes, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): use it for anything, as long as you
give credit.

---

## What's new

**9.2** adds [blinkers](#blinkers) that flash when you say, lamps [with an effect of their own](#lamps-with-an-effect-of-their-own), and
[a car to try it all with](#try-it-with-this-car). **9.1** brought:

| | |
|:---:|:---:|
| ![The GT-R with its four doors open](docs/images/gtr-doors.png) | ![The GT-R sliding through a bend, smoke pouring off its rear tyres](docs/images/gtr-smoke.png) |
| Doors, boot and bonnet that open | Tyre marks, smoke, dust, spray and mud |
| ![The GT-R at dusk with its headlights on](docs/images/gtr-headlights.png) | ![The GT-R from behind, braking](docs/images/gtr-brakelights.png) |
| Working headlights | Brake lights that follow the driving |

- **Rig Car Automatically.** Select the car, press one button. It finds the wheels by their shape, so the parts can have any name or
  none, face any way and be any size. It even cuts the wheels out of a car made of a single mesh.
- **Doors, lights and dashboard.** Doors, boot, bonnet, headlights, brake lights, reversing lights, steering wheel, pedals,
  speedometer and rev counter all work, on the cars that have them. What a car lacks is left out.
- **Tyre marks, smoke and dust.** Switch each on or off, and set the colour, width, darkness, amount, size and more.
- **Real speed.** Follow Path can drive at a speed in km/h or mph. It pulls away, brakes before each bend and stops at the end.
- **Better physics.** Tyres now spin or lock when more is asked than they can hold, on any surface, and share their grip between
  cornering and braking.
- **Terrain fixes.** Wheels no longer sink where the ground rises above them, nor hop where the car drives along an edge of the mesh.

The [changelog](#changelog) lists every change, and what came with 9.0.

---

## Install

1. Download **`rigacar-v9.2.0.zip`** from the [releases](https://github.com/Reubencfernandes/rigacar/releases).
   Don't use GitHub's *Code > Download ZIP*: that folder is named `rigacar-master` and Blender won't import it.
2. In Blender, open **Edit > Preferences > Get Extensions**, click the **⌄** menu at the top right and choose
   **Install from Disk…**. Pick the zip. (On Blender 4.0 and 4.1: **Edit > Preferences > Add-ons > Install…**.)
3. Rigacar is enabled straight away. It appears in the 3D viewport's sidebar (press **N**) as the **Rigacar** tab, and under
   **Add > Armature**.

**To update**, download the newer zip and install it the same way: it replaces the old version. Rigacar never goes online by itself.

To install from the source instead, link or copy this repository into Blender's add-ons folder as a folder named `rigacar`.

---

## Quick start

1. **Rig the car.** Select all of its parts, open the **Rigacar** tab in the sidebar (press **N**) and press
   **Rig Car Automatically**.
2. **Check it.** If the car now drives backwards, choose its **Front** in the panel at the bottom left. If a part was missed, select it
   and use **Mark Part As** (see [below](#automatic-set-up)).
3. **Drive the car.** Select a curve, then the rig, and press **Follow Path**. Or animate the **Root** bone by hand in Pose mode.
4. **On rough ground, set the ground.** Press **Set Ground** and pick your terrain mesh.
5. **Bake the physics.** Press **Bake Car Physics**, choose a surface, tick **Tyre Marks** or **Smoke and Dust** if you want them, and
   press **OK**.
6. Play the animation. To start over, press **Clear baked animation** and bake again.

![Rigacar's tab in the sidebar: Follow Path, the bake buttons, Set Ground and the live physics values](docs/images/ui-sidebar.png)

---

## Example: drifting a GT-R

![The GT-R mid-drift, front wheels steered into the slide](docs/images/gtr-still.png)

This car has about 1,000 separate parts, down to the seats, the dashboard and the stitching.

1. **Rig it.** Select everything and press **Rig Car Automatically**. In four to seven seconds it finds the 4 wheels and their
   calipers, 4 doors, the boot, the bonnet, the steering wheel, 2 pedals, the speedometer, the rev counter and the lamps.
2. **Draw the road.** The path is an 88 m curve with a left bend of 15 m radius and a right bend of 17 m.
3. **Follow Path** with *Constant* speed over 151 frames at 24 fps, which is 14 m/s (50 km/h).
4. **Bake Car Physics** with the settings below. The bends ask for more grip than the tyres have, so the rear slides out to
   30° in the first bend and swings over to 25° the other way in the second.

![The rig in Pose mode, with the curve the car follows](docs/images/gtr-rig.png)

The same drive as a script, with the rig selected:

```python
import bpy
from math import radians

bpy.ops.object.car_rig_follow_path(curve='Drive Path', frame_start=1, frame_end=151, easing='LINEAR')
bpy.ops.anim.car_physics_bake(
    frame_start=1, frame_end=151, surface='ASPHALT',
    grip=.92, drift_onset=.75, drift_strength=1.6,           # slide a little sooner and harder
    suspension_frequency=2.2, suspension_damping=.55,        # stiff, like a sports car
    roll_per_g=radians(1.7), pitch_per_g=radians(1.5))
```

The road and the camera move are ordinary Blender objects added around the car. The tyre marks in this animation were too, as it was
made with version 9.0; from 9.1 on Rigacar [makes them](#tyre-marks-smoke-and-dust).

---

## Automatic set-up

![Rig Car Automatically in the sidebar, with the GT-R selected](docs/images/ui-setup.png)

Select every part of the car and press **Rig Car Automatically**. It needs no names and no preparation:

- **Wheels** are found by their shape: round, touching the ground, and in pairs. Names in several languages help when they exist.
  Tyres, rims, discs and bolts are gathered into one wheel, and calipers are kept from spinning.
- **One big mesh?** When the wheels are loose pieces of a larger mesh, they are cut out of it.
- **Which way it faces** comes from names such as *headlight*, or else from the shape. The car is turned to face **-Y**, as the rig needs.
- **It isn't only for cars.** Trucks with more axles, three-wheelers and motorcycles work too.

| Option | Meaning |
|---|---|
| **Front** | Which way the car faces now, if the guess was wrong |
| **Stand on the Floor** | Moves the car up or down so its wheels touch the floor |
| **Resize**, **Length** | Scales a toy-sized model to a real length. The physics works in metres |
| **Hidden Parts Too** | Brings along hidden objects inside the car |
| **Doors, Lights and Dashboard** | Also sets up [the parts that move](#doors-lights-and-dashboard) |

**When it can't find a part**, it says which one. Select that part and choose what it is under **Mark Part As**: a wheel, a caliper, a
door, a lamp, a pedal and so on. In Edit mode the same menu cuts out the selected faces first, so a door that is only drawn on the
body can still open. Then press the button again.

---

## Preparing a car by hand

You can also name the parts yourself and add the rig in two steps: **Add > Armature > Car (deformation rig)**, then **Generate** in the
Rigacar tab. Rigacar then finds the parts from their names and measures them from their geometry.

- **Orientation.** The car faces **-Y**, with **+Z** up and its wheels resting on the grid floor (z = 0). Rigacar measures each
  wheel's radius from its height above the floor.
- **Scale.** Model the car at its real size, in metres. The physics works in real units: a toy-sized car would need toy-sized
  speeds to drift.
- **Names.** Each part's name must **end with** its role. Dots, dashes, underscores and spaces all work as separators, and case
  doesn't matter.

  | Part | Name ends with | Required |
  |---|---|---|
  | Body (with any children: doors, spoiler…) | `Body` | yes |
  | Front left / right wheel | `Wheel.Ft.L`, `Wheel.Ft.R` | yes |
  | Back left / right wheel | `Wheel.Bk.L`, `Wheel.Bk.R` | yes |
  | Brake calipers | `WheelBrake.Ft.L`, `WheelBrake.Bk.R`, … | no |
  | Extra wheels (trucks, 6-wheelers) | `Wheel.Bk.L.001`, `Wheel.Bk.L.002`, … | no |

  For example `MyCar-wheel_ft_l` or `Sedan Wheel.Bk.R` are both found.
- **Parts can be anywhere in a hierarchy.** Scaled parts, parts with parents and collection instances all work. The car stays
  exactly where it is when rigged.
- **No matching parts?** Rigacar adds a generic rig: adjust it in the *Add car deformation rig* panel straight after adding it, or
  move its bones in Edit mode, then parent your meshes to the `DEF-` bones.

---

## The rig and its controls

![The generated rig: Root, Drift, Steering, Suspension, wheel, damper and ground sensor controls](docs/images/rig-controls.png)

| Control | Shape | What it does |
|---|---|---|
| **Root** | blue arrow outline under the car | Moves and turns the whole car. Animate it, or let **Follow Path** drive it. |
| **Drift** | blue curved arrow behind the car | Turns the car about its front axle: slides and drifts. Physics keys it; you can key it too. |
| **Steering** | green double arrow ahead of the car | Slide it left or right to steer the front wheels. Baked steering adds to it. |
| **Suspension** | orange arrows above the car | Move it to pitch (forward/back), roll (left/right) and lift (up/down) the body by hand. |
| **Wheel.Ft.L** … | green circles on the wheels | Rotate a wheel by hand, on top of the baked spin. |
| **WheelBrake.Ft.L** … | inner circle | Scale it down (Y from 1 to 0.5) to brake: the wheel bake slows the wheel down to a lock. |
| **WheelDamper.Ft.L** … | orange springs | Raise or lower one corner of the body. |
| **GroundSensor.*** | red outlines under the wheels | Follow the ground. Each wheel has one, each axle too. Move them up and down by hand, or let them follow a ground mesh. |

The **Rigacar** tab also offers:

- **Wheels on Y axis.** Spins the wheels live when you move the Root bone along Y, with no baking. Useful for quick previews.
- **Pitch factor / Roll factor.** How much the wheels' heights pitch and roll the body.

Bones live in bone collections: `CarRig_Default_Ctrls` is the only visible one. The others hold the deformation (`DEF-`) and
mechanism (`MCH-`) bones and the custom shapes.

---

## Driving the car

### Along a curve: Follow Path

1. Draw a curve for the road. Apply its scale (**Object > Apply > Scale**): a scaled curve stretches the car in bends.
2. Select the curve, then **Shift**-select the rig, and press **Follow Path** in the Rigacar tab.
3. Pick the start frame and how the **Speed** changes: *Ease In and Out* pulls away and stops smoothly, *Constant* keeps one speed, and
   *Real Speed* drives at a speed you choose. **Reverse** drives the curve backwards.

With **Real Speed** the car drives like someone is at the wheel, and the last frame follows from the speed:

| Setting | Meaning |
|---|---|
| **Speed** | The fastest it goes, in km/h or mph |
| **Slow Down for Bends**, **Cornering** | Brakes before each bend to the speed it can be taken at. 0.4 g is a calm drive and 0.9 g the limit on dry asphalt; more makes the car drift |
| **Acceleration**, **Braking** | How hard it pulls away and brakes, in g |
| **Start From Rest**, **Stop at the End** | Switch them off for a car that is already moving |
| **Fit Scene Length** | Ends the scene when the car arrives |

The car then sits exactly on the curve. Follow Path moves the armature object to the world origin and clears its rotation, because
Blender's Follow Path constraint adds the curve's position to wherever the bone already is. With any offset the car would run along a
parallel curve and crab sideways in bends.

To change the speed along the path, edit the keys of the **Offset Factor** (in the `Root` group) in the Graph Editor.

### By hand

Animate the **Root** bone in Pose mode, as you would any control. Turn it to face the way it drives: the steering is computed from
the path its front axle follows.

> Animate the **Root bone**, not the armature object. The bakes follow the Root bone and will tell you when only the object moves.

---

## Bumpy roads and terrain

![Set Ground: the front wheel climbs a mound, the rear wheel drops into a dip, and the body pitches between them](docs/images/terrain.png)

Each wheel and each axle has a **ground sensor** that sticks to the ground. Press **Set Ground** in the Rigacar tab's **Physics**
panel to make all of them follow one mesh:

| Option | Meaning |
|---|---|
| **Ground** | The terrain or road mesh. Modifiers count, so a displaced or sculpted terrain works. Leave it empty to drive on the flat floor again. |
| **Method** | **Raycast** (recommended) casts each sensor straight down onto the ground, or up when the wheel sits below it: it follows bumps, ramps and hills. **Nearest Surface** snaps to the closest point, as Rigacar always did. |
| **Suspension Travel** | How far each wheel may move up or down from its axle to follow bumps (default 0.2 m). The axles follow the larger slopes on their own. |

The **Ground Sensors** panel below it still lets you tune each sensor apart: its target, its influence and its travel.

For small bumps you don't want to model, such as gravel, potholes and ruts, let the physics bake add **Roughness** instead (see
below).

---

## Car physics

**Bake Car Physics** watches how the Root bone moves through your animation and adds what a real car would do along that path.
It needs no simulation cache and leaves you plain keyframes to edit.

![Bake Car Physics: surface, drift, steering, wheels and suspension settings](docs/images/ui-physics-bake.png)

### Surfaces

The same bend at the same speed (8.5 m/s through a 10 m radius, which asks for 0.74 g of grip) on four surfaces:

![Asphalt holds the line; gravel slides a little; mud and ice slide wide and fishtail on the way out](docs/images/drift-surfaces.png)

| Surface | Grip | Roughness | Bump size | Tyre sink | Character |
|---|---|---|---|---|---|
| Asphalt | 1.0 | 0 | 2 m | 0 | Full grip, smooth |
| Wet Asphalt | 0.7 | 0 | 2 m | 0 | Less grip, smooth |
| Gravel | 0.6 | 1.2 cm | 0.6 m | 1 cm | Fine vibration, slides easily |
| Dirt Track | 0.55 | 2.5 cm | 1.2 m | 1.5 cm | Bumps and potholes, loose grip |
| Mud | 0.35 | 3 cm | 1.5 m | 6 cm | Little grip, ruts, the tyres sink in |
| Sand | 0.45 | 2 cm | 2.5 m | 5 cm | Soft dunes, the tyres sink in |
| Snow | 0.25 | 1 cm | 1 m | 4 cm | Slippery, the tyres sink a little |
| Ice | 0.1 | 0 | 2 m | 0 | Almost no grip, smooth |
| Custom | – | – | – | – | Starts from the last preset; edit any value |

**Grip** is the tyres' friction: they hold a lateral acceleration of up to grip × 9.81 m/s². **Seed** changes the pattern of the bumps.

On mud, over bumpy ground, the same bake adds wheelspin, sinking tyres and wheels that ride the ruts:

![The GT-R sliding through a muddy, bumpy bend, its motion, its tracks and the flying mud made by Rigacar](docs/images/mud-drift.gif)

### What it bakes

Each part can be switched off in the dialog.

| Part | What happens | Settings |
|---|---|---|
| **Drift** | When a corner asks for more than **Onset** × grip, the rear slides out, more so the further past the limit. A spring eases the car into the slide and lets it swing back, often with a fishtail. The front wheels counter-steer. | **Strength**: how fast the slide grows. **Max Angle**: the largest slide (40°). **Onset**: the share of grip a corner may use before sliding (0.8). |
| **Steering** | Steers the front wheels along the path. | **Steering Factor** scales it. **Smoothing** averages it over a few frames, so the wheels don't twitch on uneven curves. |
| **Wheels** | Spins each wheel from the distance it rolls. Driven wheels spin when pulling away harder than their grip allows, and while sliding sideways. Any wheel locks when braking harder than its grip. Outer wheels turn more than inner ones in bends. | **Drive**: rear, front or all wheels. **Wheelspin**, **Brake Lock** and **Drift Spin** strengths. |
| **Suspension** | The body is a mass on springs. It squats when accelerating, dives when braking and leans out of corners, in proportion to the acceleration. It lags behind bumps and slopes, overshoots and settles. Rough ground shakes each wheel, and the springs soften that shaking for the body. Soft ground lets wheels and body sink. | **Frequency**: bounces per second, about 1 for a soft saloon and 2.5 for a race car. **Damping**: below 1 the body bounces, at 1 it settles without overshoot. **Pitch per g** and **Roll per g**: how far the body tips under 1 g. |
| **Dashboard** | Works out the speed, the engine revs, the accelerator and brake pedals, and the brake and reversing lights from the motion. | **Speed In** km/h or mph. **Top Speed**: the speed at the red line in top gear. **Brake Lights When Stopped**. |

Here is a launch, a corner and a stop on loose ground (grip 0.5), as baked. Orange is **Body.pitch**, the nose rising under
acceleration and diving under braking. Blue is **Body.roll**, leaning out of the corner and rocking back on the exit. Green is
**Drift**, the rear sliding out through the bend.

![The baked Body.pitch, Body.roll and Drift curves in the Graph Editor](docs/images/physics-curves.png)

### How it works

The models are simple on purpose: Rigacar animates a car along a path you chose, and physics adds the secondary motion on top.
The code is in `physics.py`, plain Python you can read and test without Blender.

- **Sprung body.** A second-order spring-damper, `x'' = ω²(base + target − x) + 2ζω(base' − x')`, follows the chassis the rig already
  moves (`base`) plus the weight transfer (`target`). It runs once each for heave, pitch and roll, in 8 sub-steps a frame.
- **Weight transfer.** The target pitch is *pitch per g × longitudinal acceleration / g*, and the roll is the same with lateral
  acceleration. Both saturate smoothly at twice the per-g value.
- **Drift.** The target slide is *max angle × tanh(strength × excess / limit)*, where *limit = grip × g*, and *excess* is how far
  the lateral acceleration goes past *onset × limit*. A tyre has one grip to share, so braking or accelerating in a corner lowers that
  onset (the friction circle). A spring at 1 Hz, damped at 0.7, follows that target. There is no slide below
  1 m/s, for parking manoeuvres.
- **Wheel slip.** A tyre slips a little whenever it pushes: about 3% at half its grip and 10% at its limit. Asked for more than its
  grip, a driven wheel spins up, gaining 3 m/s each second for every m/s² too much, to 14 m/s at most, and a braked wheel locks. What
  counts is the share of the grip in use, so a gentle start on ice holds and a brutal one on asphalt spins. Slip eases in over 0.12 s.
- **Engine.** The revs run through a six-speed gearbox that changes up later under full throttle.
- **Rough ground** is smooth noise fixed in the world. A rear wheel meets the bump the front wheel met a moment earlier, and a car
  standing still doesn't shake.
- **Accelerations** come from the evaluated motion of the rig at each frame. Constraints, Follow Path and drivers all count. They
  are averaged over a few frames, so keys at sharp corners of a path don't spike them.

Quantities are in SI units, via the scene's **Unit Scale** and the rig's scale. Keyframes are thinned to those linear
interpolation can't recover (Ramer–Douglas–Peucker), within the **Keyframe tolerance**.

### Tips

- **Bake again after changing the animation.** Baked keys don't follow edits to the path or the Root.
- **Speed sells it.** A drift needs a corner taken fast for its surface. On asphalt, try 20 m/s through a 30 m radius. In mud, even
  9 m/s through 11 m slides.
- **Keep hand-made drift.** Physics replaces Drift keys only inside the baked frame range. **Clear baked animation** removes only
  baked drift keys, which are marked as *Jitter* keyframes, so your own keys stay.
- **Only want the classic bakes?** **Bake Steering Only** and **Bake Wheels Only** keep Rigacar's classic behaviour, without slip or drift.

---

## Tyre marks, smoke and dust

![The GT-R sliding through a bend, smoke pouring off its rear tyres](docs/images/gtr-smoke.png)

Both are off unless you ask for them. Tick **Tyre Marks** or **Smoke and Dust** in **Bake Car Physics**, or switch them on later in the
**Effects** panel and press **Update Effects**. They come from the baked slip of each tyre, so they appear exactly where a wheel spins,
locks or slides, and a calm drive leaves none.

The surface decides what they look like: skid marks and smoke on asphalt, spray on wet roads, dust on gravel, dirt, sand and snow, tracks
and flying mud in mud. On soft ground the wheels leave a track wherever they roll. Marks follow the ground, bumps included.

| Tyre marks | |
|---|---|
| **Wheels** | All of them, the front ones or the rear ones |
| **Where** | Only where a tyre slides, or a continuous track |
| **Starts At** | How fast a tyre must scrub over the ground to leave a mark, in m/s |
| **Width**, **Darkness**, **Soft Edges**, **Tread** | The look of the mark |
| **Fade After** | Seconds until a mark is gone. 0 keeps them |
| **Match the Surface**, **Colour** | The colour that suits the surface, or your own |

| Smoke and dust | |
|---|---|
| **Kind** | From the surface, or tyre smoke, dust, spray, or mud and stones |
| **Starts At** | How fast a tyre must scrub over the ground to smoke, in m/s |
| **Amount**, **Thickness**, **Size**, **Lasts**, **Seed** | How much there is and how it spreads |
| **Match the Surface**, **Colour** | The colour that suits the surface, or your own |

The marks are a mesh and the smoke is drawn by geometry nodes: no simulation, no cache, and any frame can be rendered on its own. Colour,
darkness and thickness change at once. Press **Update Effects** after changing anything else.

---

## Doors, lights and dashboard

![The driver's view: the needles, the pedals and the steering wheel follow the driving](docs/images/gtr-dashboard.png)

**Rig Car Automatically** sets these up as well. For a car you rigged by hand, press **Set Up Doors, Lights and Dashboard**. Each part
the car has gets a slider in the Rigacar tab, which you can keyframe:

| Slider | What it does |
|---|---|
| **Doors**, **Boot**, **Bonnet** | 0 is closed and 1 open. Mirrors, glass and handles move with their door. Doors can be hinged, rear-hinged, scissor, gullwing or sliding |
| **Headlights** | Lights the lamps and a beam on the road |
| **Rear Lights**, **Brake Lights**, **Reversing** | The physics bake switches the last two by itself |
| **Left Blinkers**, **Right Blinkers** | Flash that side. See [Blinkers](#blinkers) |
| **Flashes per Second** | How fast the blinkers flash |
| **Brightness** | Of every lamp together |
| **Speed**, **Revs**, **Accelerator**, **Brake** | Baked from the driving. They move the needles and the pedals |
| **Steering Ratio** | Turns of the steering wheel for each turn of the front wheels |
| **Dial Ends At**, **Speed Sweep**, **Speed Zero** … | Match the needles to the numbers on your dials |

- Parts are recognised by name. For parts without a telling name, use **Mark Part As**, then set them up again.
- Not every car has everything: a part that isn't there gets no slider. A car without modelled headlights still gets its beams,
  placed by the shape of the car.
- When a car has two needles that don't say what they show, the longer one becomes the speedometer. Mark them if it is the other way.
- Lamps glow through a copy of their own material, so nothing else that uses that material lights up.

### Blinkers

Blinkers are recognised by names such as *blinker*, *indicator* or *turn signal*, or marked as **Blinker** with **Mark Part As**. The
side comes from where they sit on the car. They stay off until you say when:

1. Select the rig and go to the frame where the driver starts signalling.
2. Press **Add Blinkers…** in the Rigacar tab, and choose **Left**, **Right** or **Hazard Lights**, and the first and last frame.
3. Repeat for each bend. **Off** takes the blinkers out of the frames you give.

Signalling one side switches the other off, and every signal starts with a whole flash. The physics bake leaves your signals alone. A
single mesh with the lamps of both sides can only flash as a whole: cut one side out in Edit mode with **Mark Part As**.

### Lamps with an effect of their own

For blinkers that sweep or brake lights that pulse, build the effect in the lamp's material and give it **Value** nodes with these
*names* (Node tab of the sidebar, not the label). Rigacar connects them to the rig and adds no glow of its own:

| Value node | What it receives |
|---|---|
| `Lights.left`, `Lights.right` | 1 while that side is signalling |
| `Lights.flash` | How far the current flash has come, from 0 to 1 |
| `Lights.brake`, `Lights.tail`, `Lights.head`, `Lights.reverse`, `Lights.power` | The slider of that name |
| `Lights.seconds` | Time in seconds, for effects that keep moving |

---

## Baked channels

Bakes write custom properties on the rig object, driving bones through drivers. You can key, tweak or clear them like any property.

| Channel | Unit | Written by | Effect |
|---|---|---|---|
| `Wheel.rotation.Ft.L` … | radians | wheels | Spin of each wheel |
| `Steering.rotation` | – | steering | Steering, added to the Steering control |
| `Body.pitch` | radians | suspension | Nose up (+) or down (−) |
| `Body.roll` | radians | suspension | Lean to the car's right (+) or left (−) |
| `Body.heave` | scene units | suspension | Lift (+) or sink (−) of the body |
| `Wheel.bump.Ft.L` … | scene units | suspension | Height of a wheel (and its brake) over the road |
| `Tyre.slip.Ft.L` … | m/s | wheels | How fast the tyre scrubs over the ground. Makes the marks and the smoke |
| `Car.speed` | km/h or mph | dashboard | Turns the speedometer needle |
| `Car.revs` | 0 to 1 | dashboard | Turns the rev counter needle |
| `Car.throttle`, `Car.brake` | 0 to 1 | dashboard | Press the pedals |
| `Lights.brake`, `Lights.reverse` | 0 or 1 | dashboard | Switch the lamps |
| `Lights.left`, `Lights.right`, `Lights.blink_start` | 0 or 1, frame | Add Blinkers | Switch the blinkers, and the frame their flashing is counted from |
| `Drift` bone, Z rotation | radians | drift | The Drift control itself, keyed as *Jitter* keyframes |

Rigs from Rigacar 8 and older gain the `Body.*` and `Wheel.bump.*` channels the first time they bake physics: there's no need to
rebuild them.

---

## Scripting and render farms

Every operator runs from Python, in the background too, without a window:

```python
import bpy

# Select the car's parts first; the rig picks them up from the selection.
bpy.ops.object.car_auto_setup()
rig = bpy.context.object

bpy.ops.object.car_rig_set_ground(ground='Terrain', method='PROJECT', travel=0.3)
bpy.ops.object.car_rig_follow_path(curve='Road', frame_start=1, easing='SPEED', speed=60, speed_unit='KMH')
end = bpy.context.scene.frame_end  # set by Follow Path: the frame the car arrives
bpy.ops.anim.car_physics_bake(frame_start=1, frame_end=end, surface='MUD', drive='AWD', tyre_marks=True, smoke=True)

bpy.ops.anim.car_blinkers(side='LEFT', frame_start=20, frame_end=90)

rig['Lights.head'] = 1.0
rig['Door.Ft.L'] = 0.5
```

| Operator | Purpose |
|---|---|
| `object.car_auto_setup` | Find the parts of the selected car and rig it |
| `object.car_mark_part` | Say what the selected objects or faces are |
| `object.car_set_up_parts` | Set up the doors, lights and dashboard of a rigged car |
| `anim.car_blinkers` | Flash the blinkers of one side, or both, from one frame to another |
| `object.car_update_effects` | Make the tyre marks and smoke again from the last bake |
| `object.armature_car_deformation_rig` | Add the deformation rig from the selected parts |
| `pose.car_animation_rig_generate` | Generate the animation rig |
| `pose.car_animation_add_brake_wheel_bones` | Add brake controls to the selected wheels |
| `object.car_rig_follow_path` | Drive the car along a curve |
| `object.car_rig_set_ground` | Make the ground sensors follow a mesh |
| `anim.car_physics_bake` | Bake drift, steering, wheels, suspension, dashboard and effects |
| `anim.car_steering_bake` / `anim.car_wheels_rotation_bake` | The classic single bakes |
| `anim.car_clear_steering_wheels_rotation` | Clear baked animation |

---

## Troubleshooting

- **Installing reports "No module named rigacar-…" or does nothing.** Install the release zip, not GitHub's *Download ZIP*.
- **"Rigacar needs Blender 4.0 or newer".** Upgrade Blender: 4.2 LTS, 4.5 LTS and 5.2 LTS are [the tested versions](#which-blender-versions-work).
- **Most of the Rigacar tab is missing.** The driving and baking panels show while a car rig is the active object. Select the rig.
- **"No wheels found".** The wheels aren't round enough to recognise, or are joined to the body. Select them, or their faces in Edit
  mode, and use **Mark Part As**.
- **The car drives backwards.** Undo, press **Rig Car Automatically** again and choose the **Front** yourself.
- **There are no tyre marks or smoke.** The tyres don't slide enough. Drive faster, lower **Starts At**, or choose **Where** > a
  continuous track, then press **Update Effects**.
- **The needles point at the wrong numbers.** Adjust **Dial Ends At**, **Speed Zero** and **Speed Sweep** to your dial.
- **Only one big bone appears, or the car doesn't move with the rig.** Select *every* part of the car before adding the deformation
  rig, and check the names end with `Body`, `Wheel.Ft.L` and so on.
- **The wheels are the wrong size or float.** Model the car facing -Y with its wheels on the floor (z = 0).
- **The bake does nothing, or says only the armature object moves.** Animate the **Root** bone in Pose mode, or use **Follow Path**,
  which puts the constraint on the Root bone.
- **The car crabs sideways in bends, or runs beside its curve.** The armature object isn't at the world origin: Blender's Follow
  Path adds the curve to the rig's own position. Use the **Follow Path** button, which takes care of it, or clear the armature's
  location yourself (**Alt+G**).
- **The car follows a curve but stretches in bends.** Apply the curve's scale (**Object > Apply > Scale**).
- **The car doesn't move along a curve at all.** The curve's *Path Animation* is off. That's common for curves made by scripts or
  converted from meshes. **Follow Path** turns it on.
- **The car doesn't drift.** The corner isn't fast enough for the surface's grip. Lower the **Onset**, choose a looser surface, or
  drive faster. Check the scene's unit scale: physics assumes a real-sized car.
- **The car drifts too much on asphalt.** The path is faster than a real car could take it. Raise the **Onset**, or lower the
  **Strength** or **Max Angle**.
- **The front wheels twitch.** Raise the steering **Smoothing**, or give the curve fewer, smoother control points.
- **The wheels sink through a bump or float over a dip.** Raise the **Suspension Travel** in **Set Ground**.

---

## Development and tests

```
rigacar/
├── __init__.py             panels, registration, bl_info (legacy add-on)
├── blender_manifest.toml   extension manifest (Blender 4.2+)
├── car_rig.py              deformation rig, animation rig generation, physics channels
├── bake_operators.py       steering and wheel bakes, clearing
├── physics.py              vehicle dynamics: plain Python, no Blender needed
├── physics_operators.py    physics bake, Set Ground, Follow Path
├── detection.py            finds wheels and parts by shape and name: plain Python
├── setup_operators.py      Rig Car Automatically, Mark Part
├── equipment.py            doors, lights and dashboard
├── effects.py              tyre marks, smoke and dust
├── widgets.py              control shapes
├── tests/
│   ├── test_physics.py     unit tests of the dynamics (any Python)
│   ├── test_detection.py   unit tests of the part finding (any Python)
│   ├── features.py         set-up, parts, speed and effects on many kinds of car
│   ├── e2e.py              end-to-end tests inside Blender, with a window
│   ├── background.py       the same pipeline in background mode
│   ├── matrix.sh           e2e on several Blender versions (Linux)
│   └── fixtures/           Kenney's CC0 sports sedan
└── docs/
    ├── capture.py          takes this readme's pictures of the viewport and the interface
    ├── render.py           renders its realistic pictures and animations
    └── images/
```

Run the tests from the repository root:

```bash
# Dynamics and part finding, with any Python 3
python -m unittest discover -s tests -p "test_*.py"

# Everything inside Blender (it opens a window for a few seconds; on a headless Linux, use xvfb-run)
blender --factory-startup --python tests/e2e.py

# Background mode, as scripts, render farms and CI run it
blender --background --factory-startup --python tests/background.py

# Automatic set-up, working parts, real speed and effects, on many kinds of car
blender --background --factory-startup --python tests/features.py
```

On Windows, Blender lives in `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe`. The end-to-end test links the
repository as an add-on through a symlink, or through a junction on Windows when symlinks aren't allowed. It builds cars, rigs
them, drives them, bakes every kind of physics on several surfaces, and checks the results numerically. The three Blender suites make
334 checks, all passing on Blender 5.2.2, 4.5.5 and 4.2.23, besides 53 unit tests. The Tests workflow (.github/workflows/tests.yml) runs
them all on GitHub Actions.

To make the documentation's pictures again, put any unrigged car in a .blend file and name it in `RIGACAR_CAR`. Without it, the small
sedan of the tests is used. The animations also need ffmpeg. The GT-R isn't part of this repository.

```bash
RIGACAR_CAR=car.blend blender --factory-startup --enable-event-simulate --window-geometry 0 0 1600 1000 --python docs/capture.py
RIGACAR_CAR=car.blend blender --background --factory-startup --python docs/render.py
```

To build the extension zip locally:

```bash
blender --command extension build --source-dir . --output-dir dist
```

Releases are built by GitHub Actions when a `v*` tag is pushed.

---

## Changelog

### 9.2.0

**New**
- *Blinkers*, found by name or marked with *Mark Part*. *Add Blinkers* flashes the left, the right or both sides from one frame to
  another.
- Lamps can bring an effect of their own, such as a sweeping blinker, through named Value nodes in their material.
- [A free hatchback](#try-it-with-this-car) to try Rigacar with.

### 9.1.0

**New**
- *Rig Car Automatically*: finds wheels by shape or name, whatever the car's names, size, direction or hierarchy, also as loose pieces
  of one mesh. Handles motorcycles, three-wheelers and trucks, and says what is missing when it can't.
- *Mark Part*: says what an object, or the selected faces of one, is.
- *Doors, lights and dashboard*: doors in five styles, boot, bonnet, headlights with beams, rear, brake and reversing lights, steering
  wheel, pedals, speedometer and rev counter.
- *Tyre marks* and *smoke and dust*, from the slip of each tyre, to suit the surface or your own settings.
- *Follow Path* at a real speed in km/h or mph, slowing for bends, starting from rest and stopping at the end.
- The physics bake warns when a bend is taken far faster than tyres could hold.

**Physics**
- Tyres spin and lock by the share of their grip in use, on every surface. Before, asphalt never let a wheel spin or lock, and ice made
  it spin even on a gentle start.
- Braking or accelerating in a corner makes the car slide sooner.

**Fixes**
- *Set Ground* buried the wheels where the ground rose above them.
- The car hopped for a frame when it drove exactly along an edge of the ground mesh, such as the middle line of a grid.
- The nose of every rigged car pointed down by about a millimetre.
- *Follow Path* used again over fewer frames kept the last key of the longer drive.

**Compatibility**
- Tested on Blender 5.2.2, 4.5.5 and 4.2.23. Blender 3.x now gets a message asking to upgrade, instead of errors later on.
- To get the terrain fixes on a car rigged with 9.0, press *Set Ground* again.

### 9.0.0

**Blender 5.2**
- Installs as a Blender extension (`blender_manifest.toml`), and still as a legacy add-on before Blender 4.2.
- Panels no longer override `__init__`, which Blender 4.4 and later construct with arguments.
- Car parts are parented once their bones exist, which removes the dependency graph errors printed on every rig.
- Bakes run without a window: from scripts, in background mode and on render farms.
- Operator polls stay quiet when the context has no object.

**Rigging**
- *Adjust Last Operation* on *Add car deformation rig* keeps the car's parts. Before, it rebuilt a generic rig and dropped them.
- Called from a script, *Add car deformation rig* rigs the selected car like the menu does. Before, it ignored the selection.
- Physics channels on every new rig: `Body.pitch`, `Body.roll`, `Body.heave` and a `Wheel.bump` per wheel. Older rigs gain them
  on their first physics bake.

**New**
- *Bake Car Physics*: drift, smoothed steering, wheelspin and lock-up, rough ground, tyre sink and a sprung body, with eight
  surface presets.
- *Set Ground*: all ground sensors follow one mesh, by raycast or nearest surface, with a suspension travel.
- *Follow Path*: drives the car along a curve, sitting exactly on it, with eased or constant speed.
- *Clear baked animation* also clears drift, suspension and bumps, and keeps hand-made drift keys.

**Fixes**
- The wheel bake's last frame was keyed one frame of rotation short.
- The steering bake takes optional smoothing against twitching on uneven curves.

**Tests and tooling**
- Unit tests of the dynamics, more end-to-end checks and a background-mode suite, with a GitHub Actions workflow for Blender 5.2 and 4.5.
- `docs/capture.py` renders the documentation from the add-on itself.

### 8.x ([webbertakken fork](https://github.com/webbertakken/rigacar))

Blender 4.0 to 5.1: bone collections and colours, `BakeOptions`, slotted actions, bone selection on pose bones. It also
added bounds from parented children and collection instances, keeping the car in place when rigging, baking along animated paths,
and the end-to-end test suite.

### 7.1 and older ([upstream](https://github.com/digicreatures/rigacar))

Blender 2.8 to 3.x. See the [original documentation](http://digicreatures.net/articles/rigacar.html).

---

## Credits and licence

- **David Gayerie** created Rigacar: [digicreatures/rigacar](https://github.com/digicreatures/rigacar).
  His [video tutorials](https://www.youtube.com/watch?v=D3XQxA_-TzY&list=PLH_mmrv8SfPFiEj93RJt3sBvHCnipI9qK) still explain the rig well.
- **Webber Takken and contributors**, including Mike for `BakeOptions`, ported it to Blender 4 and 5 and wrote its end-to-end
  tests: [webbertakken/rigacar](https://github.com/webbertakken/rigacar).
- **Reuben Fernandes** brought it to Blender 5.2 and added car physics, terrain set-up, Follow Path and this documentation.
- The GT-R scene uses a sky and asphalt textures from [Poly Haven](https://polyhaven.com), licensed CC0. The car is a fan-made model;
  Nissan and GT-R are trademarks of Nissan, which has no connection with this project.
- The [hatchback](#try-it-with-this-car) is by Reuben Fernandes, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Its
  leather, carpet and fabric textures are from [Poly Haven](https://polyhaven.com), licensed CC0.
- The test car is [Kenney](https://www.kenney.nl)'s sports sedan from the [Car Kit](https://kenney.nl/assets/car-kit), licensed CC0.

Rigacar is free software under the [GNU General Public License v3 or later](LICENSE).
