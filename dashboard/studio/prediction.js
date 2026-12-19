function updateVariantFields(form) {
  const free = el("draft-pricing").value === "free";
  const selector = el("draft-variant");
  for (const option of selector.options) {
    if (option.value !== "coop") option.disabled = free;
  }
  if (free) selector.value = "coop";
  const changePrice = selector.value === "price";
  const comboStudy = selector.value === "price-coop-study";
  const studyPrices = selector.value === "price-study" || comboStudy;
  el("draft-price").disabled = free;
  el("variant-price-field").hidden = !changePrice;
  el("draft-variant-price").disabled = !changePrice;
  el("draft-variant-price").setCustomValidity("");
  el("price-study-field").hidden = !studyPrices;
  el("draft-price-list").disabled = !studyPrices;
  el("draft-price-list").setCustomValidity("");
  el("compare-button").textContent = comboStudy ? "So sánh giá × Co-op"
    : studyPrices ? "So sánh các mức giá" : "So sánh phương án A và B";
  const hasCoop = form.elements.coop.checked;
  for (const option of el("draft-categories").options) {
    if (/co-op/i.test(option.value)) option.disabled = !hasCoop;
  }
  if (comboStudy) {
    el("variant-help").textContent = "Tính cả hai trạng thái Co-op ở từng giá. Cấu hình A dùng để tìm game tham khảo.";
  } else if (studyPrices) {
    el("variant-help").textContent = "Chỉ thay giá cho từng lần tính. Giá A dùng để xếp game tham khảo.";
  } else if (changePrice) {
    el("variant-help").textContent = "B dùng giá bên dưới và giữ các thông tin còn lại của A.";
  } else {
    el("variant-help").textContent = "B sẽ " + (hasCoop ? "tắt" : "bật") + " Co-op và giữ các thông tin còn lại của A.";
  }
}

function readDraft(input, genre, year, free, usd) {
  const categories = input.getAll("categories");
  if (input.has("coop")) categories.push("Co-op");
  if (input.has("multiplayer")) categories.push("Multi-player");

  return {
    log_price: Math.log1p(usd), release_year: year, is_free: Number(free),
    windows: Number(input.has("windows")), mac: Number(input.has("mac")), linux: Number(input.has("linux")),
    genres: [genre, ...input.getAll("genres")], categories, languages: input.getAll("languages"),
  };
}

function renderExperiment(input, draft, usd, model) {
  const mode = input.get("variant");
  const comboStudy = mode === "price-coop-study";
  const studyPrices = mode === "price-study" || comboStudy;
  if (studyPrices) {
    const prices = readStudyPrices(input.get("priceList"));
    if (!prices.length) {
      const field = el("draft-price-list");
      field.setCustomValidity("Nhập 2–12 mức giá khác nhau, từ 0,01 đến 10.000 USD. Ví dụ 9.99, 14.99, 19.99.");
      field.reportValidity();
      return false;
    }
    if (comboStudy) showPriceCoopStudy(prices, draft, model);
    else showPriceStudy(prices, draft, model);
  } else {
    const aHasCoop = input.has("coop");
    let variant;
    let labelA;
    let labelB;
    if (mode === "price") {
      const alternatePrice = Number(input.get("variantPrice"));
      if (alternatePrice === usd) {
        const field = el("draft-variant-price");
        field.setCustomValidity("Hãy nhập giá B khác giá A để so sánh.");
        field.reportValidity();
        return false;
      }
      variant = {...draft, log_price: Math.log1p(alternatePrice)};
      labelA = price(usd);
      labelB = price(alternatePrice);
    } else {
      const alternateCategories = setCoopLabels(draft.categories, !aHasCoop);
      variant = {...draft, categories: alternateCategories};
      labelA = aHasCoop ? "Có Co-op" : "Không Co-op";
      labelB = aHasCoop ? "Không Co-op" : "Có Co-op";
    }
    compareConfigurations(
      predictOwnerProbabilities(draft, model), predictOwnerProbabilities(variant, model),
      labelA, labelB, mode, aHasCoop,
    );
  }
  el("variant-output").hidden = studyPrices;
  el("price-study-output").hidden = mode !== "price-study";
  el("combo-study-summary").hidden = !comboStudy;
  el("combo-study-output").hidden = !comboStudy;
  return true;
}

function renderReferenceContext(input, draft, comparables, firstYear, lastYear) {
  const year = draft.release_year;
  const free = Boolean(draft.is_free);
  const genre = draft.genres[0];
  const genreId = Number(input.get("genre"));
  const idea = input.get("idea").trim();
  el("draft-idea").textContent = idea;
  el("draft-idea").hidden = !idea;
  showReferences(comparables, draft, lastYear);
  const ids = new Set(comparables.map(game => game.id));
  const gems = steamData.gems["20"].filter(game => ids.has(game.appid));
  showStudioAdvice(comparables, comparables.filter(game => !game.free), gems);
  el("draft-comparison").textContent = "Đối chiếu với " + number(comparables.length) + " game " + genre +
    " " + (free ? "miễn phí" : "trả phí") + " phát hành " + firstYear + "–" + lastYear + "." +
    (comparables.length ? " Trong nhóm này, " + percent(highShare(comparables)) + " game đã thuộc mức cao." : "");
  el("draft-year-note").textContent = year > years.at(-1)
    ? "Năm " + year + " nằm ngoài dữ liệu 2016–2025. Tỷ lệ là ước lượng tham khảo theo mô hình."
    : "";
  const metrics = steamData.studio;
  el("studio-caution").textContent = "Trên test, MLP nhận ra " +
    (100 * metrics.recall_medium).toFixed(1).replace(".", ",") + "% game nhóm trung bình và " +
    (100 * metrics.recall_high).toFixed(1).replace(".", ",") + "% game nhóm cao. Dùng kết quả để chọn phương án thử nghiệm.";
  el("draft-model-note").textContent = "MLP học trên 2016–2023. Xác suất được hiệu chỉnh bằng dự đoán ngoài mẫu 2020–2023. Nhãn phản ánh khoảng owners tại lần thu thập.";
  const query = new URLSearchParams({start:firstYear, end:lastYear, genre:genreId, pricing:input.get("pricing")});
  el("draft-market-link").href = "index.html?" + query;
}

function setupPrediction() {
  const form = el("prediction-form");
  const model = steamData.model;
  const result = el("draft-result");
  if (!model) {
    form.replaceChildren(text("p", "Chưa có mô hình. Chạy lại pipeline và lệnh xuất dashboard trong README."));
    return;
  }

  for (const [index, label] of steamData.genres.entries()) {
    const isDefault = label === "RPG";
    el("draft-genre").add(new Option(label, index, isDefault, isDefault));
  }
  for (const label of model.labels.genres) el("draft-genres").add(new Option(label, label));
  for (const label of model.labels.categories) {
    if (label !== "Co-op" && label !== "Multi-player") el("draft-categories").add(new Option(label, label));
  }
  for (const label of model.labels.languages) {
    const isDefault = label === "English";
    el("draft-languages").add(new Option(label, label, isDefault, isDefault));
  }

  updateVariantFields(form);
  form.addEventListener("input", () => {
    updateVariantFields(form);
    el("draft-empty").textContent = "Cấu hình đã thay đổi. Bấm so sánh để cập nhật kết quả.";
    result.hidden = true;
    el("draft-empty").hidden = false;
    el("assessment-details").hidden = true;
  });

  form.addEventListener("submit", event => {
    event.preventDefault();
    const input = new FormData(form);
    const year = Number(input.get("year"));
    const free = input.get("pricing") === "free";
    const usd = free ? 0 : Number(input.get("price"));
    const genreId = Number(input.get("genre"));
    const draft = readDraft(input, steamData.genres[genreId], year, free, usd);

    if (!renderExperiment(input, draft, usd, model)) return;

    const endYear = Math.min(year, years.at(-1));
    const startYear = Math.max(years[0], endYear - 3);
    const comparables = games.filter(game =>
      game.genres.includes(genreId) && game.year >= startYear && game.year <= endYear && game.free === free
    );
    renderReferenceContext(input, draft, comparables, startYear, endYear);
    el("draft-empty").hidden = true;
    el("assessment-details").hidden = false;
    result.hidden = false;
  });
  form.requestSubmit();
}

setupPrediction();
