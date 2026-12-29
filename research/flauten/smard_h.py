"""SMARD-Stundenwerte (UTC) nach smard/hourly.csv: Last, Wind an Land, Wind auf See, Solar."""
import json,time,urllib.request
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
F=dict(load=410,won=4067,woff=1225,pv=4068); B="https://www.smard.de/app/chart_data"
def get(u):
    for k in range(4):
        try: return json.load(urllib.request.urlopen(u,timeout=30))
        except Exception:
            if k==3: raise
            time.sleep(2**k)
jobs=[(n,f,t) for n,f in F.items() for t in get(f"{B}/{f}/DE/index_hour.json")["timestamps"]]
def one(j): return j[0],get(f"{B}/{j[1]}/DE/{j[1]}_DE_hour_{j[2]}.json")["series"]
out={n:{} for n in F}
with ThreadPoolExecutor(6) as ex:
    for n,s in ex.map(one,jobs): out[n].update({a:v for a,v in s if v is not None})
d=pd.DataFrame(out).sort_index(); d.index=pd.to_datetime(d.index,unit="ms",utc=True)
d.to_csv("smard/hourly.csv",index_label="time"); print(len(jobs),d.shape,d.index[[0,-1]],d.isna().sum().to_dict())
