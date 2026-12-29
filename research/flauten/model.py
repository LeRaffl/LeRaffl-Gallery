import sys; sys.path.insert(0,"code")
import numpy as np,pandas as pd
from scipy.optimize import nnls
from load import *
t,W,S=weather(); loc=t.tz_convert("Europe/Berlin").tz_localize(None).normalize()
bad=(W==65535).any((0,1))|(S==65535).any((0,1)); print("Stunden",len(t),"fehlend",bad.sum(),t[0],t[-1])
days,ix=np.unique(loc.values,return_inverse=True); full=np.bincount(ix,~bad)>=23
def daily(a): return np.stack([np.bincount(ix,x)/np.bincount(ix) for x in a]).T   # Tage x Region
ws=np.where(W==65535,0,W)/100.; rad=np.where(S==65535,0,S).astype(float)
def curve(v,k,c=2.2):          # geglättete Flotten-Leistungskurve
    v=v*k; return np.clip(1/(1+np.exp(-(v-8.6)/1.55))-1/(1+np.exp(8.6/1.55)),0,1)*(1-1/(1+np.exp(-(v-26)/1.2)))
la,lo=np.meshgrid(LAT,LON,indexing="ij")
de=~((la<49)&(lo<7.5)|(la<50.5)&(lo>12.6)|(la>=54.8)&(lo>9.6)|(lo>14.6)|(la<51)&(lo<6.3)|(la>=53.5)&(lo<7)|(la>=54)&(lo<8.5)|(la>54.4)&(lo>10.5))
reg=(np.digitize(la,[49,50.5,52,53.3])*3+np.digitize(lo,[8.8,11.3]))
sea=[(la>=53.9)&(la<=54.6)&(lo>=6)&(lo<=7.5),(la>=54.4)&(lo>=6.9)&(lo<=8.1),(la>=54.5)&(lo>=12.9)&(lo<=14.1)]
R=[r for r in np.unique(reg[de])]
def feat(f,masks): return daily([f(m) for m in masks])
sm=pd.read_csv("smard/daily.csv",parse_dates=["date"]).set_index("date")
D=pd.DatetimeIndex(days); y=sm.reindex(D)
def cap(c):                    # Jahresanfangswerte linear verbinden
    a=sm[c].groupby(sm.index.year).first(); a[2027]=2*a[2026]-a[2025]
    return np.interp(D.year+(D.dayofyear-1)/365.25,a.index,a.values)
C={c:cap("c_"+c) for c in("won","woff","pv")}
obs={c:y[c].values/C[c]/24 for c in C}
ok=full&y.load.notna().values&y.won.notna().values
best={}
for c,masks,tr in(("won",[de&(reg==r) for r in R],range(2021,2027)),("woff",sea,range(2021,2027))):
    res=[]
    for k in np.arange(.8,1.61,.1):
        X=feat(lambda m:curve(ws[m],k).mean(0),masks); m=ok&np.isin(D.year,list(tr))
        b,r=nnls(X[m],obs[c][m]); res.append((r,k,b,X@b,masks,c))
    best[c]=min(res,key=lambda q:q[0]); print(c,"k",round(best[c][1],2),"Gewichte",best[c][2].round(2))
X=feat(lambda m:rad[m].mean(0),[de&(reg==r) for r in R])/1000
doy=2*np.pi*D.dayofyear/365.25; m=ok&(D.year>=2025)
b,_=nnls(X[m],obs["pv"][m]); p=X@b
H=np.column_stack([np.ones(len(D)),np.cos(doy),np.sin(doy),np.cos(2*doy),np.sin(2*doy)])
g=np.linalg.lstsq(H[m]*p[m,None],obs["pv"][m],rcond=None)[0]; best["pv"]=(0,0,g,p*(H@g))
cf={c:best[c][3] for c in C}
for c in C:
    for Y in range(2015,2027):
        q=ok&(D.year==Y); o,h=obs[c][q],cf[c][q]
        print(c,Y,"r",round(np.corrcoef(o,h)[0,1],3),"Bias%",round(100*(h.mean()/o.mean()-1),1),end=" | " if Y%3 else "\n")
pd.DataFrame({"full":full,**{"cf_"+c:cf[c] for c in C},**{"cap_"+c:C[c] for c in C}},index=D).to_csv("model.csv",index_label="date")

# Stündliche Auslastung mit denselben Gewichten, für die 48-Stunden-Definitionen (defs.py)
hr={c:sum(g*curve(ws[m],best[c][1]).mean(0) for g,m in zip(best[c][2],best[c][4])) for c in("won","woff")}
hr["pv"]=sum(g*rad[de&(reg==r)].mean(0) for g,r in zip(b,R))/1000*(H@best["pv"][2])[ix]
q=pd.DataFrame(hr,index=t); q[bad]=np.nan; q.to_csv("model_hourly.csv",index_label="time",float_format="%.4f")
