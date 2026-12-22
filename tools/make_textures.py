"""Packs CC0 ambientCG texture zips into assets/textures (colour, normal, AO-roughness-metal).
Usage: py -3 make_textures.py ZIP_DIR OUT_DIR"""
import sys, os, io, zipfile
from PIL import Image
from concurrent.futures import ThreadPoolExecutor
LAYERS = ["PaintedMetal012", "PaintedMetal006", "DiamondPlate009", "MetalPlates013", "Rust007", "MetalWalkway014", "Metal063",
          "PaintedMetal016", "Rubber004", "Fabric066", "Leather026", "Rock035", "Rock030", "Metal064"]
def one(a):
    i, n = a; z = zipfile.ZipFile(os.path.join(sys.argv[1], n + ".zip")); names = z.namelist()
    def get(k, mode, default):
        m = [x for x in names if x.endswith(k + ".jpg")]
        im = Image.open(io.BytesIO(z.read(m[0]))).convert(mode) if m else Image.new(mode, (1024, 1024), default)
        return im.resize((1024, 1024), Image.LANCZOS) if im.size != (1024, 1024) else im
    o = sys.argv[2]
    get("_Color", "RGB", "gray").save(f"{o}/c{i:02d}.jpg", quality=88)
    get("_NormalGL", "RGB", (128, 128, 255)).save(f"{o}/n{i:02d}.jpg", quality=90, subsampling=0)
    Image.merge("RGB", (get("_AmbientOcclusion", "L", 255), get("_Roughness", "L", 180), get("_Metalness", "L", 0))).save(f"{o}/m{i:02d}.jpg", quality=86, subsampling=0)
    return n
with ThreadPoolExecutor(4) as ex: print(list(ex.map(one, enumerate(LAYERS))))
print(sum(os.path.getsize(os.path.join(sys.argv[2], f)) for f in os.listdir(sys.argv[2])) // 1024, "KB")
