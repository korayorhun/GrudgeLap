"""Where cars stand that nobody is driving: place.py calls rows() for World/Scatter/parked.json, the editor's side is parked.py (dress.py's step parked). The cars are the game's own."""
import math

# The car's name in cars.KEYS; x east, z south, metres; where its nose points, degrees clockwise from east; its paint, linear (None: the one it has); the dust on it (0.35 is a driven car's: build_scene.py, CLEAR_COAT_HLSL);
# coat: how many times that on the paint, whose code keeps a driven car's roof clean; slab: the concrete's height over the drawn ground.
CARS = (
    dict(car="estate", x=130.4, z=467.75, nose=183.0, paint=(0.235, 0.200, 0.140), dust=0.9, slab=0.071),       # filling up at the gas station's second pump
    dict(car="clio", x=136.4, z=454.6, nose=-86.0, paint=(0.115, 0.012, 0.011), dust=1.6),          # beside its wall
    dict(car="saloon", x=314.2, z=63.35, nose=184.5, paint=(0.105, 0.150, 0.175), dust=9.0, coat=3.4),         # by the north wall of the barn at the start, for a year or two
    dict(car="fleet", x=499.0, z=-8.0, nose=-69.0, paint=(0.52, 0.51, 0.48), dust=2.2),              # on the drive of the orange house
    dict(car="turbohatch", x=-317.6, z=309.6, nose=213.0, paint=(0.165, 0.170, 0.175), dust=1.8),    # on the drive of the white house by the lake
)


def rows(height):
    """The table: every car on the ground as it is drawn, tilted as its wheels stand."""
    found = []
    for car in CARS:
        x, z, a = car["x"], car["z"], math.radians(car["nose"])
        ahead, side = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
        at = lambda along, across: height(x + ahead[0] * along + side[0] * across, z + ahead[1] * along + side[1] * across)
        corners = [at(i, j) for i in (1.25, -1.25) for j in (0.7, -0.7)]
        pitch, roll = (corners[0] + corners[1] - corners[2] - corners[3]) / 5.0, (corners[0] - corners[1] + corners[2] - corners[3]) / 2.8      # rise a metre, ahead and to the right
        found.append({**car, "height": sum(corners) / 4.0 + car.get("slab", 0.0), "pitch": pitch, "roll": roll})
    return found
