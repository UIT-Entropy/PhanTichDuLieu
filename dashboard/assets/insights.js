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

function renderInsights(filtered) {
  renderPrices(filtered);
  renderGenres(filtered);
  renderGems(filtered);
}

showTests();
setupFilters(renderInsights);
