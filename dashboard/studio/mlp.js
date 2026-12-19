function encodeGame(draft, model) {
  const features = model.numeric_columns.map((column, index) =>
    Math.fround((draft[column] - model.mean[index]) / model.scale[index])
  );
  for (const [column, labels] of Object.entries(model.labels)) {
    for (const label of labels) features.push(Number(draft[column].includes(label)));
  }

  return features;
}

function predictOwnerProbabilities(draft, model) {
  let values = encodeGame(draft, model);
  for (const [index, layer] of model.layers.entries()) {
    values = layer.weights.map((weights, neuron) => {
      let activation = layer.bias[neuron];
      for (let input = 0; input < weights.length; input++) activation += weights[input] * values[input];
      return index === model.layers.length - 1 ? activation : Math.max(0, activation);
    });
  }
  const largest = Math.max(...values);
  const exp = values.map(value => Math.exp((value - largest) / model.temperature));
  const total = exp.reduce((sum, value) => sum + value, 0);
  return exp.map(value => value / total);
}

function roundedShares(probabilities) {
  const scaled = probabilities.map(value => value * 1000);
  const displayed = scaled.map(Math.floor);
  const order = [0, 1, 2].sort((a, b) => (scaled[b] - displayed[b]) - (scaled[a] - displayed[a]));
  const remaining = 1000 - displayed.reduce((a, b) => a + b, 0);
  for (const index of order.slice(0, remaining)) displayed[index]++;
  return displayed;
}
