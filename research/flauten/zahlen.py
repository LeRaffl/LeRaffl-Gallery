"""Auswertungen zum Nachrechnen: schreibt daten/*.csv und druckt die Kennzahlen aus README.md.

Aufruf aus dem Arbeitsordner (siehe README), nach defs.py:
    python3 code/zahlen.py <Pfad zu flauten/index.html> <Zielordner>
"""
import sys; sys.path.insert(0,"code")
import json,re,io,contextlib
import numpy as np,pandas as pd
from scipy.stats import linregress
with contextlib.redirect_stdout(io.StringIO()): from count import M,L26,sm
page,out=sys.argv[1:3]
P=json.loads(re.search(r"^const D=(\{.*\});$",open(page).read(),re.M).group(1))
d=pd.date_range("1996-01-01",periods=len(P["h"]["w"]),name="datum"); y=d.year; N=("stromnetz_live","ise","dwd","bnetza","kit")
def flags(m):
    w,s=(np.array(P[m][k]) for k in "ws"); ok=w>=0; low=ok&(w+s<100); b=np.array([int(c) for c in P["f"][m]])
    return ok,dict(zip(N,(ok&(w<120)&(s<80),low&(np.r_[False,low[:-1]]|np.r_[low[1:],False]),ok&(b&1>0),ok&(b&4>0),ok&(b&2>0))))
T=pd.DataFrame(index=d); J=[]
for m,n in(("r","damals"),("h","heute")):
    ok,F=flags(m)
    for k,c in(("w","wind"),("s","solar"),("e","erneuerbare")): T[f"{c}_{n}_pct"]=np.where(ok,np.array(P[m][k])/10,np.nan)
    for k,f in F.items():
        T[f"{k}_{n}"]=np.where(ok,f.astype(float),np.nan); J.append(pd.Series(f).groupby(y).sum().rename(f"{k}_{n}"))
    J.append(pd.Series(ok).groupby(y).sum().rename(f"tage_mit_daten_{n}"))
# Wind + Solar am Verbrauch bei gleichem Wetter und Verbrauch, Park von 2015 und 2026
M=M.iloc[:len(d)]; cap=lambda j:M.loc[str(j),["cap_won","cap_woff","cap_pv"]].mean().values
share=lambda c:2400*(M.cf_won*c[0]+M.cf_woff*c[1]+M.cf_pv*c[2]).values/L26[:len(d)]
ok=T.wind_heute_pct.notna().values
for j in(2015,2026): T[f"wind_solar_park{j}_pct"]=np.where(ok,share(cap(j)),np.nan).round(2)
T.to_csv(f"{out}/tage.csv",float_format="%g"); J=pd.concat(J,axis=1); J.index.name="jahr"; J.to_csv(f"{out}/jahre.csv")
g=sm.iloc[:len(d)].groupby(y); C=(g[["c_won","c_woff","c_pv"]].first()/1000).loc[2015:].round(2); C.columns=["wind_land_gw","wind_see_gw","solar_gw"]
C["grenze_bnetza_gw"]=(.15*C.sum(axis=1)).round(2); C["last_mittel_gw"]=(g.load.mean()/24000).round(2); C.index.name="jahr"; C.to_csv(f"{out}/leistung.csv")
a,b=T.wind_solar_park2015_pct,T.wind_solar_park2026_pct
low=np.concatenate([np.flatnonzero(ok&(y==j))[np.argsort(b.values[ok&(y==j)])[:10]] for j in range(1996,2027)])
print("Zehn schlechteste Tage je Jahr, Park 2015/2026/doppelt:",*[round(v,1) for v in(a.iloc[low].mean(),b.iloc[low].mean(),2*b.iloc[low].mean())])
print("Alle Tage:",*[round(v,1) for v in(a.mean(),b.mean(),2*b.mean())])
rest=T.erneuerbare_heute_pct-T.wind_heute_pct-T.solar_heute_pct; u=2*b+rest>100; w=d.month.isin([10,11,12,1,2,3])
print("Überschusstage je Jahr bei doppeltem Park:",round(u.sum()/31,1),"davon Oktober bis März:",round((u&w).sum()/31,1))
for k in N:
    c=J[f"{k}_heute"]; q=linregress(c.index,c); print(k,"Trend je Jahrzehnt",round(q.slope*10,1),"p",round(q.pvalue,2),"Mittel 1996-2005",round(c.loc[:2005].mean(),1),"2016-2026",round(c.loc[2016:].mean(),1))
