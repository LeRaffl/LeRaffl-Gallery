import sys; sys.path.insert(0,"code")
from count import *
HERE=__file__.rsplit("/",1)[0]
fw,fp=.955,1.209      # Einspeisung/Modell 2015-2017 (stats.py)
other=(sm.bio+sm.hydro+sm.other_re.fillna(0)); o26=(other/sm.load)["2026"].mean()
# IRENA (via Our World in Data), GW am Jahresende
WI=dict(zip(range(2000,2015),[6.095,8.754,12.001,14.381,16.419,18.248,20.474,22.116,22.794,25.732,26.903,28.712,30.979,33.477,38.614]))
PV=dict(zip(range(2000,2015),[.114,.195,.26,.435,1.105,2.056,2.899,4.17,6.12,10.566,18.006,25.916,34.077,36.71,37.9]))
x=D.year+(D.dayofyear-1)/365.25; ip=lambda c:np.interp(x,[y+1 for y in c],list(c.values()))*1000
wr=24*fw*M.cf_won*ip(WI)/L15; sr=24*fp*M.cf_pv*ip(PV)/L15          # vor 2000: 6,1 GW als Obergrenze
pre=D.year<2015; w=wm.where(~pre,wr); s=s_m.where(~pre,sr)
e=(other/sm.load+wm+s_m).where(~pre,w+s+.06)                       # 6 %: Wasser und Biomasse, grob
ok=M.full.values
P=lambda v,o:[int(a) if b and a==a else -1 for a,b in zip(np.floor(v*1000+1e-9),o)]
data={"h":dict(w=P(wt,ok),s=P(st,ok),e=P(wt+st+o26,ok)),"r":dict(w=P(w,ok|~pre),s=P(s,ok|~pre),e=P(e,ok|~pre))}
H=T["heutiger_park"];G=T["gemessen"]; data["maxh"]=int((H.A+H.B).max()*1.08)
a15,a26,h15=G.A[2015],G.A[2026],H.A[2015]; ab=H.A+H.B
text=dict(h1="Dunkelflauten sind selten geworden. Am Wetter liegt es nicht.",
sub=f"2015 gab es in Deutschland {a15} Dunkelflauten-Tage, 2026 bisher {a26}. Zusammen mit den windarmen Sonnentagen sank die Zahl von {a15+G.B[2015]} auf {a26+G.B[2026]}. Rechnet man das Wetter der letzten 31 Jahre mit dem heutigen Kraftwerkspark durch, zeigt sich kein Trend: Den Unterschied machen die Windräder und Solaranlagen, die seither dazugekommen sind.",
kpis=[[f"{a15} → {a26}","Dunkelflauten-Tage 2015 und 2026, gemessen"],[f"{h15} statt {a15}","Dunkelflauten-Tage hätte das Wetter von 2015 mit den heutigen Anlagen gebracht"],[f"{H.A.min()} bis {H.A.max()}",f"Dunkelflauten-Tage pro Jahr je nach Wetter seit 1996, im Schnitt {round(H.A.mean())}"]],
h="Jedes Jahr mit den Anlagen und dem Stromverbrauch von heute gerechnet. Die Unterschiede zwischen den Jahren kommen also nur vom Wetter. Ein Klick auf ein Jahr öffnet unten den Kalender.",
r="Mit den Anlagen, die damals standen. Ab 2015 gemessen, 2000 bis 2014 rekonstruiert. Vor 2000 zählt jeder Tag als Flaute, weil selbst bei Sturm zu wenige Windräder standen, um 12 % der Last zu decken. Ohne nennenswerte Solarleistung gilt damals auch ein windstiller Sommertag als Dunkelflaute.",
method=f"""<p><b>Einstufung.</b> Ein Tag ist eine Flaute, wenn Wind weniger als 12 % der Netzlast deckt. Liegt Solar dabei unter 8 %, ist es eine Dunkelflaute (A), sonst eine Windflaute mit Sonne (B). Mit den gemessenen SMARD-Werten ergeben sich dieselben Zahlen wie im Vorbild.</p>
<p><b>Heutiger Kraftwerkspark.</b> Aus stündlichem Wind in 100 m Höhe und Sonneneinstrahlung (ERA5) wird die Einspeisung pro Tag geschätzt, angepasst an die SMARD-Messwerte (Wind 2021 bis 2026, Solar 2025 und 2026). Dazu kommen die mittlere Anlagenleistung von 2026 und ein typischer Lastverlauf aus 2024 bis 2026, ohne den Einfluss der Temperatur auf den Verbrauch.</p>
<p><b>Wie gut das passt.</b> Mit der jeweils damaligen Leistung gerechnet, ordnet das Modell in den Jahren 2015 bis 2020, die beim Wind nicht zur Anpassung dienten, 97 % der Tage richtig als Flaute oder keine Flaute ein. Einzelne Tage nahe an der Schwelle können trotzdem falsch liegen, die Jahressummen um einige Tage.</p>
<p><b>Kein Trend.</b> Die Zahl der Flautentage (A und B) ändert sich mit heutigem Park rechnerisch um +1,5 Tage pro Jahrzehnt. Das ist nicht von Zufall zu unterscheiden (p = 0,48), denn einzelne Jahre schwanken zwischen {ab.min()} und {ab.max()} Tagen.</p>
<p><b>Rekonstruktion 2000 bis 2014.</b> Damalige installierte Leistung mal Wetter, mit der Last von 2015/2016. Das ist gröber als die Messwerte ab 2015. Für 1996 bis 1999 sind im Kalender Obergrenzen angegeben, gerechnet mit den 6,1 GW Wind von Ende 2000.</p>
<p><b>Was die Zahl nicht sagt.</b> Importe und andere Kraftwerke sind nicht berücksichtigt, Speicher nur in der Ansicht „Mit Speichern“. SMARD erfasst nur die Einspeisung ins öffentliche Netz, selbst verbrauchter Solarstrom fehlt. 2026 reicht gemessen bis 26.12., mit Wetterdaten bis 23.12.</p>""")
t=open(HERE+"/template.html").read().replace("/*DATA*/",json.dumps(data,separators=(",",":"))).replace("/*TEXT*/",json.dumps(text,ensure_ascii=False,default=str))
open(sys.argv[1],"w").write(t)
R=pd.Series(cl(w,s),index=D)
def c2(p): return np.where((np.array(p["w"])<0),"-",np.where(np.array(p["w"])>=120,"n",np.where(np.array(p["s"])<80,"A","B")))
print("Rundung ok:",(c2(data["h"])==cl(wt,st)).all(), sum(v>=0 for v in data['r']['w'][-365:]), sum(v>=0 for v in data['h']['w'][-365:]),"| damals:",tab(c2(data["r"])).loc[[1996,1999,2000,2002,2005,2008,2010,2012,2014,2015,2026]].T.to_string())
