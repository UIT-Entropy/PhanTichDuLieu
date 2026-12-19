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

function drawRanking(rows) {
  const chart = el("market-chart");
  chart.replaceChildren();
  const max = Math.max(0.01, ...rows.map(row => row.high / row.total));
  for (const row of rows) {
    const container = text("li", "");
    const track = text("span", "");
    track.className = "track";
    const fill = text("span", "");
    fill.className = "fill";
    fill.style.width = (100 * (row.high / row.total) / max) + "%";
    track.append(fill);
    container.append(text("span", row.label), track, text("strong", percent(row.high / row.total)));
    chart.append(container);
  }
}

function comparisonBars(id, rows, format) {
  const target = el(id);
  target.replaceChildren();
  const largest = id === "owner-bars" ? 1 : Math.max(0, ...rows.map(row => row.value ?? 0));
  for (const row of rows) {
    const item = text("div", "");
    item.className = "compare-row";
    const label = text("span", row.label);
    label.append(text("small", number(row.size) + " game"));
    const track = text("div", "");
    const fill = text("i", "");
    fill.style.width = (largest ? 100 * row.value / largest : 0) + "%";
    track.append(fill);
    item.append(label, track, text("strong", format(row.value)));
    target.append(item);
  }
}

function render() {
  const start = Number(el("start").value);
  const end = Number(el("end").value);
  const genre = el("genre").value;
  const pricing = el("pricing").value;
  const params = new URLSearchParams({start, end, genre, pricing});
  for (const link of document.querySelectorAll(".app-inner nav a, .continue")) {
    const target = new URL(link.href);
    target.search = params.toString();
    link.href = target.href;
  }
  const filtered = games.filter(game =>
    game.year >= start && game.year <= end &&
    (genre === "" || game.genres.includes(Number(genre))) &&
    (pricing === "" || game.free === (pricing === "free"))
  );
  el("sample-scope").textContent = start + "–" + end + " · " + number(filtered.length) + " game";
  if (el("years")) renderOverview(filtered, start, end);
  if (el("prices")) renderPrices(filtered);
  if (el("market")) renderGenres(filtered);
  if (el("gems")) renderGems(filtered);
}

function renderOverview(filtered, start, end) {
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

function renderPrices(filtered) {
  const paid = filtered.filter(game => !game.free);
  const priceRows = tierNames.map((label, index) => {
    const group = paid.filter(game => game.tier === index);
    return {label, value: median(group.map(game => game.usd)), size: group.length};
  });
  const coopRows = ["Không có Co-op", "Có Co-op"].map((label, index) => {
    const group = filtered.filter(game => game.coop === index);
    return {label, value: highShare(group), size: group.length};
  });
  const [withoutCoop, withCoop] = coopRows;
  const gap = 100 * (withCoop.value - withoutCoop.value);
  const comparable = withCoop.size > 0 && withoutCoop.size > 0;
  el("coop-gap").textContent = comparable
    ? (gap > 0 ? "+" : "") + gap.toLocaleString("vi-VN", {maximumFractionDigits: 1}) + " điểm %"
    : "Thiếu nhóm đối chiếu";
  if (!comparable) {
    el("test-idea").textContent = "Mở rộng bộ lọc để có đủ hai nhóm Co-op.";
  } else if (gap > 0) {
    el("test-idea").textContent = "Thử cùng một màn solo và Co-op · So tỷ lệ người muốn chơi lại.";
  } else {
    el("test-idea").textContent = "Mẫu này chưa cho thấy lợi thế của Co-op · Thử bản solo trước.";
  }
  el("coop-base").textContent = "Có Co-op " + percent(withCoop.value) + " · Không Co-op " + percent(withoutCoop.value);
  el("price-reading").textContent = priceRows[0].size && priceRows[2].size
    ? "Trong mẫu trả phí, giá niêm yết trung vị của nhóm owners cao là " + price(priceRows[2].value) +
      ", so với " + price(priceRows[0].value) + " ở nhóm thấp."
    : "Chưa đủ game trả phí ở cả hai nhóm owners để đối chiếu giá.";
  comparisonBars("prices", priceRows, price);
  comparisonBars("coop", coopRows, percent);

}

function renderGenres(filtered) {
  const recent = filtered.filter(game => game.year >= marketStartYear);
  const market = steamData.genres.map((label, index) => {
    const sample = recent.filter(game => game.genres.includes(index));
    return {label, total: sample.length, high: sample.filter(game => game.tier === 2).length};
  }).filter(row => row.total >= minGenreGames).sort((a, b) => b.high / b.total - a.high / a.total);
  const leader = market[0];
  el("genre-rate").textContent = leader ? percent(leader.high / leader.total) : "—";
  el("genre-base").textContent = leader ? leader.label + " · " + leader.high + "/" + leader.total + " game" : "Chưa có thể loại đủ 100 game";
  el("genre-reference").textContent = recent.length
    ? "Mốc đối chiếu: " + percent(highShare(recent)) + " trong " + number(recent.length) +
      " game cùng giai đoạn và bộ lọc. Mỗi game chỉ được đếm một lần ở mốc này."
    : "Bộ lọc hiện tại không có game phát hành từ 2022.";
  drawRanking(market.slice(0, 5));
  el("genre-empty").hidden = market.length > 0;
  el("genre-lead").textContent = market.length
    ? market[0].label + " dẫn đầu trong mẫu đang chọn · " + market[0].high + "/" + market[0].total + " game đạt nhóm owners cao."
    : "Chưa có thể loại đủ 100 game trong giai đoạn đang chọn.";
  table("market", ["Thể loại", "Số game", "Owners cao", "Tỷ lệ"], market.map(row =>
    [row.label, number(row.total), number(row.high), percent(row.high / row.total)]
  ));

}

function drawGemChart(gems) {
  const chart = el("gem-chart");
  const rows = gems.slice(0, 5);
  chart.replaceChildren();
  if (!rows.length) {
    chart.append(text("p", "Không có ứng viên ở ngưỡng review đang chọn."));
    return;
  }
  for (const game of rows) {
    const item = text("div", "");
    item.className = "gem-row";
    const header = text("div", "");
    const link = text("a", game.name);
    link.href = "https://store.steampowered.com/app/" + Number(game.appid) + "/";
    header.append(link, text("strong", "+" + score(game.wilson_gap)));
    const track = text("div", "");
    track.className = "wilson-track";
    const interval = text("i", "");
    interval.style.left = 100 * game.peer_wilson + "%";
    interval.style.width = 100 * (game.wilson - game.peer_wilson) + "%";
    track.append(interval);
    track.title = "Mốc " + score(game.peer_wilson) + " · Game " + score(game.wilson);
    track.setAttribute("aria-label", track.title);
    item.append(header, track);
    chart.append(item);
  }
  const axis = text("div", "");
  axis.className = "wilson-axis";
  axis.append(text("span", "0"), text("span", "Điểm Wilson"), text("span", "1"));
  chart.append(axis);
}

function renderGems(filtered) {
  const ids = new Set(filtered.map(game => game.id));
  const gems = steamData.gems[el("min-reviews").value].filter(game => ids.has(game.appid));
  drawGemChart(gems);
  const at20 = steamData.gems["20"].filter(game => ids.has(game.appid)).length;
  const at50 = steamData.gems["50"].filter(game => ids.has(game.appid)).length;
  el("gem-range").textContent = number(at20) + " → " + number(at50);
  const top = gems[0];
  const example = el("gem-example");
  example.replaceChildren();
  if (top) {
    const link = text("a", top.name);
    link.href = "https://store.steampowered.com/app/" + Number(top.appid) + "/";
    example.append("Game đáng xem đầu tiên: ", link, " · " + number(top.total_reviews) +
      " review. Điểm Wilson " + score(top.wilson) + ", so với " + score(top.peer_wilson) + " của nhóm đối chiếu.");
  }
  el("gem-count").textContent = number(gems.length);
  table("gems", ["Tựa game", "Năm", "Review", "Wilson", "Mốc", "Chênh lệch"], gems.slice(0, 10).map(game =>
    [game.name, game.release_year, number(game.total_reviews), score(game.wilson),
      score(game.peer_wilson), score(game.wilson_gap)]
  ));
}

function showTests() {
  const welch = steamData.tests[0];
  const odds = steamData.adjusted_coop;
  el("anova").textContent = "Kiểm định trên mẫu đầy đủ, cố định khi lọc. Welch ANOVA: F = " +
    score(welch.statistic) + ", p " + (welch.p_value < 0.001 ? "< 0,001" : "= " + score(welch.p_value)) + ", n = " + number(welch.n) +
    " game trả phí. Odds ratio Co-op đã điều chỉnh = " + score(odds.odds_ratio) +
    ", khoảng tin cậy 95% [" + score(odds.ci_low) + " đến " + score(odds.ci_high) + "].";
}

function showClustering() {
  const best = steamData.silhouettes.reduce((a,b) => a.silhouette > b.silhouette ? a : b);
  el("cluster-heading").textContent = "K-Means · " + best.k + " cụm game · Silhouette " + score(best.silhouette);
  table("clusters", ["Cụm", "Số game", "Giá trung vị", "Co-op", "Multiplayer", "Số ngôn ngữ trung vị", "Owners cao"],
    steamData.clusters.map(row => [row.cluster, number(row.games), price(row.median_price),
      percent(row.coop_share), percent(row.multiplayer_share), number(row.median_languages), percent(row.high_share)]));
  el("sensitivity").textContent = "Số cụm khi dùng log(1 + số ngôn ngữ) · " + steamData.log_clusters.length;
  el("cluster-scores").textContent = "Silhouette trên mẫu 3.000 game · " +
    steamData.silhouettes.map(row => row.k + " cụm " + score(row.silhouette)).join(" / ");
}

function showModels() {
  showClustering();
  const bestK = steamData.knn.reduce((a,b) => a.validation_macro_f1 > b.validation_macro_f1 ? a : b);
  el("knn-note").textContent = "KNN · Chọn k = " + bestK.k + " theo F1-macro validation. " +
    steamData.knn.map(row => "k = " + row.k + " (" + score(row.validation_macro_f1) + ")").join(" · ");
  table("models", ["Mô hình", "F1-macro validation", "F1-macro test", "Accuracy", "Recall thấp", "Recall TB", "Recall cao"],
    steamData.models.map(row => [row.model, score(row.validation_macro_f1), score(row.test_macro_f1),
      percent(row.test_accuracy), percent(row.recall_low), percent(row.recall_medium), percent(row.recall_high)])
  );
  const ranked = steamData.cv;
  const studio = steamData.studio;
  const yearsCV = [2020, 2021, 2022, 2023];
  el("winner-test").textContent = ranked[0].model;
  el("score-test").textContent = score(ranked[0].mean_f1) + " · Độ lệch chuẩn " + score(ranked[0].sd);
  el("winner-val").textContent = ranked[1].model;
  el("score-val").textContent = score(ranked[1].mean_f1) + " · Độ lệch chuẩn " + score(ranked[1].sd);
  el("studio-test").textContent = score(studio.test_macro_f1) + " F1-macro";
  el("studio-recall").textContent = "Recall nhóm cao · " + percent(studio.recall_high);
  el("model-limit").textContent = studio.model + " học lại trên " + number(studio.train) +
    " game (2016–2023) · Test trên " + number(studio.test) + " game";
  table("cv-details", ["Mô hình", "F1 trung bình", "Độ lệch chuẩn", "F1 thấp nhất", "Recall cao TB"],
    ranked.map(m => [m.model, score(m.mean_f1), score(m.sd), score(m.worst_f1), percent(m.recall_high)]));
  for (const model of ranked) {
    const row = text("div", "");
    row.className = "f1-row";
    row.append(text("strong", model.model));
    const pair = text("div", "");
    pair.className = "f1-pair";
    for (const [label, field] of [["Trung bình","mean_f1"],["Thấp nhất","worst_f1"]]) {
      const bar = text("div", "");
      bar.style.width = (100 * model[field]) + "%";
      bar.append(text("span", score(model[field])));
      bar.setAttribute("aria-label", label + " " + score(model[field]));
      pair.append(bar);
    }
    row.append(pair);
    el("f1-chart").append(row);
  }
  const matrix = ranked.map(model => yearsCV.map(year =>
    steamData.folds.find(f => f.model === model.model && f.year === year).macro_f1
  ));
  table("recall-grid", ["Mô hình", ...yearsCV], matrix.map((values, i) =>
    [ranked[i].model, ...values.map(value => score(value))]
  ));
  const rows = el("recall-grid").querySelectorAll("tbody tr");
  yearsCV.forEach((year, column) => {
    const best = Math.max(...matrix.map(row => row[column]));
    matrix.forEach((row, i) => {
      const cell = rows[i].cells[column + 1];
      cell.style.backgroundColor = "rgba(83,111,224," + Math.max(0, (row[column] - 0.4) * 2.8) + ")";
      if (row[column] === best) cell.style.fontWeight = "bold";
    });
  });
}

function setupFilters() {
  for (const id of ["start", "end"]) {
    for (const year of years) {
      const isDefault = year === (id === "start" ? firstYear : lastYear);
      const option = new Option(year, year, isDefault, isDefault);
      el(id).add(option);
    }
  }
  steamData.genres.forEach((genre, index) => el("genre").add(new Option(genre, index)));

  el("year-mode")?.addEventListener("change", render);
  el("filters").addEventListener("change", event => {
    if (Number(el("start").value) > Number(el("end").value)) {
      if (event.target.id === "start") el("end").value = el("start").value;
      else el("start").value = el("end").value;
    }
    render();
  });
  el("filters").addEventListener("reset", event => {
    event.preventDefault();
    el("start").value = firstYear;
    el("end").value = lastYear;
    el("genre").value = "";
    el("pricing").value = "";
    if (el("min-reviews")) el("min-reviews").value = "20";
    if (el("year-mode")) el("year-mode").value = "count";
    render();
  });
  el("min-reviews")?.addEventListener("change", render);
  const search = new URLSearchParams(window.location.search);
  for (const id of ["start", "end", "genre", "pricing"]) {
    const value = search.get(id);
    if (value !== null && Array.from(el(id).options).some(option => option.value === value)) el(id).value = value;
  }
  if (Number(el("start").value) > Number(el("end").value)) el("start").value = el("end").value;
  render();
}

if (el("anova")) showTests();
if (el("models")) showModels();
if (el("filters")) setupFilters();
if (el("models")) {
  for (const link of document.querySelectorAll(".app-inner nav a")) {
    const target = new URL(link.href);
    target.search = location.search;
    link.href = target.href;
  }
}
if (el("overview")) {
  const previousSections = {"#findings-price":"price-coop.html", "#findings-genre":"genres.html",
    "#findings-gems":"hidden-gems.html", "#evaluation":"models.html"};
  if (previousSections[location.hash]) location.replace(previousSections[location.hash] + location.search);
}
