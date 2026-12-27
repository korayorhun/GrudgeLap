"""Where the buildings have lamps, for the night: built.py writes them as tags on the building's actor, GlpGame.cpp (BuildNightLamps) hangs the lights there.
Each entry: the kind (GlpGame.cpp's table: canopy, sign, shop, room), where it is, and for a lamp on an arm the point it shines at; metres in the building's own file (x right, y up, z out
of its front), a hand below the shade or above it, so that the shade's own mesh does not shut the light in. The places follow the scripts that make the lamps: buildings_station.py canopy(),
shop_inside(), bay_inside(), pole_sign(); buildings_house.py white(), orange(); buildings_hut.py.
Not every house has a light on: the orange one at (-658, -190) has a boarded window and stays dark."""


def station():
    """The file is turned half round at the end of station(): x and z change their signs here too."""
    turned = lambda *p: tuple(v for x, y, z in zip(p[0::3], p[1::3], p[2::3]) for v in (-x, y, -z))
    lamps = [("canopy", *turned(x, 4.13, z)) for x in (-3.81, 0.0, 3.81) for z in (6.9, 10.6)]
    # The price sign's two goosenecks, one to each face; it stands turned across the road and leans a little.
    lamps += [("sign", *turned(7.58, 8.16, 14.07, 8.31, 6.45, 13.91)), ("sign", *turned(9.22, 8.16, 13.63, 8.50, 6.45, 13.85))]
    lamps += [("shop", *turned(-4.30, 3.02, 2.60)), ("shop", *turned(-0.80, 3.02, 2.60)), ("shop", *turned(4.97, 2.90, 1.20))]
    lamps += [("sign", *turned(7.53, 2.68, -2.10, 7.30, 0.0, -2.10))]          # over the rest rooms' doors
    return lamps


LAMPS = {
    "station": station(),
    "house_white_a": [("room", -3.31, 1.90, 3.75), ("room", 3.51, 1.90, 3.75)],
    "house_white_b": [("room", -3.31, 1.90, 3.75)],
    "house_orange_a": [("room", -2.60, 2.10, 2.20)],
    "hut": [("sign", -2.95, 2.00, -1.00, -2.80, 0.0, -1.00)],
}


def tags(name):
    """The lamps of a building as its actor's tags."""
    return [f"GLP.Lamp {kind} " + " ".join(f"{v:.2f}" for v in at) for kind, *at in LAMPS.get(name, ())]


if __name__ == "__main__":
    for name in LAMPS:
        print(name, *tags(name), sep="\n  ")
