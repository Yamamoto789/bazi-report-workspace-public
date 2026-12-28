"use strict";
const el=id=>document.getElementById(id);
const names={wood:"木",fire:"火",earth:"土",metal:"金",water:"水"};
const elem=e=>names[e]||"未定";
const grade={effective:"有力",limited:"受限",blocked:"受阻",missing:"缺位"};
const strength={weak:"偏弱",strong:"偏強",balanced:"中和",review:"待核"};
const tier={supported:"交叉支持",provisional:"條件性首選",contested:"取法未決",withheld:"暫緩"};
const labels={retained:"沿用原方向",restored:"歲運接通制化",withdrawn:"原方向受阻",unresolved:"仍有分歧",changed:"條件性改選",withheld:"暫緩"};
const why={retained:"尚未見足以改選的制化變化，保留原局的判斷條件。",restored:"本期出現能作用於失衡處的路徑，可列為條件性方向，仍須覆核格局。",withdrawn:"原方向的作用條件受到干擾，本期暫緩指定首選。",unresolved:"尚未出現能同時通過各項限制的方向，保留分歧。",changed:"原方向受阻，另有可接通的制化路徑，須覆核。",withheld:"先確認原局條件。"};
const acts={resource:"印重，查財制印",authority:"官殺重，查印化官殺",output:"食傷重，查印制食傷",wealth:"財重，查比劫分財",peers:"比劫重，查食傷洩秀"};
const kind={stem_combination:"天干五合",six_combination:"地支六合",directional_frame:"三會",trine:"三合",half_trine:"半合"};
const state={transformed:"符合合化條件",bound:"合絆",combined:"合而未化",blocked:"不成立",released:"解合",pending:"待核司令",contested:"爭合或牽制"};
const codes={adjacent:"位置相接",separated:"位置相隔",day_master:"日主參與",half_frame:"半局",superseded:"讓位於較高次序會合",higher_contested:"較高次序會合未定",rival:"鄰位爭合",distant_rival:"隔位另見同類",struck:"鄰位沖剋",striker_engaged:"沖剋者另被合",side_clash:"局中有沖",distant_clash:"隔位相沖",interference:"有根鄰干克制",season_met:"月令本氣同向",season_unmet:"月令本氣不同",command_opposes:"司令克化神",command_unknown:"司令未明",month_clashed:"月令逢沖",month_drawn:"月令被牽引",retained_root:"合干仍有根",opposition:"局中有克化神者",echo:"合外有呼應",no_echo:"合外無呼應",exposed:"化神透干",unexposed:"化神未透"};
const where={year:"年",month:"月",day:"日",hour:"時",decade:"大運",annual:"流年"};
const place=p=>p?where[p.split(".")[0]]+(p.endsWith(".stem")?"干":"支"):"缺位";
const trad=s=>s.replaceAll("杀","殺").replaceAll("财","財").replaceAll("伤","傷").replaceAll("阳","陽").replaceAll("禄","祿");
const row=(title,sub,right)=>'<div class="row"><div><b>'+title+'</b><small>'+sub+'</small></div><em>'+right+'</em></div>';
const button=(p,i,active,label)=>'<button data-i="'+i+'" aria-pressed="'+active+'"><small>'+label+'</small><b>'+p.pillar[0]+'</b></button>';
let active,di=0,yi=null,tab="relief";
const schoolLabel={insufficient:"證據不足",agreement:"有共同取向",partial:"部分交集",divergent:"取向分歧"};
const escapeText=s=>s.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
function showRuling(ruling){
 const sections=[["逐法裁決",ruling.assessments.map(a=>a.reason)],["依據",ruling.evidence],
   ["反證",ruling.counter.filter(x=>x!==ruling.engine.note)],["翻案條件",ruling.conditions]];
 const content=sections.filter(([,items])=>items.length).map(([title,items])=>
   '<b>'+title+'</b><ul>'+items.map(x=>'<li>'+escapeText(x)+'</li>').join("")+'</ul>').join("");
 el("arbitration").innerHTML='<h3>分歧裁決</h3><strong>'+escapeText(ruling.summary)+'</strong><p>'+
   escapeText(ruling.engine.note)+'</p><details><summary>查看裁決依據與翻案條件</summary>'+content+'</details>';
}
function showSchools(result){
 const methods=Object.fromEntries(result.methods.map(m=>[m.id,m.name]));
 el("schoolCount").textContent=schoolLabel[result.status]+" · "+result.compared.length+" 法提出方向";
 el("schoolSummary").textContent=result.summary;
 el("methods").innerHTML=result.methods.map(m=>{
   const choice=m.candidates.map(elem).join("、")||(m.status==="withheld"?"暫緩":"無偏向");
   const rows=[["此法所忌",m.avoid.map(elem)],["依據",m.evidence],["成立條件",m.conditions],["反證",m.counter]];
   return '<details><summary><b>'+escapeText(m.name)+'</b>　'+choice+'<small>'+escapeText(m.summary)+'</small></summary>'+
     rows.filter(([,items])=>items.length).map(([title,items])=>'<h3>'+title+'</h3><ul>'+
       items.map(x=>'<li>'+escapeText(x)+'</li>').join("")+'</ul>').join("")+'</details>';
 }).join("");
 const overlaps=result.overlaps.map(x=>methods[x.left]+"與"+methods[x.right]+"同取"+x.elements.map(elem).join("、"));
 el("conflicts").innerHTML=overlaps.map(s=>'<p>'+escapeText(s)+'</p>').join("")+
   result.conflicts.map(x=>'<p class="clash">'+escapeText(x.reason)+'</p>').join("");
}
function showChart(chart){active=chart;[di,yi]=chart.default;showSchools(chart.schools);showRuling(chart.arbitration);render()}
function changeCase(i){showChart(DATA.cases[i])}
function render(){
 const c=active, d=c.cycles[di], r=yi===null?d:d.years[yi];
 el("strength").textContent=c.pillars[2][0][0]+elem(c.pillars[2][2])+"日主 · "+strength[c.strength];
 el("pillars").innerHTML=[...c.pillars,d.pillar,yi===null?null:r.pillar].map((p,i)=>{
   const title=["年柱","月柱","日柱","時柱","大運","流年"][i];
   return '<div class="pillar '+(i>3?'period':'')+'"><small>'+title+'</small>'+
     (p?'<small>'+trad(p[1])+'</small>'+[0,1].map(k=>'<span class="glyph" style="color:var(--'+p[k+2]+')">'+p[0][k]+'</span>').join('')+'<small>'+p[4]+'</small>':'<small>未選</small><span class="glyph">–</span>')+'</div>'
 }).join("");
 el("status").textContent=labels[r.status];
 el("reading").innerHTML='<div class="reading"><div>原局<strong>'+elem(c.primary)+'</strong><small>'+tier[c.tier]+'</small></div><div>本期<strong>'+elem(r.primary)+'</strong><small>'+(yi===null?"整步大運":r.year+" 流年")+'</small></div></div>';
 el("reason").textContent=r.adverse.includes(c.primary)?elem(c.primary)+"會繼續生助已偏重的印星，暫時撤回原方向，另查財星能否制印。":why[r.status];
 el("range").textContent=r.start+" 至 "+r.end+"（不含末日）";
 const dynamic=r.dynamic;
 el("periodRange").textContent=el("range").textContent;
 el("periodSummary").textContent=dynamic.summary;
 el("periodMethods").innerHTML=dynamic.methods.map(([name,summary])=>
   row(escapeText(name),escapeText(summary),"")).join("")+
   [["變化",dynamic.changes],["反證",dynamic.counter],["翻案條件",dynamic.conditions]]
   .filter(([,items])=>items.length).map(([title,items])=>row(title,items.map(escapeText).join("　"),"")).join("");
 el("cycles").innerHTML=c.cycles.map((p,i)=>button(p,i,di===i,p.start.slice(0,4)+" 起")).join("");
 el("years").innerHTML=d.years.map((p,i)=>button(p,i,yi===i,p.year)).join("");
 el("scope").textContent=d.pillar[0]+"大運"+(yi===null?"":" · "+r.pillar[0]+"流年");
 el("focus").textContent="所選歲運 · "+el("scope").textContent+"　"+r.start+" 至 "+r.end+"（不含末日）";
 document.querySelectorAll("[data-tab]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.tab===tab));
 let html="";
 if(r.status==="withheld"){
   html="<p>原局條件仍待覆核，暫緩判斷本期的制化與用神。</p>"
 }else if(tab==="relief"){
   html=row("原局格局",c.pattern?"取格仍須合看旺衰與調候。":"未選定單一普通格，保留分歧。",trad(c.pattern||"待核"));
   for(const [path,g,e,pos] of r.pressures)html+=row(acts[path],pos?"查核位置 · "+place(pos):"缺少必要位置，不能只因缺行就取用。",elem(e)+" · "+grade[g]);
   if(!r.pressures.length)html+=row("本期失衡","未達本法的集中門檻，仍須合看調候與格局。","不單取");
   for(const e of r.adverse)html+=row("反向助勢","此方向會生助已偏重的印星。",elem(e)+" · 暫緩")
 }else if(tab==="flow"){
   html=r.changes.map(([path,a,b,pos])=>row(path.map(elem).join(" → "),pos.map(place).join(" → "),grade[a]+" → "+grade[b])).join("")||"<p>本期二十條生路的等級與原局一致。</p>"
 }else{
   const lines=events=>events.map(([k,chars,s,e,reasons,pos])=>row(chars.join("、")+" · "+kind[k]+"向"+elem(e),pos.map(place).join("、")+" · "+reasons.map(x=>codes[x]).join("、"),state[s])).join("")||"<p>未見會合。</p>";
   html="<h3>加入歲運後</h3>"+lines(r.events)+"<h3>原局對照</h3>"+lines(c.events)
 }
 el("detail").innerHTML=html
}
el("sample").innerHTML=DATA.cases.map((c,i)=>'<option value="'+i+'">'+c.pillars.map(p=>p[0]).join(" ")+" · "+schoolLabel[c.schools.status]+'</option>').join("");
el("sample").onchange=e=>changeCase(Number(e.target.value));
el("version").textContent="v"+DATA.version;
el("key").innerHTML=Object.entries(names).map(([k,v])=>'<span style="color:var(--'+k+')"><i></i>'+v+'</span>').join("")+"<small>末列為藏干</small>";
for(const id of ["cycles","years"])el(id).onclick=e=>{
 const b=e.target.closest("button");if(!b)return;
 const i=Number(b.dataset.i);
 if(id==="cycles"){di=i;yi=null}else yi=yi===i?null:i;
 render();el(id).querySelectorAll("button")[i].focus({preventScroll:true})
};
document.querySelectorAll("[data-tab]").forEach(b=>b.onclick=()=>{tab=b.dataset.tab;render()});
changeCase(0);
