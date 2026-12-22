// Các hình lấy từ cùng dự đoán MLP. Hai biểu đồ validation giữ nguyên.
const segment = document.querySelector("#segment");

function showErrors() {
  const board = "figures/checks_" + segment.value + ".png";
  const panel = "figures/panels/errors_" + segment.value + ".png";
  const label = segment.selectedOptions[0].text.toLowerCase();
  document.querySelector(".board").href = board;
  document.querySelector(".board img").src = board;
  document.querySelector(".board img").alt = "Kiểm chứng mô hình và recall nhóm cao theo " + label;
  document.querySelector(".wide a").href = panel;
  document.querySelector(".wide img").src = panel;
  document.querySelector(".wide img").alt = "Recall nhóm cao theo " + label;
  document.querySelector(".full").href = board;
}

segment.addEventListener("change", showErrors);
showErrors();
