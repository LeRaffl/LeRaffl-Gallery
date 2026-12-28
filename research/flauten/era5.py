"""ERA5-Wind (100 m) und Einstrahlung für Deutschland aus dem offenen Open-Meteo-Archiv laden.

    python3 code/era5.py                 # alles, was in era/ noch fehlt
    python3 code/era5.py chunk_990       # nur einzelne Dateien
"""
import http.client, os, sys
from concurrent.futures import ProcessPoolExecutor
import fsspec, numpy as np
from omfiles import OmFileReader

HOST, BASE, BLOCK = "openmeteo.s3.amazonaws.com", "data/copernicus_era5/", 65536
LAT = range(550, 581, 2)          # 47,5 bis 55 Grad N in 0,5-Grad-Schritten
LON = slice(744, 781)             # 6 bis 15 Grad O
NAMES = [f"year_{y}" for y in range(1996, 2022)] + [f"chunk_{c}" for c in range(904, 991)]
conn = None


def request(method, path, headers={}):
    global conn
    for attempt in range(4):
        try:
            conn = conn or http.client.HTTPSConnection(HOST, timeout=20)
            conn.request(method, "/" + path, headers=headers)
            r = conn.getresponse()
            body = r.read()
            if r.status not in (200, 206):
                raise IOError(r.status)
            return r, body
        except Exception:
            conn = None
            if attempt == 3:
                raise


class Blocks(fsspec.AbstractFileSystem):
    """Der Reader stellt sehr viele winzige Abfragen; hier werden sie zu Blöcken zusammengefasst."""
    cachable = False

    def __init__(self, **kw):
        super().__init__(**kw)
        self.sizes, self.blocks = {}, {}

    def size(self, path):
        if path not in self.sizes:
            self.sizes[path] = int(request("HEAD", path)[0].headers["Content-Length"])
        return self.sizes[path]

    def block(self, path, i):
        if (path, i) not in self.blocks:
            end = min(self.size(path), (i + 1) * BLOCK) - 1
            self.blocks[path, i] = request("GET", path, {"Range": f"bytes={i * BLOCK}-{end}"})[1]
        return self.blocks[path, i]

    def cat_file(self, path, start=None, end=None, **kw):
        size = self.size(path)
        a = start or 0
        a = a if a >= 0 else size + a
        e = size if end is None else min(end, size)
        first = a // BLOCK
        data = b"".join(self.block(path, i) for i in range(first, (e - 1) // BLOCK + 1))
        return data[a - first * BLOCK:e - first * BLOCK]


def fetch(name, folder="era"):
    target = f"{folder}/{name}.npz"
    if os.path.exists(target):
        return name
    fs = Blocks(skip_instance_cache=True)

    def read(var):
        r = OmFileReader.from_fsspec(fs, f"{BASE}{var}/{name}.om")
        n = r.shape[-1]
        return np.stack([np.asarray(r[i:i + 1, LON.start:LON.stop, 0:n])[0, ::2] for i in LAT])

    wind = np.hypot(read("wind_u_component_100m"), read("wind_v_component_100m"))
    sun = read("shortwave_radiation")
    pack = lambda x, f: np.where(np.isnan(x), 65535, np.round(x * f)).astype("u2")
    tmp = f"{folder}/tmp_{name}_{os.getpid()}.npz"
    np.savez_compressed(tmp, w=pack(wind, 100), s=pack(sun, 1))
    os.rename(tmp, target)
    return name


if __name__ == "__main__":
    os.makedirs("era", exist_ok=True)
    with ProcessPoolExecutor(12) as ex:
        for done in ex.map(fetch, sys.argv[1:] or NAMES):
            print(done, flush=True)
