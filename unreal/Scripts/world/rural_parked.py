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
    # Nobody drives the stunt road but the player (0.98): these stand where somebody would have stopped. No two of a kind can be seen at once.
    dict(car="estate", x=268.4, z=184.0, nose=97.0, paint=(0.040, 0.055, 0.036), dust=4.2, coat=1.8),           # in the field, come through the wooden gate and along the fence that is to be mended
    dict(car="bus", x=340.5, z=115.5, nose=97.0, paint=None, dust=3.4, coat=2.2, worn=0.85, runs=1.6),           # out of use, beside the machine shed
    dict(car="truck", x=236.0, z=303.5, nose=115.0, paint=None, dust=2.4, coat=1.8, worn=0.6, runs=1.2),         # the county's, before the drawbridge
    dict(car="hothatch", x=169.4, z=503.6, nose=-25.0, paint=(0.42, 0.40, 0.35), dust=2.4),                      # before the hut's door
    dict(car="five", x=73.0, z=440.0, nose=172.0, paint=(0.40, 0.215, 0.030), dust=1.7),                         # two that came to watch the loop; their chairs: rural_left.py
    dict(car="fleet", x=79.0, z=436.5, nose=160.0, paint=(0.022, 0.036, 0.075), dust=1.5),
    dict(car="estate", x=-120.6, z=325.4, nose=155.0, paint=(0.43, 0.42, 0.385), dust=4.8, coat=1.9),            # the rancher's, by the tank his cattle drink from
    dict(car="clio", x=-457.5, z=534.5, nose=25.0, paint=(0.185, 0.215, 0.23), dust=2.0),                        # under the cottonwoods inside the western bend
    dict(car="saloon", x=-236.0, z=-377.0, nose=60.0, paint=(0.105, 0.022, 0.018), dust=4.5, coat=2.0),         # by the log cabin beyond the barn
    dict(car="five", x=-656.0, z=-67.5, nose=185.0, paint=(0.20, 0.215, 0.22), dust=1.8),                        # on the drive of the western white house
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
