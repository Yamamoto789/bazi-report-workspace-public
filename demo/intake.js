"use strict";
// No geocoding requests. The lookup keys and ranking match birthplace.search.
function findCities(cities, text) {
  const key = text.toLowerCase().normalize("NFKD").replace(/[^\p{L}\p{N}]|省/gu, "");
  if (!key) return [];
  const groups = [[], [], []];
  for (const place of cities) {
    const names = place[3];
    if (!names.includes(key)) continue;
    const rank = names.includes("|"+key+"|") ? 0 : names.includes("|"+key) ? 1 : 2;
    if (groups[rank].length < 20) groups[rank].push(place);
  }
  return groups.flat().slice(0,20);
}

function setupIntake() {
  const city = el("city"), matches = el("matches"), zone = el("zone"), use = el("useCity");
  const note = el("placeNote"), longitude = el("longitude");
  let results = [], selected = null;
  let cities, loading = false;
  async function loadCities() {
    if (loading) return;
    loading = true;
    try {
      const response = await fetch("cities.json");
      if (!response.ok) throw Error();
      cities = await response.json();
      if (city.value.trim() && !matches.value) search();
    } catch {
      if (city.value.trim() && !matches.value) {
        note.textContent = "未能載入城市資料。請手動選時區，或重新輸入城市以重試。";
      }
    } finally {
      loading = false;
    }
  }
  function search() {
    if (selected) {
      zone.value = "";
      longitude.value = "";
    }
    use.hidden = true;
    use.textContent = "";
    selected = null;
    results = cities ? findCities(cities, city.value) : [];
    const pending = Boolean(city.value.trim());
    matches.replaceChildren(new Option(pending ? "請確認地點" : "先輸入城市名稱", ""));
    for (const [i, [name,tz]] of results.entries()) matches.add(new Option(name+" · "+tz, String(i)));
    if (pending) matches.add(new Option("略過搜尋，手動選時區", "manual"));
    matches.disabled = !pending;
    matches.required = pending;
    if (pending && !cities) {
      note.textContent = "正在載入本站城市資料，搜尋字詞不會上傳…";
      loadCities();
      return;
    }
    note.textContent = !pending ? "預設依裝置推測時區。請核對出生地當時使用的鐘面時間。" :
      results.length ? "選擇相符的城市和行政區。選定後仍可修改時區。" :
      "找不到地點，請試其他名稱，或選擇手動設定時區。";
  }
  function choose() {
    if (matches.value === "" || matches.value === "manual") {
      if (selected || matches.value === "manual") zone.value = "";
      selected = null;
      longitude.value = "";
      use.hidden = true;
      note.textContent = "請自行選擇出生地時區。";
      return;
    }
    selected = results[Number(matches.value)];
    zone.value = selected[1];
    longitude.value = "";
    note.textContent = "已帶入 "+zone.value+"。預設按當地鐘面時間排盤。";
    use.textContent = "用城市經度 "+selected[2]+"° 啟用近似真太陽時";
    use.hidden = false;
  }
  use.onclick = () => {
    if (!selected) return;
    longitude.value = selected[2];
    el("advanced").open = true;
    longitude.dispatchEvent(new Event("input", {bubbles:true}));
  };

  const calendar = el("calendar"), date = el("birthdate");
  const year = el("ly"), month = el("lm"), day = el("ld");
  const dayMs = 86400000;
  function options(select, rows, value) {
    select.replaceChildren(new Option("請選擇", ""));
    for (const [v,label] of rows) select.add(new Option(label,String(v)));
    select.value = rows.some(([v])=>String(v) === String(value)) ? String(value) : "";
    select.disabled = !rows.length;
  }
  const years = Object.keys(DATA.lunar).reverse().filter(y => Number(y) <= new Date().getUTCFullYear());
  const monthNames = "正 二 三 四 五 六 七 八 九 十 十一 十二".split(" ");
  const dayNames = "初一 初二 初三 初四 初五 初六 初七 初八 初九 初十 十一 十二 十三 十四 十五 十六 十七 十八 十九 二十 廿一 廿二 廿三 廿四 廿五 廿六 廿七 廿八 廿九 三十".split(" ");
  function updateDate(trigger) {
    const lunar = calendar.value === "lunar";
    el("solarField").hidden = date.disabled = lunar;
    el("lunarFields").hidden = !lunar;
    for (const field of [year,month,day]) field.required = lunar;
    el("converted").textContent = "";
    if (!lunar) {
      for (const field of [year,month,day]) field.disabled = true;
      return;
    }
    let y = year.value, m = Number(month.value), d = Number(day.value);
    if (trigger === "calendar") {
      y = m = d = "";
      // Compare dates in UTC only as day numbers, never shift the recorded birthday.
      const t = Date.parse(date.value);
      for (const key of years) {
        const entry = DATA.lunar[key].find(([,n,start])=> t >= Date.parse(start) && t < Date.parse(start)+n*dayMs);
        if (entry) {
          y = key; m = entry[0]; d = (t-Date.parse(entry[2]))/dayMs + 1;
          break;
        }
      }
      if (date.value && !y) {
        calendar.value = "solar";
        updateDate("calendar");
        el("converted").textContent = "此日期超出農曆輸入範圍，已保留原公曆日期。";
        return;
      }
      options(year,years.map(k=>[k,k]),y);
    }
    const months = DATA.lunar[y] || [];
    if (trigger !== "ld") {
      options(month,months.map(([v])=>[v,(v<0?"閏":"")+monthNames[Math.abs(v)-1]+"月"]),m);
    }
    const entry = months.find(([v])=> v === Number(month.value));
    if (trigger !== "ld") {
      options(day,dayNames.slice(0,entry ? entry[1] : 0).map((s,i)=>[i+1,s]),d);
    }
    if (entry && day.value) {
      date.value = new Date(Date.parse(entry[2])+(Number(day.value)-1)*dayMs).toISOString().slice(0,10);
      el("converted").textContent = "對應公曆 "+date.value+" · 出生時間仍按當地鐘面填寫";
    } else {
      date.value = "";
      el("converted").textContent = "請按順序選擇農曆年月日，閏月會列在對應月份之後。";
    }
  }
  return {
    reset() {
      selected = null;
      search();
      for (const field of [year,month,day]) field.replaceChildren();
      updateDate("calendar");
    },
    change(id) {
      if (id === "city") search();
      if (id === "matches") choose();
      if (selected && ["zone","longitude"].includes(id)) {
        note.textContent = (zone.value === selected[1] ? "城市時區 " : "已手動修改時區，城市建議為 ")+
          selected[1]+(longitude.value === "" ? " · 當地鐘面時間" : " · 已填入經度，將採用近似真太陽時");
      }
      if (["calendar","ly","lm","ld"].includes(id)) updateDate(id);
    },
    birthDate() {
      const result = {date:date.value};
      if (calendar.value === "lunar") result.lunar = [Number(year.value), Math.abs(Number(month.value)),
        Number(day.value), Number(month.value)<0];
      return result;
    }
  };
}
