# The photographed country (0.90)

The scripts that make the land round the circuit: ground, plants, road, steel, buildings, farm things, the Teton range, the sky,
the cars' cabins and paints. They write into `unreal/Import/World` (`unreal/Import/Cars` and `Import/Cabin` for the cars), all of it
ignored by git and rebuilt from here; `dress.py` lays the result over the level. Every step can run again alone: the same input gives
the same files, and the level build imports only what has changed (`stale.py`).

Python 3 with numpy, scipy, numba, pillow, pyproj and tifffile (with imagecodecs), ffmpeg on the PATH; Blender 4.5 for the lines that say `blender` (`blender --background
--factory-startup --python <script> -- <arguments>`), its program in the variable `GLP_BLENDER` for the scripts that start it themselves. Scripts that read downloads run with `python -I`.

## In this order

`W` is `../../Import/World`, the current folder is this one.

| What | Steps |
|---|---|
| The circuit as numbers | `dotnet run --project ../../Tools/WorldData -- W/Data inner:-1100:-1100:2200:2200:1 outer:-3000:-3000:6000:6000:8` writes `W/Data` (roads, props, the simulation's own terrain; `open_*.f32`: how much of the ring of hills the opening towards the mountains takes away) |
| The plan: what grows and lies where | `plan.py W/Data W/Plan` (with `plain.py`: the creek, the old ditches' cottonwoods and the groves of the open plain towards the mountains; `KERNELS`: what the felling has left of the long groves before it, which every table still counts among the dealt ones) |
| The ground as a mesh, the creek | `terrain.py W/Data W/Plan W/Terrain`, `water.py W/Plan W/Terrain`, `mist.py W ../../Source/GrudgeLapUE/GlpMist.cpp` (the morning mist's banks lie on this ground; then the module is built again) |
| The ground's materials | `../fetch_polyhaven.py ../../Import/PolyHaven`, `ground_maps.py W/Plan ../../Import/PolyHaven W/Ground`; beside the road the ground draws the shoulder's stones with the strip's own code (`road_shaders.py` Outside), so `road_gravel.py` and `road_detail.py` before the step ground. Where this ground ends the range's pictures take over its colours: after a new `plan_outer.png` last of all `range_colour.py near:-3972,3972,-3972,3972 far:-3972,3972,-3972,3972` |
| Grass, flowers, litter; the fringe on the road's rim, the pine woods' floor, what lies on bare soil, last year's stalks, barley | `cover_fetch.py`, `cover_make.py` (out of `cover_grass.py`, `cover_forbs.py`, `cover_floor.py`) |
| Sagebrush, willows, aspens, cottonwoods; the sagebrush far off, in patches | `woody_fetch.py`, `woody_make.py textures all`, `sage_patch.py` |
| Pines, spruces, firs, the woods on the hills | `conifer_fetch.py`, `conifer_make.py textures all`, then `leaf_wood.py` (every tree as two meshes, leaves and wood; again whenever a tree has changed) |
| Fences, hay, fields, poles, railway, train, stones, small things | `rural_scans.py`, `rural_textures.py`, `rural_fences.py` (the bays' names and lengths: `rural_bays.py`), `rural_hay.py`, `rural_fields.py`, `rural_poles.py`, `rural_railway.py`, `rural_small.py` (after `steel_fetch.py`: the ranches' boards are lettered in the signs' typeface), `rural_left.py` (what somebody left lying: a bucket, stakes, chairs; the earth round the water tower), `rural_ground.py ../../Import` (bare earth where the ground is trodden; after `terrain.py` and `buildings_places.py`), `rural_train.py`; the herd: `blender … rural_cow.py -- <model.glb> W/Rural` (its coats: `rural_coats.py`) |
| The loop, the bridges, the signs, the tower | `steel_fetch.py`, `steel_textures.py`, `steel_faces.py`, `steel_loop.py`, `steel_bridge.py`, `steel_overpass.py`, `steel_signs.py`, `steel_tower.py`; the loop and the bridges stand on the drawn ground, so again after `terrain.py` |
| What a car leaves of fences, gates, letter boxes, sawhorses and marker posts: torn, bent, loose | `rural_parts.py`, four minutes, after `rural_textures.py`, `rural_fences.py`, `rural_small.py` and `steel_signs.py`, whose makers it calls; the step `rural` hides the pieces in the level under the tags GLP.Part.* |
| The road and its shoulders | `road_fetch.py`, `road_stones.py` (before the gravel, whose tiles take the skin of its rock), `road_gravel.py` (solid stones dropped one by one, `road_bed.py`: their heights are what the engine raises the strip by), `road_maps.py`, `road_detail.py`, `road_edge.py ../../Import/track.glb W/Terrain/heights.npz W/Road/shoulders.glb` (also `W/Road/shaped.npz`: where the gravel is not flat, the banked bend's rills and the strips' ends, and `W/Road/level.npz`, the rest's heights; `road_place.py` and `scatter.py` set their stones and tufts on them and on the raised stones, which `road_relief.py` works out in numbers as the shader does, so both again after it), `road_asphalt.py ../../Import/track.glb W/Terrain/heights.npz W/Road/asphalt.glb` (reads W/Plan/drives.json: where the farms' drives bring cinder onto the road) |
| Barns, houses, the station, the yards | `buildings_fetch.py`, `buildings_textures.py`, `blender … buildings_make.py` |
| The Teton range and the valley | `range_fetch.py lidar cliffs far sentinel naip` (1.9 GB of open data and ten photographs from Wikimedia Commons, 96 MB, kept in W/Range/_src or under `GLP_RANGE_WORK`), `range_land.py`, `range_view.py`, `range_prep.py`, `range_colour.py base near far horizon`, `range_mesh.py canopy`, `range_north.py`, `range_photo.py fetch`, `range_photo.py lay`, `range_photo.py join` (without its `june.npz` the next step takes July's snow and says nothing), `range_mesh.py mesh`, `range_check.py` |
| The clear day's clouds and their shadows | `sky_clouds.py <kloofendal_48d_partly_cloudy_puresky .hdr> W/Sky`, `sky_shadows.py W/Sky W/Data` |
| The clear day's other three skies (0.96; one is drawn at a start, `-GlpSky=0..3` picks it) | `sky_clouds.py <sunflowers_puresky .hdr> W/Sky -name day2 -sun 0.45,100,60`, `… <kloofendal_38d_partly_cloudy_puresky .hdr> W/Sky -name day3 -sun 0.6,75,40`, `… <kloppenheim_05_puresky .hdr> W/Sky -name day4 -star 24` (all 8K from Poly Haven) |
| The houses', the station's and the yards' lamps at night (0.98) | nothing to make: `buildings_lamps.py` is the table, the step `buildings` writes it into the level as tags (GlpLamps lights them) |
| The lightning's channel, a rod of light drawn many times over (GlpStorm lays it) | `sky_bolt.py` |
| The other hours' and weathers' skies (8K .hdr of Poly Haven's pure skies) | `sky_photo.py <.hdr> <name> W/Sky`: rocky_ridge sky_sunrise, kloppenheim_06 sky_dusk, qwantani_moonrise sky_night, overcast_soil sky_grey (contrast 1.4), mud_road sky_rain (1.5), kloppenheim_07 sky_grey_night, table_mountain_2 sky_sunrise2, evening_road_01 sky_dusk2; then `sky_photo.py starless sky_grey_night W/Sky`, then `sky_photo.py round <name> W/Sky clear` for sky_sunrise, sky_sunrise2, sky_dusk, sky_dusk2 and sky_night (the air before the hills has one colour for all heights there); then `sky_photo.py range <name> W/Sky <degrees>`: sky_night 141, sky_sunrise 200, sky_sunrise2 200, sky_dusk 45, sky_dusk2 45, sky_grey 126, sky_grey_night 126, sky_rain 126 |
| The twilight's four skies, for a day that passes (0.101) | `sky_photo.py <.hdr> <name> S` into a folder of its own, 8K .hdr of Poly Haven's pure skies: qwantani_dawn sky_dawn, qwantani_sunrise sky_first, belfast_sunset sky_sunset, qwantani_dusk_2 sky_evening; then `sky_clock.py S ../../Content/TimeOfDay`: four files the game reads itself (30 MB), no textures of the level: nothing is cooked for them |
| The cars: cabins, small maps | `cabin_fetch.py`, `cabin_tiles.py`, `blender … cabin_<car>.py`, `car_outside.py` (next row), `cars_join.py`, `driver.py <key …>` and `civil_driver.py` (who sits at the wheel, the player's man and the traffic's: without their files the seats stay empty, and nothing says so), `cars_prepare.py` (with `../prepare_model_car.py`, `../car_blockers.py`, which closes the openings a model lets the light through, `../car_panes.py`, which makes the windows' normals smooth, and `../car_mirrors.py`), `car_maps.py W/Cars`, `car_mirror_own.py` (what each mirror sees of its own car) |
| The cars' outside: plates, exhausts, tyres, brake discs, tail lamps and headlamps, the 205's rims and trim, the Testarossa's name | `car_outside.py [car …]`, half a minute to two a car; it starts `car_plates.py`, `car_lamps.py`, `car_headlamps.py`, `car_rims.py`, `car_trim.py` itself and writes Import/Cars/outside, which `cars_join.py` hangs on the car |
| Where everything stands | `scatter.py W/Data W/Plan W/Terrain W/Scatter`, `place.py ../../Import` (it calls `rural_bays.py`: which bay of a fence stands where, none within sight of its like; `rural_left.py` and `rural_ground.py`: where those things lie; `steel_barricades.py`: how the road crew's barricades stand; `rural_lines.py`: the power lines strung on, their dead ends, the farms' yard poles and cables; `rural_wayside.py`: the few signs of the lap's second half and the ranches' boards; `rural_parked.py`: the cars that stand about), `road_place.py`, `buildings_places.py`, then `rural_ground.py` and `place.py` once more (the earth at the buildings' walls) and `scatter.py` once more (it clears the buildings' floors, `rural_walls.py` sets weeds along the walls, `rural_trodden.py` thins out what people and cattle tread; beside the road the plants stand on the gravel and in the asphalt's broken rim as the road's files have them, `cover_rim.py`, so once more whenever the road has changed); `birds_make.py ../../Import` after both: the birds sit on `place.py`'s wires, the ravens stand on the ground of `scatter.py`'s clumps; `animals_make.py ../../Import places` last of all: the herds stand on the drawn ground, clear of bushes, trees and fences, so once more whenever one of these has changed |
| Elk, pronghorn, bison (0.98) | `animals_make.py ../../Import`, three minutes, starts Blender: the skins, melted out of tubes (`animals_kinds.py`: the measures, attitudes and coats of each kind; `animals_shape.py`: the melting), with the head's other attitude in the texture coordinates, and the tables of where each stands |

The crash (0.93), after the cars; `K` is a folder for the simulations (1.5 GB, not needed afterwards):

| What | Steps |
|---|---|
| Fire, smoke, dust, steam as sheets of pictures | `crash_fluid.py <burst\|engine\|puff\|dirt\|steam> K` (on the graphics card, one to three minutes each), then `crash_sheets.py K` (also the noise of the finer flames, the paint's scratches, the windscreen's cracks, the splinters) |
| Each car's body cut finer, its bonnet, what lies under it, what may come off; the truck's and the bus's bodies | `crash_prepare.py [name …]` (with `crash_innards.py`), half a minute a car; without names those that are older than their models or than the script; after a car, the truck or the bus was made anew; `crash_prepare.py trees` after `leaf_wood.py` whenever a tree has changed (the struck pine, the low limbs the replay's camera looks past) |
| In the level | the step `crash` (below) |

The traffic's tipper truck and school bus (0.92), after `driver.py fetch` (their drivers' bodies) and the road signs (the typeface):

| What | Steps |
|---|---|
| Their paint's wear | `heavy_wear.py` |
| The people at the wheel of the other cars (0.98), which `cars_prepare.py` seats beside the racing driver | `civil_driver.py`, three and a half minutes a car, before `cars_prepare.py` |
| Each with its driver, plate and sign-writing (they start `car_plates.py` and `heavy_letters.py` themselves) | `blender … heavy_truck.py`, `blender … heavy_bus.py`, a minute each |
| In the level | the step `heavy`: hidden, under the tags GLP.Truck and GLP.Bus. A level without them has only cars in its traffic |

Their colours stand in the mesh's points. The glTF importer of 5.8 hands these over linear, so `scene.linear_vertex_colour`, which decodes them, deepens them: the two paints are matched to photographs through it, the matt
surfaces, the metal and the inside (`heavy.py`'s `matt_master`) take the points' colours as they are.

## Laying it over the level

`..\build.cmd` builds the level from the game's export as before and then runs `dress.py` over it. For work on single steps:

```
python stale.py ground,plants
UnrealEditor-Cmd.exe GrudgeLapUE.uproject -run=pythonscript -script="dress.py ground,plants /Game/Maps/Feasibility /Game/Maps/DevFull" -unattended -nosplash -nop4 -NoSound
```

The steps: ground, plants, rural, steel, road, buildings, range, look, sky, cars, heavy, paint, parked (the standing cars: copies of the level's own, so again after paint whenever cars has brought one in anew), crash (again after plants, cars and heavy: it writes what the game must know as tags on their actors, and new actors have none), birds (again after `birds_make.py`), animals (again after `animals_make.py`). Each removes what it replaces, so it may run again on a level it
has dressed already. `ue.py` holds the editor's helpers, `shaders/` the materials' code, `built.py` everything built, `far.py` the range, `cars.py` and
`paint.py` the cars, `lens.py` and `shade.py` (step look) the dash camera's pass and the shade under a car. The game loads these two and the crash's things by their paths, not through the level: such a folder needs
its `DirectoriesToAlwaysCook` line in `Config/DefaultGame.ini`, or the package lacks it and nothing says so.

## Axes

The simulation: x east, y up, z north, metres. The track's export, the plan and every table here: z SOUTH. Unreal: X east, Y south, Z up, centimetres.
