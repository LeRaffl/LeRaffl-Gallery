import pandas as pd,numpy as np,json
M=pd.read_csv("model.csv",parse_dates=["date"]).set_index("date"); sm=pd.read_csv("smard/daily.csv",parse_dates=["date"]).set_index("date")
M=M.reindex(pd.date_range("1996-01-01","2026-12-31")); M["full"]=M.full.eq(True); sm=sm.reindex(M.index); D=M.index
# Lastprofil (Wochentag, Jahreszeit, Feiertage) aus 2024-2026
def easter(y):
    a=y%19;b,c=divmod(y,100);d,e=divmod(b,4);g=(8*b+13)//25;h=(19*a+b-d-g+15)%30;j,k=divmod(c,4);m=(a+11*h)//319;r=(2*e+2*j-k-h+m+32)%7;n=(h-m+r+90)//25;return pd.Timestamp(y,n,(h-m+r+n+19)%32)
hol=set()
for y in range(1996,2027):
    E=easter(y); hol|={E+pd.Timedelta(days=k) for k in(-2,1,39,50)}|{pd.Timestamp(y,*x) for x in((1,1),(5,1),(10,3),(12,25),(12,26))}
h=D.isin(list(hol)); xm=((D.month==12)&(D.day>=24)|(D.month==1)&(D.day<=1)); a=2*np.pi*D.dayofyear/365.25
wd=np.where(h,6,D.dayofweek)
X=np.column_stack([*[wd==i for i in range(7)],xm,*[f(k*a) for k in(1,2,3) for f in(np.cos,np.sin)]]).astype(float)
def prof(ys):
    m=D.year.isin(ys)&sm.load.notna(); return X@np.linalg.lstsq(X[m],sm.load.values[m],rcond=None)[0]
L26=prof([2024,2025,2026]); L15=prof([2015,2016])
print("Last MAPE 24-26 %",round(100*np.nanmean(abs(L26/sm.load-1)[D.year>=2024]),1))
c26=M.loc["2026",["cap_won","cap_woff","cap_pv"]].mean()
wT=24*(M.cf_won*c26.iloc[0]+M.cf_woff*c26.iloc[1]); sT=24*M.cf_pv*c26.iloc[2]
wt,st=wT/L26,sT/L26
wm,s_m=(sm.won+sm.woff)/sm.load,sm.pv/sm.load
wh,sh=24*(M.cf_won*M.cap_won+M.cf_woff*M.cap_woff)/sm.load,24*M.cf_pv*M.cap_pv/sm.load
def cl(w,s): return np.where(w.isna()|s.isna()|~M.full.values,"-",np.where(w>=.12,"n",np.where(s<.08,"A","B")))
def tab(k): return pd.Series(k,index=D).groupby(D.year).value_counts().unstack(fill_value=0).reindex(columns=["A","B"],fill_value=0)
T=pd.concat({"gemessen":tab(cl(wm,s_m)),"modell_gleicher_park":tab(cl(wh,sh)),"heutiger_park":tab(cl(wt,st))},axis=1)
if __name__=="__main__":
    print(T.to_string())
    k,o=cl(wh,sh),cl(wm,s_m); q=(o!="-")&(k!="-")
    for a0,b0 in((2015,2020),(2021,2026)):
        z=q&(D.year>=a0)&(D.year<=b0); print(a0,b0); print(pd.crosstab(pd.Series(o[z],name="gemessen"),pd.Series(k[z],name="modell")))
