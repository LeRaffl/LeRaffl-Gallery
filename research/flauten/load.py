import numpy as np,pandas as pd,glob,os
LAT=np.arange(47.5,55.01,.5); LON=np.arange(6,15.01,.5)
def weather():
    W=[];S=[];T=[]
    for f in glob.glob("era/[yc]*.npz"):
        n=os.path.basename(f)[:-4]; k,v=n.split("_"); z=np.load(f); w,s=z["w"],z["s"]
        t=pd.date_range(f"{v}-01-01",periods=w.shape[-1],freq="h",tz="UTC") if k=="year" else pd.to_datetime(int(v)*504*3600+np.arange(w.shape[-1])*3600,unit="s",utc=True)
        W.append(w);S.append(s);T.append(t)
    t=T[0].append(T[1:]); W=np.concatenate(W,-1);S=np.concatenate(S,-1)
    o=np.argsort(t.values,kind="stable"); t=t[o]; keep=~t.duplicated()&(t>=pd.Timestamp("1995-12-31 23:00",tz="UTC"))
    return t[keep],W[...,o][...,keep],S[...,o][...,keep]
