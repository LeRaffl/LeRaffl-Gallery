"""Dunkelflauten-Tage nach DWD, KIT und Bundesnetzagentur, je Tag als Bitmaske nach defs.json.

DWD (1): Wind und Solar im 48-Stunden-Mittel unter 10 % der installierten Leistung.
KIT (2): wie DWD, unter 6 % (Mockert et al. 2023).
Bundesnetzagentur (4): in mindestens 48 Stunden am Stück durchgehend unter 15 %.
Ein Kalendertag zählt, wenn mehr als die Hälfte seiner Stunden in einer solchen Phase liegt.
"""
import json
import numpy as np, pandas as pd
D=pd.date_range("1996-01-01","2026-12-31"); K=["won","woff","pv"]
C=pd.read_csv("model.csv",parse_dates=["date"]).set_index("date")[["cap_"+k for k in K]].reindex(D).ffill()
S=pd.read_csv("smard/hourly.csv",parse_dates=["time"]).set_index("time"); H=pd.read_csv("model_hourly.csv",parse_dates=["time"]).set_index("time")
T=pd.date_range("1995-12-31 23:00","2026-12-31 22:00",freq="h",tz="UTC"); day=T.tz_convert("Europe/Berlin").tz_localize(None).normalize()
S,H=S.reindex(T),H.reindex(T)[K]
# Leistung je Tag, damals: SMARD ab 2015, davor IRENA wie in build.py (Wind an Land und auf See zusammen, vor 2000: 6,1 GW)
WI=dict(zip(range(2000,2015),[6.095,8.754,12.001,14.381,16.419,18.248,20.474,22.116,22.794,25.732,26.903,28.712,30.979,33.477,38.614]))
PV=dict(zip(range(2000,2015),[.114,.195,.26,.435,1.105,2.056,2.899,4.17,6.12,10.566,18.006,25.916,34.077,36.71,37.9]))
x=D.year+(D.dayofyear-1)/365.25; ip=lambda c:np.interp(x,[y+1 for y in c],list(c.values()))*1000
fw,fp=.955,1.209; ix=D.get_indexer(day); old=(D.year<2015)[ix]
c=C.values[ix]; gen_m=(H.values*c).sum(1); cap=c.sum(1)
cw,cp=ip(WI)[ix],ip(PV)[ix]
then=np.where(old,(fw*H.won.values*cw+fp*H.pv.values*cp)/(cw+cp),S[K].sum(axis=1,min_count=3).values/cap)
c26=C.loc["2026"].mean().values; now=(H.values*c26).sum(1)/c26.sum()
def cover(ok):                                  # ok[i]: das 48-h-Fenster ab Stunde i erfüllt die Bedingung
    d=np.zeros(len(T)+1); i=np.flatnonzero(ok); np.add.at(d,i,1); np.add.at(d,i+48,-1); return np.cumsum(d)[:-1]>0
def flags(cf):
    v=np.isfinite(cf); z=np.where(v,cf,0); s=np.r_[0,np.cumsum(z)]; n=np.r_[0,np.cumsum(v)]; full=n[48:]-n[:-48]==48; m=(s[48:]-s[:-48])/48
    b=np.r_[0,np.cumsum(v&(z<.15))]; run=b[48:]-b[:-48]==48
    out=np.zeros(len(D),int)
    for bit,w in((1,full&(m<.10)),(2,full&(m<.06)),(4,run)):
        e=cover(w); out+=bit*(np.bincount(ix,e,len(D))>np.bincount(ix,minlength=len(D))/2)
    have=np.bincount(ix,v,len(D))>=23; return out,have
if __name__=="__main__":
    res={}
    for n,cf in(("r",then),("h",now),("test",gen_m/cap)):
        o,ok=flags(cf); res[n]=o,ok
        t=pd.DataFrame({k:(o&b>0)&ok for k,b in(("DWD",1),("KIT",2),("BNetzA",4))},index=D).groupby(D.year).sum(); t["n"]=np.bincount(D.year-1996,ok)
        if n!="test": print(n); print(t.T.to_string())
    m,o=res["test"],res["r"]; q=m[1]&o[1]&(D.year>=2015)
    for k,b in(("DWD",1),("KIT",2),("BNetzA",4)):
        a,p=(o[0][q]&b)>0,(m[0][q]&b)>0; print(k,"gemessen",a.sum(),"Modell",p.sum(),"beide",(a&p).sum(),"gleich %",round(100*(a==p).mean(),1))
    json.dump({n:"".join(str(f) if k else "0" for f,k in zip(*res[n])) for n in("h","r")},open("defs.json","w"))
