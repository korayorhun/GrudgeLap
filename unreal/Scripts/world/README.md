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
| The circuit as numbers | `dotnet run --project ../../Tools/WorldData -- W/Data inner:-1100:-1100:2200:2200:1 outer:-3000:-3000:6000:6000:8` writes `W/Data` (roads, props, the simulation's own terrain) |
| The plan: what grows and lies where | `plan.py W/Data W/Plan` |
| The ground as a mesh, the creek | `terrain.py W/Data W/Plan W/Terrain`, `water.py W/Plan W/Terrain` |
| The ground's materials | `../fetch_polyhaven.py ../../Import/PolyHaven`, `ground_maps.py W/Plan ../../Import/PolyHaven W/Ground`; beside the road the ground draws the shoulder's stones with the strip's own code (`road_shaders.py` Outside), so `road_gravel.py` and `road_detail.py` before the step ground |
| Grass, flowers, litter | `cover_fetch.py`, `cover_make.py` |
| Sagebrush, willows, aspens, cottonwoods; the sagebrush far off, in patches | `woody_fetch.py`, `woody_make.py textures all`, `sage_patch.py` |
| Pines, spruces, firs, the woods on the hills | `conifer_fetch.py`, `conifer_make.py textures all`, then `leaf_wood.py` (every tree as two meshes, leaves and wood; again whenever a tree has changed) |
| Fences, hay, fields, poles, railway, train, stones, small things | `rural_scans.py`, `rural_textures.py`, `rural_fences.py`, `rural_hay.py`, `rural_fields.py`, `rural_poles.py`, `rural_railway.py`, `rural_small.py` (after `steel_fetch.py`: the ranches' boards are lettered in the signs' typeface), `rural_train.py`; the herd: `blender … rural_cow.py -- <model.glb> W/Rural` (its coats: `rural_coats.py`) |
| The loop, the bridges, the signs, the tower | `steel_fetch.py`, `steel_textures.py`, `steel_faces.py`, `steel_loop.py`, `steel_bridge.py`, `steel_overpass.py`, `steel_signs.py`, `steel_tower.py`; the loop and the bridges stand on the drawn ground, so again after `terrain.py` |
| What a car leaves of fences, gates, letter boxes, sawhorses and marker posts: torn, bent, loose | `rural_parts.py`, four minutes, after `rural_textures.py`, `rural_fences.py`, `rural_small.py` and `steel_signs.py`, whose makers it calls; the step `rural` hides the pieces in the level under the tags GLP.Part.* |
| The road and its shoulders | `road_fetch.py`, `road_gravel.py`, `road_maps.py`, `road_detail.py`, `road_stones.py`, `road_edge.py ../../Import/track.glb W/Terrain/heights.npz W/Road/shoulders.glb` (also `W/Road/shaped.npz`: where the gravel is not flat, the banked bend's rills and the strips' ends; `road_place.py` and `scatter.py` set their stones and tufts on it, so both again after it), `road_asphalt.py ../../Import/track.glb W/Terrain/heights.npz W/Road/asphalt.glb` (reads W/Plan/drives.json: where the farms' drives bring cinder onto the road) |
| Barns, houses, the station, the yards | `buildings_fetch.py`, `buildings_textures.py`, `blender … buildings_make.py` |
| The Teton range and the valley | `range_fetch.py lidar cliffs far sentinel naip` (1.9 GB of open data, kept in W/Range/_src or under `GLP_RANGE_WORK`), `range_land.py`, `range_view.py`, `range_prep.py`, `range_colour.py base near far horizon`, `range_mesh.py canopy`, `range_north.py`, `range_mesh.py mesh`, `range_check.py` |
| The clear day's clouds and their shadows | `sky_clouds.py <kloofendal_48d_partly_cloudy_puresky .hdr> W/Sky`, `sky_shadows.py W/Sky W/Data` |
| The clear day's other three skies (0.96; one is drawn at a start, `-GlpSky=0..3` picks it) | `sky_clouds.py <sunflowers_puresky .hdr> W/Sky -name day2 -sun 0.45,100,60`, `… <kloofendal_38d_partly_cloudy_puresky .hdr> W/Sky -name day3 -sun 0.6,75,40`, `… <kloppenheim_05_puresky .hdr> W/Sky -name day4 -star 24` (all 8K from Poly Haven) |
| The lightning's channel, a rod of light drawn many times over (GlpStorm lays it) | `sky_bolt.py` |
| The other hours' and weathers' skies (8K .hdr of Poly Haven's pure skies) | `sky_photo.py <.hdr> <name> W/Sky`: rocky_ridge sky_sunrise, kloppenheim_06 sky_dusk, qwantani_moonrise sky_night, overcast_soil sky_grey (contrast 1.4), mud_road sky_rain (1.5), kloppenheim_07 sky_grey_night, table_mountain_2 sky_sunrise2, evening_road_01 sky_dusk2; then `sky_photo.py starless sky_grey_night W/Sky`, then `sky_photo.py round <name> W/Sky clear` for sky_sunrise, sky_sunrise2, sky_dusk, sky_dusk2 and sky_night (the air before the hills has one colour for all heights there); then `sky_photo.py range <name> W/Sky <degrees>`: sky_night 141, sky_sunrise 200, sky_sunrise2 200, sky_dusk 45, sky_dusk2 45, sky_grey 126, sky_grey_night 126, sky_rain 126 |
| The cars: cabins, small maps | `cabin_fetch.py`, `cabin_tiles.py`, `blender … cabin_<car>.py`, `car_outside.py` (next row), `cars_join.py`, `cars_prepare.py` (with `../prepare_model_car.py`, `../car_blockers.py`, which closes the openings a model lets the light through, `../car_panes.py`, which makes the windows' normals smooth, and `../car_mirrors.py`), `car_maps.py W/Cars`, `car_mirror_own.py` (what each mirror sees of its own car) |
| The cars' outside: plates, exhausts, tyres, brake discs, tail lamps and headlamps, the 205's rims and trim, the Testarossa's name | `car_outside.py [car …]`, half a minute to two a car; it starts `car_plates.py`, `car_lamps.py`, `car_headlamps.py`, `car_rims.py`, `car_trim.py` itself and writes Import/Cars/outside, which `cars_join.py` hangs on the car |
| Where everything stands | `scatter.py W/Data W/Plan W/Terrain W/Scatter`, `place.py ../../Import` (it calls `rural_lines.py`: the power lines strung on, their dead ends, the farms' yard poles and cables; `rural_wayside.py`: the few signs of the lap's second half and the ranches' boards; `rural_parked.py`: the cars that stand about), `road_place.py`, `buildings_places.py`, then `scatter.py` once more (it clears the buildings' floors, and `rural_walls.py` sets weeds along the walls); `birds_make.py ../../Import` after both: the birds sit on `place.py`'s wires, the ravens stand on the ground of `scatter.py`'s clumps |

The crash (0.93), after the cars; `K` is a folder for the simulations (1.5 GB, not needed afterwards):

| What | Steps |
|---|---|
| Fire, smoke, dust, steam as sheets of pictures | `crash_fluid.py <burst\|engine\|puff\|dirt\|steam> K` (on the graphics card, one to three minutes each), then `crash_sheets.py K` (also the noise of the finer flames, the paint's scratches, the windscreen's cracks, the splinters) |
| Each car's body cut finer, its bonnet, what lies under it, what may come off; the truck's and the bus's bodies | `crash_prepare.py [name …]` (with `crash_innards.py`), half a minute a car; without names those that are older than their models or than the script; after a car, the truck or the bus was made anew |
| In the level | the step `crash` (below) |

The traffic's tipper truck and school bus (0.92), after `driver.py fetch` (their drivers' bodies) and the road signs (the typeface):

| What | Steps |
|---|---|
| Their paint's wear | `heavy_wear.py` |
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

The steps: ground, plants, rural, steel, road, buildings, range, look, sky, cars, heavy, paint, parked (the standing cars: copies of the level's own, so again after paint whenever cars has brought one in anew), crash, birds (again after `birds_make.py`). Each removes what it replaces, so it may run again on a level it
has dressed already. `ue.py` holds the editor's helpers, `shaders/` the materials' code, `built.py` everything built, `far.py` the range, `cars.py` and
`paint.py` the cars.

## Axes

The simulation: x east, y up, z north, metres. The track's export, the plan and every table here: z SOUTH. Unreal: X east, Y south, Z up, centimetres.
