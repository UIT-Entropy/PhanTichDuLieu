const dayNames = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật"];

function switchView(market) {
  el("market-view").hidden = !market;
  el("overview").hidden = market;
  el("market-tab").setAttribute("aria-pressed", market);
  el("owners-tab").setAttribute("aria-pressed", !market);
}
el("market-tab").onclick = () => switchView(true);
el("owners-tab").onclick = () => switchView(false);

function marketPlot(id, points, scatter, highShareBase) {
  const plot = el(id);
  const valid = points.filter(p => p.size);
  if (!valid.length) {
    plot.textContent = "Không có game phù hợp";
    return;
  }
  const max = Math.ceil(Math.max(...valid.map(p => p.rate)) * 20) / 20 || 0.05;
  const xMax = Math.max(1, Math.ceil(Math.log10(Math.max(...valid.map(p => p.size)))));
  const x = (value, limit) => 46 + 462 * value / limit;
  let svg = '<svg viewBox="0 0 560 176" role="img" aria-label="' + plot.previousElementSibling.textContent + '">';
  for (let i = 0; i <= 4; i++) {
    const y = 141 - 30 * i;
    svg += '<path d="M46 ' + y + 'h462" stroke="#dce2ed"/><text x="40" y="' + (y+4) + '" text-anchor="end">' + percent(max*i/4) + '</text>';
  }
  if (scatter) {
    for (let i = 0; i <= xMax; i++) {
      svg += '<text x="' + x(i,xMax) + '" y="158" text-anchor="middle">' + number(10**i) + '</text>';
    }
    svg += '<text x="276" text-anchor="middle" y="175">Số game (thang log)</text>';
  }
  const used = [];
  let previous;
  points.forEach((p,i) => {
    const px = scatter ? x(Math.log10(p.size || 1),xMax) : points.length === 1 ? 277 : x(i,points.length-1);
    if (!scatter) svg += '<text x="' + px + '" y="162" text-anchor="middle">' + p.name + '</text>';
    if (!p.size) { previous = null; return; }
    const py = 141 - 120*p.rate/max;
    if (!scatter && previous) svg += '<path stroke="#087979" stroke-width="2.4" d="M' + previous + 'L' + px + ' ' + py + '"/>';
    previous = px + ' ' + py;
    const label = scatter ? p.name.replace("Massively Multiplayer","MMO") : percent(p.rate);
    let tx = Math.max(68,Math.min(514,px));
    let ty = py-9;
    if (!scatter && px<65) tx=72;
    if (scatter) {
      // Xếp nhãn gần điểm nhất, chừa khoảng trống cho các nhãn bên cạnh.
      const slots = [];
      for (let y=14; y<145; y+=15) {
        for (const offset of [0,-48,48,-90,90]) {
          const x = Math.max(82,Math.min(515,px+offset));
          if (used.some(q => q.y===y && Math.abs(q.x-x)<72)) continue;
          const distance = Math.hypot(x-px,y-4-py);
          if (valid.some(q => Math.abs(x - (46 + 462*Math.log10(q.size)/xMax)) < 28 && Math.abs(y - 4 - (141 - 120*q.rate/max)) < 10)) continue;
          if (distance>9) slots.push({x,y,distance});
        }
      }
      const nearest = slots.sort((a,b)=>a.distance-b.distance)[0];
      tx = nearest ? nearest.x : px;
      ty = nearest ? nearest.y : 0;
      if (ty) {
        used.push({x:tx,y:ty});
        svg += '<path stroke="#aab4c9" d="M' + px + ' ' + py + 'L' + tx + ' ' + (ty-4) + '"/>';
      }
    }
    svg += '<g><title>' + p.name + ' · ' + number(p.size) + ' game · ' + percent(p.rate) + '</title>';
    svg += '<circle cx="' + px + '" cy="' + py + '" r="4.5" fill="' + (scatter && p.rate>highShareBase ? "#c05826" : "#326ea9") + '"/>';
    if (ty) svg += '<text class="point-label" x="' + tx + '" y="' + ty + '" text-anchor="middle">' + label + '</text>';
    svg += '</g>';
  });
  plot.innerHTML = svg + '</svg>';
}

function drawPeriods(sample, start, end) {
  const periods = [[2016,2019],[2020,2022],[2023,2025]];
  const panels = el("periods");
  panels.replaceChildren();
  let scale = 0;
  const bars = [];
  for (const [first,last] of periods) {
    const from = Math.max(start,first), to = Math.min(end,last);
    if (from>to) continue;
    const group = sample.filter(g => g.year>=from && g.year<=to);
    const base = highShare(group);
    const panel = text("section","");
    const title = from === to ? from : from + "–" + to;
    panel.append(text("b",title + " · " + percent(base) + " (" + number(group.length) + " game)"));
    dayNames.forEach((name,i) => {
      const days = group.filter(g => g.weekday===i);
      const row = text("div","");
      const track = text("div","");
      const bar = text("i","");
      let value = "—";
      if (days.length) {
        const gap = 100*(highShare(days)-base);
        scale = Math.max(scale,Math.abs(gap));
        bars.push({bar,gap});
        value = (gap>=0 ? "+" : "−") + Math.abs(gap).toFixed(1).replace(".",",");
        row.title = number(days.length) + " game · " + percent(highShare(days));
      }
      track.append(bar);
      row.append(text("span",name),track,text("span",value));
      panel.append(row);
    });
    panels.append(panel);
  }
  for (const {bar,gap} of bars) {
    const width = 50*Math.abs(gap)/(scale || 1);
    bar.style.width = width+"%";
    bar.style.left = (gap<0 ? 50-width : 50)+"%";
    if (gap>0) bar.className = "above";
  }
}

function renderMarket(sample,start,end) {
  const work = sample.filter(g=>g.weekday<5);
  const weekend = sample.filter(g=>g.weekday>=5);
  const daily = dayNames.map((name,i)=>({name,rate:highShare(sample.filter(g=>g.weekday===i))}));
  const best = daily.filter(d=>d.rate!==null).sort((a,b)=>b.rate-a.rate)[0];
  el("market-total").textContent = number(sample.length);
  el("market-high").textContent = percent(highShare(sample));
  el("working").textContent = percent(highShare(work));
  el("weekend").textContent = percent(highShare(weekend));
  const winners = daily.filter(d => d.rate === best?.rate);
  el("top-day").textContent = best ? (winners.length>1 ? winners.length+" ngày" : best.name)+" · "+percent(best.rate) : "—";
  el("top-day").title = winners.map(d=>d.name).join(", ");
  function point(name,rows) {
    return {name,size:rows.length,rate:highShare(rows)};
  }
  const trend = years.filter(y=>y>=start && y<=end).map(y=>point(y,sample.filter(g=>g.year===y)));
  const genres = steamData.genres.map((name,i)=>point(name,sample.filter(g=>g.genres.includes(i))));
  marketPlot("trend",trend,false);
  marketPlot("scatter",genres,true,highShare(sample));
  drawPeriods(sample,start,end);
}
