const tierColors = ["#b9c7ff", "#657ddd", "#303ea9"];

function drawYearChart(yearCounts, visibleYears) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 620 250");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Số game theo năm và nhóm owners");
  function shape(tag, attributes, label) {
    const node = document.createElementNS(ns, tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    if (label !== undefined) node.textContent = label;
    svg.append(node);
    return node;
  }
  const max = Math.max(1, ...yearCounts.map(counts => counts.reduce((a, b) => a + b, 0)));
  const share = el("year-mode").value === "share";
  const step = share ? 25 : Math.ceil(max / 4);
  for (let i = 0; i <= 4; i++) {
    const y = 213 - i * 46;
    shape("line", {x1: 52, x2: 612, y1: y, y2: y, stroke:"#dae1ed"});
    shape("text", {x: 44, y: y+4, "text-anchor": "end"}, number(step*i) + (share ? "%" : ""));
  }
  for (const [index, counts] of yearCounts.entries()) {
    const total = counts.reduce((sum, count) => sum + count, 0);
    let top = 213;
    const stepX = 550 / visibleYears.length;
    const x = 52 + (index + 0.5) * stepX - 15;
    for (const [tier, count] of counts.entries()) {
      const value = share && total ? 100 * count / total : count;
      const height = value / (step*4) * 184;
      top -= height;
      const bar = shape("rect", {x, y:top, width:30, height, fill:tierColors[tier]});
      const label = document.createElementNS(ns,"title");
      label.textContent = visibleYears[index] + " · " + tierNames[tier] + ": " + number(count);
      bar.append(label);
    }
    shape("text", {x:x+15, y:235, "text-anchor":"middle"}, visibleYears[index]);
  }
  el("years").replaceChildren(svg);
}

function drawOwnerMix(counts, total) {
  const rows = tierNames.map((label, index) => ({
    label, value: total ? counts[index] / total : null, size: counts[index]
  }));
  comparisonBars("owner-bars", rows, percent);
}

function renderOverview(filtered, start, end) {
  renderMarket(filtered, start, end);
  const paid = filtered.filter(game => !game.free);

  el("high").textContent = percent(highShare(filtered));
  el("high-base").textContent = number(filtered.filter(game => game.tier === 2).length) + " / " + number(filtered.length) + " game";
  el("price").textContent = price(median(paid.map(game => game.usd)));
  el("reviews").textContent = number(median(filtered.map(game => game.reviews)));
  const visibleYears = years.filter(year => year >= start && year <= end);
  const yearCounts = visibleYears.map(year => tierNames.map((_, tier) =>
    filtered.filter(game => game.year === year && game.tier === tier).length
  ));
  drawYearChart(yearCounts, visibleYears);
  const totals = tierNames.map((_, tier) => filtered.filter(game => game.tier === tier).length);
  if (filtered.length === games.length) {
    const largest = Math.max(...totals);
    el("context-label").textContent = "Nhóm đông nhất";
    el("dominant").textContent = tierNames[totals.indexOf(largest)];
    el("dominant-count").textContent = number(largest) + " game · " + percent(largest / games.length);
  } else {
    const gap = 100 * (highShare(filtered) - highShare(games));
    el("context-label").textContent = "Chênh lệch so với toàn mẫu";
    el("dominant").textContent = filtered.length ? (gap > 0 ? "+" : "") + number(Math.round(gap * 10) / 10) + " điểm %" : "—";
    el("dominant-count").textContent = "Toàn mẫu · " + percent(highShare(games));
  }
  drawOwnerMix(totals, filtered.length);

}

setupFilters(renderOverview);
