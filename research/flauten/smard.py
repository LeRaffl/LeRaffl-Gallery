import urllib.request,json,sys,datetime as d,csv
from zoneinfo import ZoneInfo
F=dict(load=410,won=4067,woff=1225,pv=4068,bio=4066,hydro=1226,other_re=1228,c_won=186,c_woff=4076,c_pv=188)
B="https://www.smard.de/app/chart_data"
g=lambda u:json.load(urllib.request.urlopen(u,timeout=40))
out={}
for n,f in F.items():
    try:
        ts=g(f"{B}/{f}/DE/index_day.json")["timestamps"]
        k=0
        for t in ts:
            for a,v in g(f"{B}/{f}/DE/{f}_DE_day_{t}.json")["series"]:
                if v is None: continue
                day=d.datetime.fromtimestamp(a/1000,ZoneInfo("Europe/Berlin")).date().isoformat()
                out.setdefault(day,{})[n]=v;k+=1
        print(n,k)
    except Exception as e: print(n,f,"ERR",e)
w=csv.writer(open("smard/daily.csv","w"));w.writerow(["date",*F])
for k in sorted(out): w.writerow([k,*[out[k].get(n,"") for n in F]])
