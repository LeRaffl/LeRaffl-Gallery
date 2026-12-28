import sys; sys.path.insert(0,"code")
from count import *
from scipy.stats import kendalltau,linregress
print(T.tail(12).to_string())
k,o=cl(wh,sh),cl(wm,s_m)
for a0,b0 in((2015,2020),(2021,2026)):
    z=(o!="-")&(k!="-")&(D.year>=a0)&(D.year<=b0); print(a0,b0,"Treffer",round((o==k)[z].mean()*100,1),"A+B erkannt",round(((o!="n")==(k!="n"))[z].mean()*100,1)); print(pd.crosstab(pd.Series(o[z],name="gem"),pd.Series(k[z],name="mod")).to_string())
H=T["heutiger_park"]; H=H.assign(AB=H.A+H.B)
print(H.describe().round(1).to_string())
for c in H: q=linregress(H.index,H[c]); print(c,"Trend/Jahrzehnt",round(q.slope*10,1),"p",round(q.pvalue,2),"Kendall p",round(kendalltau(H.index,H[c]).pvalue,2),"96-10",round(H[c][:2010].mean(),1),"11-26",round(H[c][2011:].mean(),1))
m=lambda f:((D.year>=2015)&(D.year<=2017)&f.notna()&M.full).values
fw=(sm.won+sm.woff)[m(sm.won)].sum()/(24*(M.cf_won*M.cap_won+M.cf_woff*M.cap_woff))[m(sm.won)].sum(); fp=sm.pv[m(sm.pv)].sum()/(24*M.cf_pv*M.cap_pv)[m(sm.pv)].sum(); print("Faktoren 15-17",round(fw,3),round(fp,3))
q=24*fw*M.cf_won*6095/L15; print("max Windanteil 1996-99 bei 6,1 GW",round(q[:"1999"].max()*100,1),(q[:"1999"]>=.12).sum())
cc=D.month; A=pd.Series(cl(wt,st)=="A",index=D); print("A je Monat",A.groupby(cc).sum().to_dict())
