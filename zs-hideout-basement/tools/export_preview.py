"""Runs the mod in the offline model (new game, enter the hideout) and writes what it changes in r_hub
as a render patch: tile writes, the hatch sprites, slot positions and lights.

  python -I tools/export_preview.py OUT.json [--floor TILE]

--floor: the real Floor tile at (352,1056) in the game, if known (the model uses its own value).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zsbase  # noqa: E402

out = sys.argv[1]
floor = None
if "--floor" in sys.argv:
    floor = int(sys.argv[sys.argv.index("--floor") + 1])
g = zsbase.Game()
g.new_game("preview")
tiles = []
for layer, cx, cy, tile in g.tile_writes:
    t = int(tile)
    if floor is not None and layer == "Floor" and t == zsbase.FLOOR_TILE:
        t = floor
    tiles.append({"layer": layer, "cx": cx, "cy": cy, "tile": t})
sprites = [{"sprite": "s_nw_floor_hatch", "x": i["x"], "y": i["y"], "depth": i.get("depth", 400), "frame": 0}
           for i in g.instances if i["object"] == "bs_hatch"]
slots = [{"slot": int(i["slot"]), "x": i["x"], "y": i["y"]} for i in g.slot_instances() if i.get("bs_owned")]
lights = [{"x": l["x"], "y": l["y"]} for l in g.lights]
json.dump({"tiles": tiles, "sprites": sprites, "slots": slots, "lights": lights,
           "solids": [list(s) for s in g.solids], "interact": {k: v[:4] for k, v in g.interact.items()}},
          open(out, "w"), indent=1)
print(out, len(tiles), "tile writes,", len(sprites), "sprites,", len(slots), "slots,", len(lights), "lights")
