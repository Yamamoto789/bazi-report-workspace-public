// Offline DOM contract check against every generated period and evidence tab.
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const dir = new URL('../tmp/bazi-demo/dist/', import.meta.url);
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
let n=0;
for(const [i,c] of cases.entries()){
  elements.sample.onchange({target:{value:i}});
  for(const [di,d] of c.cycles.entries()){
    pick('cycles',di);
    for(const [j,r] of [d,...d.years].entries()){
      if(j)pick('years',j-1);
      assert.ok(elements.range.textContent.includes(r.start));
      assert.ok(elements.pillars.innerHTML.includes(r.pillar[0][0]));
      for(const t of tabs){
        t.onclick();
        assert.ok(elements.detail.innerHTML.length);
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
const fields={birthdate:"",birthtime:"",gender:"",fold:"",zone:"Asia/Taipei",sect:"2",longitude:""};
const setFields=values=>Object.entries(values).forEach(([key,value])=>{elements[key].value=value;});
elements.birth.reset=()=>setFields(fields);
elements.birth.addEventListener=()=>{};
elements.source.focus=elements.fold.focus=()=>{};
elements.sample.add=elements.zone.add=()=>{};
Object.assign(context,{
  Worker,Option:class {},
  window:{addEventListener(key,fn){assert.equal(key,"pagehide");pagehide=fn;}}
});
vm.runInContext(load("input.js"),context);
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
