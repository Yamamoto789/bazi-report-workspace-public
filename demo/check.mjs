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
