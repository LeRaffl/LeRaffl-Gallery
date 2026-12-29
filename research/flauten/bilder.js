// Bilder zum Artikel aus daten/*.csv und der fertigen Seite.
// Aufruf: node research/flauten/bilder.js <Zielordner>   (braucht playwright)
const {chromium}=require("playwright"),fs=require("fs"),path=require("path");
const out=process.argv[2],page=path.resolve(__dirname,"../../flauten/index.html");
const csv=f=>{const[h,...r]=fs.readFileSync(path.join(__dirname,"daten",f),"utf8").trim().split(/\r?\n/).map(l=>l.split(","));return r.map(x=>Object.fromEntries(h.map((k,i)=>[k,k=="datum"?x[i]:x[i]===""?null:+x[i]])))};
const T=csv("tage.csv"),J=csv("jahre.csv"),L=csv("leistung.csv");
const A="#d6246e",B="#f2a600",U="#257de0",G="#c9ccd1",INK="#191919",MUT="#666",LINE="#e2e2de";
const de=(x,n=0)=>x.toLocaleString("de-DE",{minimumFractionDigits:n,maximumFractionDigits:n});
const tx=(x,y,t,o={})=>`<text x="${x}" y="${y}" text-anchor="${o.a||"start"}" font-size="${o.s||16}" font-weight="${o.w||400}" fill="${o.f||MUT}">${t}</text>`;
const bar=(x,y,w,h,c)=>h<=0?"":`<path d="M${x},${y+h}v${-Math.max(0,h-4)}q0,-${Math.min(4,h)} 4,-${Math.min(4,h)}h${w-8}q4,0 4,${Math.min(4,h)}v${Math.max(0,h-4)}z" fill="${c}"/>`;
const rect=(x,y,w,h,c)=>h<=0||w<=0?"":`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${c}"/>`;
const grid=(x0,x1,vs,y,f)=>vs.map(v=>`<line x1="${x0}" x2="${x1}" y1="${y(v)}" y2="${y(v)}" stroke="${LINE}"/>`+tx(x0-10,y(v)+5,f(v),{a:"end",s:15})).join("");
const leg=(items,y=16)=>{let x=0;return items.map(([c,t])=>{const s=`<rect x="${x}" y="${y-13}" width="16" height="16" rx="4" fill="${c}"/>`+tx(x+24,y,t,{s:17});x+=24+t.length*8.8+30;return s}).join("")};
const frame=(t,s,svg,h,src)=>`<!doctype html><meta charset=utf-8><style>body{margin:0;background:#fff;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;color:${INK}}main{width:1120px;padding:36px 40px 26px}h1{font-size:32px;line-height:1.2;margin:0 0 6px;letter-spacing:-.01em}p{margin:0 0 22px;font-size:19px;line-height:1.4;color:${MUT}}footer{margin-top:16px;font-size:14px;color:${MUT}}svg text{font-variant-numeric:tabular-nums}</style><main><h1>${t}</h1><p>${s}</p><svg width="1120" height="${h}" viewBox="0 0 1120 ${h}" font-family="system-ui,-apple-system,Segoe UI,sans-serif">${svg}</svg><footer>${src} Auswertung: @LeRaffl, CC BY 4.0.</footer></main>`;
const SM="Daten: Bundesnetzagentur | SMARD.de.",ER="Daten: Bundesnetzagentur | SMARD.de, ERA5 (Copernicus) über Open-Meteo.";
const P={};

{ // 1 Zwei Wochen im Dezember
 const d=T.filter(r=>r.datum>="2026-11-30"&&r.datum<="2026-12-13"),y=v=>330-v*4.6,w=66;let s=leg([[U,"Wind"],[B,"Sonne"]]);const g=`<g transform="translate(0,40)">`;let q=grid(50,1110,[0,20,40,60],y,v=>v+" %");
 d.forEach((r,i)=>{const x=62+i*75,a=r.wind_damals_pct,b=r.solar_damals_pct,t=a+b;q+=rect(x,y(a),w,330-y(a),U)+bar(x,y(t),w,Math.max(0,y(a)-y(t)-2),B)+tx(x+w/2,y(t)-8,de(t)+" %",{a:"middle",f:INK,s:16,w:["2026-12-04","2026-12-09"].includes(r.datum)?700:400})+tx(x+w/2,354,+r.datum.slice(8)+"."+ +r.datum.slice(5,7)+".",{a:"middle",s:15})});
 P["01-zwei-tage-im-dezember"]=frame("Fünf Tage liegen zwischen fast nichts und fast der Hälfte","Anteil von Wind und Sonne am Stromverbrauch in Deutschland, 30. November bis 13. Dezember 2026",s+g+q+"</g>",405,SM)}
{ // 3 Dunkelflauten-Tage gemessen
 const y=v=>300-v*2.9;let q=grid(50,1110,[0,25,50,75,100],y,v=>v);J.filter(r=>r.jahr>=2015).forEach((r,i)=>{const x=64+i*88,v=r.stromnetz_live_damals;q+=bar(x,y(v),70,300-y(v),A)+tx(x+35,y(v)-9,v,{a:"middle",f:INK,s:19,w:i%11?400:700})+tx(x+35,326,r.jahr+(r.jahr==2026?"*":""),{a:"middle"})});
 P["02-dunkelflauten-tage-gemessen"]=frame("Von 87 auf 11 Dunkelflauten-Tage","Tage im Jahr, an denen Wind unter 12 % und Sonne unter 8 % des Verbrauchs lagen. * 2026 bis 26. Dezember",q,340,SM)}
{ // 4 Fünf Definitionen
 const D=[["stromnetz_live","stromnetz-live.de","Wind unter 12 %, Sonne unter 8 %","des Verbrauchs"],["ise","Fraunhofer ISE","unter 10 % des Verbrauchs,","zwei Tage in Folge"],["dwd","Deutscher Wetterdienst","im Mittel unter 10 % der","Leistung, 48 Stunden"],["bnetza","Bundesnetzagentur","durchgehend unter 15 % der","Leistung, 48 Stunden"],["kit","KIT","im Mittel unter 6 % der","Leistung, 48 Stunden"]];let q="";
 D.forEach(([k,n,a,b],j)=>{const x0=j<2?j*380:(j-2)*380,y0=j<2?0:330,R=J.filter(r=>r.jahr>=2015),y=v=>y0+250-v*1.12;q+=tx(x0,y0+18,n,{f:INK,s:20,w:700})+tx(x0,y0+42,a)+tx(x0,y0+63,b)+`<line x1="${x0}" x2="${x0+345}" y1="${y(0)}" y2="${y(0)}" stroke="${G}"/>`;
  R.forEach((r,i)=>{const x=x0+i*29,v=r[k+"_damals"];q+=bar(x,y(v),25,y(0)-y(v),j<2?A:U);if(i==0||i==11)q+=tx(x+12.5,y(v)-7,v,{a:"middle",f:INK,s:17,w:700})+tx(i?x0+345:x,y(0)+20,r.jahr,{a:i?"end":"start",s:15})})});
 q+=`<g transform="translate(760,60)">`+rect(0,0,16,16,A)+tx(26,14,"gemessen am Verbrauch",{s:18})+rect(0,32,16,16,U)+tx(26,46,"gemessen an der installierten Leistung",{s:18})+"</g>";
 P["04-fuenf-definitionen"]=frame("Fünf Definitionen, zwei völlig verschiedene Geschichten","Dunkelflauten-Tage pro Jahr, 2015 bis 26. Dezember 2026. Gleiche Tage, gleiches Wetter, gleiche Skala",q,612,SM)}
{ // 5 Derselbe Zeitraum, zwei Definitionen
 const cx=2.72,rh=20,x0=52,mo=["Jan","Feb","Mär","Apr","Mai","Jun","Jul","Aug","Sep","Okt","Nov","Dez"];let q="";
 [["stromnetz_live","12 % Wind + 8 % Sonne, gemessen am Verbrauch"],["bnetza","Bundesnetzagentur: 15 % der installierten Leistung, 48 Stunden durchgehend"]].forEach(([k,n],j)=>{const y0=j*330;q+=tx(0,y0+18,n,{f:INK,s:20,w:700});let c=0;
  mo.forEach((m,i)=>{const l=new Date(Date.UTC(2024,i+1,0)).getUTCDate();q+=tx(x0+(c+l/2)*cx,y0+46,m,{a:"middle",s:14});c+=l});q+=tx(1112,y0+46,"Tage",{a:"end",s:14});
  J.filter(r=>r.jahr>=2015).forEach((r,i)=>{const y=y0+54+i*rh;q+=tx(x0-8,y+14,r.jahr,{a:"end",s:14})+tx(1112,y+15,r[k+"_damals"],{a:"end",s:16,f:INK,w:i%11?400:700});
   for(const d of T)if(+d.datum.slice(0,4)==r.jahr&&d[k+"_damals"]!=null){const p=Math.round((Date.UTC(2024,+d.datum.slice(5,7)-1,+d.datum.slice(8))-Date.UTC(2024,0,1))/864e5);q+=`<rect x="${(x0+p*cx).toFixed(2)}" y="${y}" width="2.3" height="${rh-3}" fill="${d[k+"_damals"]?A:"#e3e5e8"}"/>`}})});
 P["05-kalender-zwei-definitionen"]=frame("Dieselben Tage, zwei Kalender","Pink: Dunkelflaute nach der jeweiligen Definition. Gemessene Werte, 2015 bis 26. Dezember 2026",q,635,SM)}
{ // 6 Messlatte
 const y=v=>310-v*4.6,X=j=>90+(j-2015)*82;let q=grid(72,1000,[0,20,40,60],y,v=>v+" GW");const line=(k,c)=>`<path d="${L.map((r,i)=>(i?"L":"M")+X(r.jahr)+","+y(r[k])).join("")}" fill="none" stroke="${c}" stroke-width="3"/>`+[0,11].map(i=>`<circle cx="${X(L[i].jahr)}" cy="${y(L[i][k])}" r="6" fill="${c}" stroke="#fff" stroke-width="2"/>`).join("");
 q+=line("last_mittel_gw","#8a8f98")+line("grenze_bnetza_gw",U)+tx(X(2015),y(L[0].grenze_bnetza_gw)-14,de(L[0].grenze_bnetza_gw)+" GW",{f:INK,s:19,w:700})+tx(X(2026)+16,y(L[11].grenze_bnetza_gw)-2,de(L[11].grenze_bnetza_gw)+" GW",{f:INK,s:19,w:700})+tx(X(2026)+16,y(L[11].grenze_bnetza_gw)+20,"Grenze")+tx(X(2026)+16,y(L[11].last_mittel_gw)-2,de(L[11].last_mittel_gw)+" GW",{f:INK,s:19,w:700})+tx(X(2026)+16,y(L[11].last_mittel_gw)+20,"Verbrauch");
 L.forEach(r=>q+=tx(X(r.jahr),336,r.jahr,{a:"middle",s:15}));
 P["06-die-messlatte-waechst-mit"]=frame("Die Messlatte der Bundesnetzagentur wächst mit","15 % der installierten Wind- und Solarleistung zu Jahresbeginn, verglichen mit dem mittleren Stromverbrauch",q,350,SM)}
{ // 7 Reines Wetter
 const y=v=>290-v*5.4,m=J.reduce((s,r)=>s+r.kit_heute,0)/31;let q=grid(40,1110,[0,10,20,30,40],y,v=>v);J.forEach((r,i)=>{const x=46+i*34.4,v=r.kit_heute;q+=bar(x,y(v),29,290-y(v),U)+tx(x+14.5,y(v)-7,v,{a:"middle",f:INK,s:14})+tx(x+14.5,312,String(r.jahr).slice(2),{a:"middle",s:15})});
 P["08-gleiches-wetter-anlagen-von-heute"]=frame("Flauten schwanken von Jahr zu Jahr, ein Trend ist nicht zu sehen",`Dunkelflauten-Tage nach KIT-Definition, 1996 bis 2026, mit den Anlagen von heute gerechnet. Im Schnitt ${de(m)} Tage.<br>Betrachtet werden nur Wind und Sonne für die Stromerzeugung, nicht das Klima insgesamt`,q,326,ER)}
{ // 8 Zehn schlechteste Tage
 const lo=[[],[]],al=[[],[]];for(let j=1996;j<=2026;j++){const r=T.filter(r=>+r.datum.slice(0,4)==j&&r.wind_solar_park2026_pct!=null);r.forEach(r=>{al[0].push(r.wind_solar_park2015_pct);al[1].push(r.wind_solar_park2026_pct)});r.sort((a,b)=>a.wind_solar_park2026_pct-b.wind_solar_park2026_pct).slice(0,10).forEach(r=>{lo[0].push(r.wind_solar_park2015_pct);lo[1].push(r.wind_solar_park2026_pct)})}
 const M=a=>a.reduce((x,y)=>x+y)/a.length,f=a=>[M(a[0]),M(a[1]),2*M(a[1])],y=v=>330-v*2.7;let q=grid(60,1110,[0,25,50,75,100],y,v=>v+" %");
 [["An den zehn schlechtesten Tagen im Jahr",f(lo),100],["Im Schnitt über alle Tage",f(al),640]].forEach(([n,v,x0])=>{v.forEach((z,i)=>{const x=x0+i*145;q+=bar(x,y(z),110,330-y(z),["#9cc4f2","#257de0","#134a8c"][i])+tx(x+55,y(z)-10,de(z)+" %",{a:"middle",f:INK,s:22,w:700})+tx(x+55,354,["Anlagen 2015","Anlagen 2026","doppelt so viele"][i],{a:"middle",s:15})});q+=tx(x0+200,386,n,{a:"middle",f:INK,s:19,w:700})});
 P["09-ausbau-hilft-auch-an-schlechten-tagen"]=frame("Mehr Anlagen helfen auch an den schlechtesten Tagen","Was Wind und Sonne vom Verbrauch decken. Immer dasselbe Wetter (1996 bis 2026) und derselbe Verbrauch",q,400,ER)}
(async()=>{
 const b=await chromium.launch(),p=await b.newPage({viewport:{width:1200,height:900},deviceScaleFactor:2});
 const shot=async(n,h)=>{await p.setContent(h);await p.locator("main").screenshot({path:path.join(out,n+".png")})};
 const s=await b.newPage({viewport:{width:1100,height:1000},deviceScaleFactor:2});await s.goto("file://"+page);
 const S=await s.evaluate(()=>[{b:0,v:0,i:0,a:100},{b:1000,v:0,i:0,a:100},{b:0,v:0,i:0,a:130},{b:400,v:5,i:3.5,a:130}].map(q=>{Object.assign(P,q);sim();count("s");const z=Object.values(cnt.s);return[z.reduce((s,c)=>s+c.C,0)/31,z.reduce((s,c)=>s+c.A+c.B+c.C,0)/31]}));
 {const N=["Anlagen von heute","nur Batterien: 1.000 GWh","nur Ausbau: 30 % mehr Wind und Solar","30 % mehr Ausbau, 400 GWh Batterien, 5 Mio. V2G-Autos, 3,5 GW Industrie"],x=v=>v*17;let q=leg([[U,"auf mindestens 60 % des Verbrauchs gebracht"],[A,"bleibt übrig"]]);
  S.forEach(([c,n],i)=>{const y=62+i*92;q+=tx(0,y,N[i],{f:INK,s:18})+rect(0,y+12,x(c)-2,40,U)+rect(x(c),y+12,x(n)-x(c),40,A)+(c>1.5?tx(x(c)/2,y+38,de(c),{a:"middle",f:"#fff",s:19,w:700}):"")+tx(x(c)+x(n-c)/2,y+38,de(n)-de(c),{a:"middle",f:"#fff",s:19,w:700})+tx(x(n)+12,y+38,de(n)+" Flautentage",{s:17})});
  await shot("10-speicher-und-ausbau",frame("Batterien allein reichen nicht, mit Ausbau schon eher","Flautentage pro Jahr (Wind unter 12 % des Verbrauchs, mit und ohne Sonne), Schnitt über das Wetter 1996 bis 2026",q,410,ER))}
 for(const n in P)await shot(n,P[n]);
 for(const[n,m,t,u]of[["03-kalender-gemessen","r","Jeder Tag seit 1996","Pink: Wind unter 12 % und Sonne unter 8 % des Verbrauchs. Mit den Anlagen von damals, ab 2015 gemessen, 2000 bis 2014 rekonstruiert, davor gab es kaum Windräder"],["07-kalender-anlagen-von-heute","h","Dasselbe Wetter mit den Anlagen von heute","Pink: Wind unter 12 % und Sonne unter 8 % des Verbrauchs. Jede Zeile das echte Wetter des Jahres, gerechnet mit den Anlagen von 2026"]]){
  await s.goto("about:blank");await s.goto("file://"+page);await s.click(`[data-m=${m}]`);
  await s.evaluate(([t,u])=>{const c=document.getElementById("ov").closest("section");c.querySelector("h2").textContent=t;c.querySelector("h2").style.fontSize="26px";document.getElementById("otext").textContent=u+".";c.style.border=0;c.style.borderRadius=0;c.insertAdjacentHTML("beforeend",'<p class="mut" style="font-size:13px;margin:14px 0 0">Daten: Bundesnetzagentur | SMARD.de, ERA5 (Copernicus) über Open-Meteo, IRENA. Auswertung: @LeRaffl, CC BY 4.0.</p>')},[t,u]);
  await s.locator("section",{has:s.locator("#ov")}).screenshot({path:path.join(out,n+".png")})}
 await b.close();console.log(JSON.stringify(S))})();
