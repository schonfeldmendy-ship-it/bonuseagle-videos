import sys, importlib.util
import make_video as mv
spec_mod = importlib.util.spec_from_file_location("spec", sys.argv[1]); spec = importlib.util.module_from_spec(spec_mod); spec_mod.loader.exec_module(spec)
mv.BG = mv.make_bg(); mv.BRAND = mv.make_brand()
t = float(sys.argv[3]) if len(sys.argv) > 3 else 8.0
for idx in map(int, sys.argv[2].split(",")):
    sc = spec.SCENES[idx]
    cap = " ".join(sc.get("caption", sc["say"]).split()[:7])
    img = mv.draw_scene(sc, t, 12.0, {"asof": spec.ASOF, "caption": cap, "progress": idx / len(spec.SCENES)})
    img.save(f"tests/v2_{idx}.jpg", quality=88)
print("ok")
