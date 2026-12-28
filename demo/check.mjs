// Offline DOM contract check against every generated period and evidence tab.
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const dir = new URL(process.env.BAZI_DEMO_URL || '../tmp/bazi-demo/dist/', import.meta.url);
const load = file => fs.readFileSync(new URL(file, dir), 'utf8');
const tabs = ['relief','flow','transform'].map(tab=>({dataset:{tab},setAttribute(){}}));
const html = load('index.html');
const elements = Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(m=>[m[1],{
  querySelectorAll:()=>Array.from({length:12},()=>({focus(){}}))
}]));
const document={getElementById:id=>elements[id],querySelectorAll:()=>tabs};
const context=vm.createContext({document});
vm.runInContext(load('cases.js')+'\n'+load('app.js'),context);
const cases=vm.runInContext('DATA.cases',context);
function pick(key,i){elements[key].onclick({target:{closest:()=>({dataset:{i}})}})}
assert.equal(new Set(cases.map(c=>c.schools.status)).size,4);
let n=0;
for(const [i,c] of cases.entries()){
  elements.sample.onchange({target:{value:i}});
  assert.equal(elements.schoolSummary.textContent,c.schools.summary);
  assert.ok(elements.arbitration.innerHTML.includes(c.conclusion.summary));
  assert.equal(c.primary,c.conclusion.primary);
  assert.ok(elements.arbitration.innerHTML.includes(c.arbitration.summary));
  assert.ok(elements.arbitration.innerHTML.includes(c.arbitration.engine.note));
  assert.equal(elements.methods.innerHTML.match(/<details>/g).length,4);
  for(const clash of c.schools.conflicts) assert.ok(elements.conflicts.innerHTML.includes(clash.reason));
  for(const [di,d] of c.cycles.entries()){
    pick('cycles',di);
    for(const [j,r] of [d,...d.years].entries()){
      if(j)pick('years',j-1);
      assert.ok(elements.range.textContent.includes(r.start));
      assert.equal(elements.periodSummary.textContent,r.comparison);
      assert.equal(elements.reason.textContent,r.conclusion.summary);
      assert.equal(r.primary,r.conclusion.primary);
      assert.ok(elements.periodMethods.innerHTML.includes(r.dynamic.summary));
      assert.equal(elements.periodRange.textContent,elements.range.textContent);
      for(const [name] of r.dynamic.methods)assert.ok(elements.periodMethods.innerHTML.includes(name));
      assert.ok(elements.pillars.innerHTML.includes(r.pillar[0][0]));
      for(const t of tabs){
        t.onclick();
        assert.ok(elements.detail.innerHTML.length);
        if (r.baseline_status==="withheld") assert.match(elements.detail.innerHTML,/暫緩/);
        assert.doesNotMatch(JSON.stringify(elements),/undefined|null|NaN/);
        n++;
      }
    }
    pick('years',d.years.length-1);
    assert.equal(vm.runInContext('yi',context),null);
  }
}
console.log(cases.length,'samples,',n,'render checks passed');

// Drive the form using a controllable worker, including a stale reply after clearing.
let worker, pagehide;
class Worker {
  constructor(url) { assert.equal(url,"worker.js"); worker=this; }
  postMessage(data) { this.data=data; }
  terminate() { this.stopped=true; }
  reply(data) { this.onmessage({data}); }
}
const fields={calendar:"solar",city:"",birthdate:"",birthtime:"",gender:"",fold:"",zone:"Asia/Taipei",sect:"2",longitude:""};
const setFields=values=>Object.entries(values).forEach(([key,value])=>{elements[key].value=value;});
elements.birth.reset=()=>setFields(fields);
elements.birth.addEventListener=()=>{};
elements.answers.replaceChildren=()=>{};
elements.source.focus=elements.fold.focus=()=>{};
elements.sample.add=elements.zone.add=()=>{};
Object.assign(context,{
  Worker,Option:class {constructor(text,value){Object.assign(this,{text,value});}},Event:class {},
  window:{addEventListener(key,fn){assert.equal(key,"pagehide");pagehide=fn;}}
});
for(const key of ["matches","ly","lm","ld"]){
  Object.assign(elements[key],{
    replaceChildren(...options){this.options=options; this.value="";},
    add(option){this.options.push(option);}
  });
}
elements.longitude.dispatchEvent=()=>elements.birth.oninput({target:{id:"longitude"}});
let requests=0;
context.fetch=async url=>{
  assert.equal(url,"cities.json");
  requests++;
  return {ok:true,json:async ()=>JSON.parse(load("cities.json"))};
};
vm.runInContext(load("intake.js")+"\n"+load("input.js"),context);
const data={birthdate:"2021-11-07",birthtime:"01:30",gender:"Female",zone:"America/New_York"};
const submit=()=>elements.birth.onsubmit({preventDefault(){}});
setFields(data);
submit();
assert.equal(worker.data.fold,null);
worker.reply({error:"ambiguous"});
assert.equal(elements.fold.required,true);
assert.equal(elements.repeat.hidden,false);
elements.fold.value="0";
submit();
assert.equal(worker.data.fold,0);
const custom={...cases[2],start:"2026-05-03",direction:"forward",dst:60};
worker.reply(custom);
assert.ok(worker.stopped);
assert.match(elements.source.textContent,/自行排盤.*順行.*夏令時間/);
assert.equal(elements.sample.value,"");
elements.birth.oninput({target:{id:"birthtime"}});
assert.equal(elements.fold.value,"");
assert.equal(elements.repeat.hidden,true);
assert.match(elements.source.textContent,/合成範例/);
submit();
elements.clear.onclick();
assert.ok(worker.stopped);
worker.reply(custom);
assert.equal(elements.birthdate.value,"");
assert.match(elements.source.textContent,/合成範例/);
setFields(data);
submit();
worker.reply(custom);
elements.sample.value="3";
elements.sample.onchange();
assert.equal(elements.birthtime.value,"");
assert.equal(vm.runInContext("active===DATA.cases[3]",context),true);
setFields(data);
submit();
worker.onerror();
assert.equal(elements.compute.disabled,false);
assert.match(elements.progress.textContent,/重試/);
pagehide();
assert.equal(elements.birthdate.value,"");
console.log("Form, repeated time, edit, clear, cancellation, sample and retry checks passed");

// Never interpret question text as HTML. Never retain a conversation across charts.
const node = () => ({children:[], append(...items){this.children.push(...items);},
  replaceChildren(){this.children=[];}});
document.createElement=node;
Object.assign(elements.answers,node());
function askChart(text){
  elements.question.value=text;
  elements.askForm.onsubmit({preventDefault(){}});
}
const raw="<b>2028 年呢？</b>";
askChart(raw);
assert.equal(worker.data.sample,2);
assert.deepEqual(Array.from(worker.data.history),[]);
worker.reply({question:raw,answer:"2028 年的條件",year:2028,headline:raw,notes:[],
  sections:[{title:"四法比較",conclusion:"測試",rows:["時段"],limits:["待核"],counter:[raw],evidence:["依據"]}]});
const body=elements.answers.children[0].children[1];
assert.equal(body.children[0].textContent,raw);
assert.equal(body.children.at(-1).children[0].textContent,"反證與分歧");
assert.equal(body.children.at(-1).children.at(-1).children[0].textContent,raw);
assert.equal(elements.answers.children[0].children[0].textContent,raw);
askChart("為什麼？");
assert.equal(worker.data.history[0].year,2028);
assert.ok(!("answer" in worker.data.history[0]));
elements.forget.onclick();
worker.reply({question:raw,answer:"stale"});
assert.equal(elements.answers.children.length,0);
setFields(data);
submit();
worker.reply(custom);
elements.prompts.onclick({target:{closest:()=>({id:"askPeriod"})}});
assert.equal(worker.data.date,data.birthdate);
assert.match(worker.data.question,/年流年/);
assert.ok(worker.data.question.includes(custom.cycles[custom.default[0]].years[custom.default[1]].start));
assert.ok(!("sample" in worker.data));
elements.clear.onclick();
assert.ok(worker.stopped);
askChart("用神");
assert.ok(!("date" in worker.data));
assert.equal(worker.data.history.length,0);
pagehide();
console.log("Chart question, follow-up, stale reply, sample and personal data isolation passed");

function edit(id,value){
  elements[id].value=value;
  elements.birth.oninput({target:{id}});
}
assert.equal(requests,0);
edit("city","Lon");
edit("city","London");
await new Promise(resolve=>setImmediate(resolve));
assert.equal(requests,1);
assert.equal(elements.matches.required,true);
assert.match(elements.matches.options[1].text,/Europe\/London/);
assert.match(elements.matches.options[2].text,/America\/Toronto/);
edit("matches","1");
assert.equal(elements.zone.value,"America/Toronto");
assert.equal(elements.longitude.value,"");
elements.useCity.onclick();
assert.ok(elements.longitude.value < 0);
edit("city","烏魯木齊");
assert.equal(elements.zone.value,"");
assert.equal(elements.longitude.value,"");
assert.match(elements.matches.options[1].text,/北京時間/);
assert.match(elements.matches.options[2].text,/新疆時間/);
edit("city","悉尼");
edit("matches","0");
assert.equal(elements.zone.value,"Australia/Sydney");
edit("zone","UTC");
assert.match(elements.placeNote.textContent,/已手動/);
edit("birthdate","1900-01-15");
edit("calendar","lunar");
assert.equal(elements.calendar.value,"solar");
assert.equal(elements.birthdate.value,"1900-01-15");
edit("birthdate","2023-03-22");
edit("calendar","lunar");
assert.equal(elements.ly.value,"2023");
assert.equal(elements.lm.value,"-2");
assert.equal(elements.ld.value,"1");
assert.equal(elements.ld.options.length,30);
assert.match(elements.converted.textContent,/2023-03-22/);
edit("lm","2");
assert.equal(elements.birthdate.value,"2023-02-20");
edit("ld","30");
edit("lm","-2");
assert.equal(elements.ld.value,"");
assert.equal(elements.birthdate.value,"");
edit("ld","1");
submit();
assert.deepEqual([...worker.data.lunar],[2023,2,1,true]);
assert.equal(worker.data.zone,"UTC");
assert.equal(worker.data.date,"2023-03-22");
assert.ok(!("city" in worker.data));
edit("ly","2024");
assert.ok(worker.stopped);
assert.equal(elements.lm.value,"");
assert.equal(elements.birthdate.value,"");
assert.equal(elements.lm.options.length,13);
elements.clear.onclick();
assert.equal(elements.matches.disabled,true);
assert.equal(elements.city.value,"");
assert.ok(elements.lunarFields.hidden && elements.useCity.hidden);
assert.equal(elements.converted.textContent,"");
console.log("City search, clock selection, lunar form and reset passed");
