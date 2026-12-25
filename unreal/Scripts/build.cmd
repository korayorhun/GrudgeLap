@echo off
rem Builds /Game/Maps/Feasibility and the render queue manifest (build_scene.py) in the editor commandlet: no window.
rem The export is cleaned (clean_glb.py), the meadow scattered (prepare_scatter.py) and the foliage prepared first.
rem The previous run's level, imported track, materials and sequences go first: the editor cannot delete an asset
rem and create a new one at the same path in one session. Imported Poly Haven meshes and textures are kept (their
rem Nanite builds take minutes) and reused.
if not defined UE_ROOT set UE_ROOT=C:\UE\5.8
set CONTENT=%~dp0..\Content
if exist "%CONTENT%\Maps\Feasibility.umap" del /q "%CONTENT%\Maps\Feasibility.umap"
for %%d in (Track Cars GrudgeLap\Materials GrudgeLap\Render) do if exist "%CONTENT%\%%d" rmdir /s /q "%CONTENT%\%%d"
python "%~dp0clean_glb.py" "%~dp0..\Import\track.glb" "%~dp0..\Import\track_ue.glb" || exit /b 1
rem A real car model (Import\Models, fetch_models.py) in place of the lofted body where models.json names one (prepare_car_model.py).
python "%~dp0prepare_car_model.py" "%~dp0..\Import\track_ue.glb" "%~dp0..\Import\track_ue.glb" flat12 || exit /b 1
rem The game's own prepared model, its cabin included (game\assets\models, prepare_model_car.py), replaces the car whole
rem where there is one (0.74): the Unreal cockpit is then the Godot cockpit.
python "%~dp0prepare_model_car.py" "%~dp0..\Import\track_ue.glb" "%~dp0..\Import\track_ue.glb" flat12 || exit /b 1
rem The other cars come from the game's exports with --car=<name> (the everyday cars by index: 5, 6, 7; the five of
rem cars13 by name, drawn with their lofted stand-ins until their models are configured); only their car is kept
rem (extract_car.py), then its model, if any.
for %%c in (v8 hothatch five turbohatch saloon estate fleet 458 bravohgt bravo16 leoncupra brz clio) do (
    if exist "%~dp0..\Import\track_%%c.glb" (
        python "%~dp0clean_glb.py" "%~dp0..\Import\track_%%c.glb" "%~dp0..\Import\track_%%c_ue.glb" || exit /b 1
        python "%~dp0extract_car.py" "%~dp0..\Import\track_%%c_ue.glb" "%~dp0..\Import\car_%%c.glb" PlayerCar || exit /b 1
        python "%~dp0prepare_car_model.py" "%~dp0..\Import\car_%%c.glb" "%~dp0..\Import\car_%%c.glb" %%c || exit /b 1
        python "%~dp0prepare_model_car.py" "%~dp0..\Import\car_%%c.glb" "%~dp0..\Import\car_%%c.glb" %%c || exit /b 1
    )
)
python "%~dp0make_decals.py" "%~dp0..\Import\Decals" || exit /b 1
python "%~dp0prepare_scatter.py" "%~dp0..\Import\track.glb" "%~dp0..\Import\track.json" "%~dp0..\Import\scatter.json" || exit /b 1
python "%~dp0prepare_foliage.py" "%~dp0..\Import\PolyHaven" || exit /b 1
rem The clear coat's waves and the road's film, which the plain level's car paint reads too.
python "%~dp0world\car_maps.py" "%~dp0..\Import\World\Cars" || exit /b 1
if not defined BUILD_LOG set BUILD_LOG=%TEMP%\grudgelap-ue-build-scene.log
rem An earlier run's last word must not be taken for this one's.
for %%l in ("%BUILD_LOG%" "%BUILD_LOG%.world.log") do if exist %%l del /q %%l
"%UE_ROOT%\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" "%~dp0..\GrudgeLapUE.uproject" -run=pythonscript -script="%~dp0build_scene.py" -unattended -Multiprocess -nosplash -nop4 -NoSound -abslog="%BUILD_LOG%"
rem (-Multiprocess: the start does not wait for another run of the engine's build tool.)
rem The editor's exit code also counts harmless engine messages: the script's own last word decides.
findstr /r /c:"\[GrudgeLap.*\] done" "%BUILD_LOG%" >nul || exit /b 1
rem The photographed country over it (world\README.md): ground, plants, road, steel, buildings, the range, the sky, the cars. Content\World
rem is kept between builds; only what has changed is imported again.
if not exist "%~dp0..\Import\World\Scatter\scatter.json" (
    echo Import\World is empty: this is the plain level. world\README.md says how the country is made.
    exit /b 0
)
python "%~dp0world\stale.py" --fresh || exit /b 1
rem A script with arguments is read as Python text by the engine: a folder whose name begins with t or n (C:\temp) became a tab or a new line.
set HERE=%~dp0
set HERE=%HERE:\=/%
"%UE_ROOT%\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" "%~dp0..\GrudgeLapUE.uproject" -run=pythonscript -script="%HERE%world/dress.py all /Game/Maps/Feasibility /Game/Maps/Feasibility" -unattended -Multiprocess -nosplash -nop4 -NoSound -abslog="%BUILD_LOG%.world.log"
findstr /r /c:"\[GrudgeLap.*\] done" "%BUILD_LOG%.world.log" >nul || exit /b 1
