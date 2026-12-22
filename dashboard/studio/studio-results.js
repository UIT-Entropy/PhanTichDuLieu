function setCoopLabels(categories, enabled) {
  const withoutCoop = categories.filter(label => !/co-op/i.test(label));
  if (!enabled) return withoutCoop;
  if (categories.includes("Co-op")) return categories;
  return [...categories, "Co-op"];
}

const ownerRanges = [
  "Cận trên ≤ 20.000",
  "Các khoảng giữa",
  "Cận dưới ≥ 100.000",
];

function drawProbabilities(shownA, shownB) {
  const chart = el("probability-chart");
  chart.replaceChildren();
  for (const [index, tier] of tierNames.entries()) {
    const row = text("div", "");
    row.className = "probability-row";
    const heading = text("strong", tier);
    heading.append(text("small", ownerRanges[index]));
    const pair = text("div", "");
    for (const [label, values] of [["A", shownA], ["B", shownB]]) {
      const line = text("div", "");
      const track = text("div", "");
      const bar = text("i", "");
      bar.style.width = values[index] / 10 + "%";
      track.append(bar);
      line.append(text("span", label), track, text("b", percent(values[index] / 1000)));
      pair.append(line);
    }
    const delta = (shownB[index] - shownA[index]) / 10;
    const change = text("strong", (delta > 0 ? "+" : "") + number(delta));
    change.append(text("small", "điểm %"));
    row.append(heading, pair, change);
    chart.append(row);
  }
}

function compareConfigurations(first, second, labelA, labelB, mode) {
  const shownA = roundedShares(first);
  const shownB = roundedShares(second);
  drawProbabilities(shownA, shownB);
  const difference = index => (shownB[index] - shownA[index]) / 10;
  table("probabilities", ["Nhóm owners", "A", "B", "B − A"], tierNames.map((tier, index) => {
    const change = difference(index);
    const sign = change > 0 ? "+" : change < 0 ? "−" : "";
    return [tier + " · " + ownerRanges[index], percent(shownA[index] / 1000),
      percent(shownB[index] / 1000), sign + number(Math.abs(change)) + " đpt"];
  }));
  el("variant-a-label").textContent = "A · " + labelA;
  el("variant-b-label").textContent = "B · " + labelB;

  const highDifference = difference(2);
  const leading = highDifference > 0 ? "B" : "A";
  el("variant-recommendation-title").textContent = highDifference === 0
    ? "Hai phương án ngang nhau ở độ chính xác hiển thị"
    : "Phương án " + leading + " có tỷ lệ nhóm cao lớn hơn";
  el("variant-reason").textContent = "Chênh lệch nhóm cao " +
    number(Math.abs(highDifference)) + " điểm phần trăm. Đây là so sánh theo mô hình.";
  const action = mode === "coop"
    ? "Thử cùng một màn chơi ở hai chế độ. So tỷ lệ hoàn thành và tỷ lệ muốn chơi tiếp."
    : "Dùng cùng một demo, chia ngẫu nhiên người chơi giữa hai mức giá rồi so tỷ lệ chọn mua.";
  el("variant-recommendation").textContent = action;
}


function showReferences(comparables, draft) {
  const target = el("owner-references");
  target.replaceChildren();
  const coop = Number(draft.categories.includes("Co-op"));
  const multiplayer = Number(draft.categories.includes("Multi-player"));
  function differences(game) {
    return Number(game.coop !== coop) + Number(game.multiplayer !== multiplayer);
  }
  const usd = Math.expm1(draft.log_price);
  const priceGap = game => Math.abs(game.usd - usd);
  const reviewFocus = [
    "Đọc review để tìm vướng mắc trong các game gần với ý tưởng của bạn.",
    "Xem tính năng và nội dung nào khiến người chơi thấy đáng mua.",
    "Xem review nào nhắc đến lý do mua và lý do giới thiệu cho người khác.",
  ];
  for (const [tier, name] of tierNames.entries()) {
    const sample = comparables.filter(game => game.tier === tier);
    sample.sort((a, b) => differences(a) - differences(b) ||
      priceGap(a) - priceGap(b) || b.year - a.year || a.id - b.id);
    const group = text("section", "");
    group.className = "reference-group";
    group.append(text("h3", "Nhóm " + name.toLowerCase()));
    group.append(text("p", number(sample.length) + " game trong nhóm đối chiếu"));
    if (!sample.length) {
      group.append(text("p", "Chưa có game ở mức này trong bộ lọc."));
    } else {
      const list = text("ul", "");
      list.className = "reference-list";
      for (const game of sample.slice(0, 3)) {
        const item = text("li", "");
        const link = text("a", game.name);
        link.href = "https://store.steampowered.com/app/" + game.id + "/";
        item.append(link, text("p", number(game.ownersMin) + "–" + number(game.ownersMax) + " owners"));
        item.append(text("small", game.year + " · " + (game.free ? "Miễn phí" : price(game.usd)) +
          " · " + number(game.reviews) + " review"));
        const coopLabel = game.coop === null ? "Co-op chưa rõ" : game.coop ? "Có Co-op" : "Không Co-op";
        const multiLabel = game.multiplayer === null ? "Multiplayer chưa rõ" :
          game.multiplayer ? "Có Multiplayer" : "Không Multiplayer";
        item.append(text("small", coopLabel + " · " + multiLabel +
          (game.positiveRate === null ? "" : " · " + percent(game.positiveRate) + " tích cực")));
        list.append(item);
      }
      group.append(text("p", reviewFocus[tier]), list);
    }
    target.append(group);
  }
}


function showStudioAdvice(filtered, paid) {
  const withCoop = filtered.filter(game => game.coop === 1);
  const withoutCoop = filtered.filter(game => game.coop === 0);
  const highWith = withCoop.filter(game => game.tier === 2).length;
  const highWithout = withoutCoop.filter(game => game.tier === 2).length;
  const rateWith = highShare(withCoop);
  const rateWithout = highShare(withoutCoop);
  const featureEvidence = "Owners cao: " + number(highWith) + "/" + number(withCoop.length) +
    " game có Co-op (" + percent(rateWith) + "), so với " + number(highWithout) + "/" +
    number(withoutCoop.length) + " game không Co-op (" + percent(rateWithout) + ").";
  const featureAction = withCoop.length && withoutCoop.length
    ? "Đây là tỷ lệ quan sát. Để kiểm tra Co-op, thử cùng một màn ở hai chế độ rồi so tỷ lệ muốn chơi tiếp."
    : "Thiếu một nhóm để đối chiếu. Có thể mở rộng bộ lọc.";
  el("feature-evidence").textContent = filtered.length ? featureEvidence : "Không có game trong bộ lọc.";
  el("feature-action").textContent = filtered.length ? featureAction : "Đặt lại hoặc mở rộng bộ lọc.";

  const prices = paid.filter(game => game.tier === 2).map(game => game.usd).sort((a, b) => a - b);
  let priceEvidence = filtered.length
    ? "Có " + number(prices.length) + " game trả phí thuộc nhóm owners cao."
    : "Không có game trong bộ lọc.";
  let priceAction = "Mở rộng mẫu game trả phí để có mốc so sánh giá.";
  if (prices.length > 0) {
    const q1 = quartile(prices, 0.25);
    const q3 = quartile(prices, 0.75);
    priceEvidence = number(prices.length) + " game trả phí nhóm cao: trung vị " +
      price(median(prices)) + ", nửa giữa từ " + price(q1) + " đến " + price(q3) + ".";
    priceAction = q1 === q3
      ? "Dùng mức giá này làm mốc khảo sát. Hỏi người chơi mức sẵn lòng trả sau khi họ xem bản demo."
      : "Chọn hai mức giá trong khoảng này để khảo sát mức sẵn lòng trả sau khi người chơi xem bản demo.";
  } else if (filtered.length && !paid.length) {
    priceAction = "Nhóm đang xem toàn game miễn phí. Dùng playtest để đo người chơi có hoàn thành màn đầu và muốn quay lại không.";
  }
  el("price-evidence").textContent = priceEvidence;
  el("price-action").textContent = priceAction;

}

function quartile(sorted, fraction) {
  const position = (sorted.length - 1) * fraction;
  const lower = Math.floor(position);
  return sorted[lower] + (sorted[Math.ceil(position)] - sorted[lower]) * (position - lower);
}
