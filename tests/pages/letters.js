// The width and the box of letters of a web font (DejaVu Sans), and the colours at their edges, for test_letters.py.
const read = async () => {
  document.fonts.add(await new FontFace("Letters", "url(letters.ttf)").load());
  const c = document.createElement("canvas").getContext("2d");
  const boxes = {};
  for (const size of [13, 19, 26, 32]) {
    c.font = `${size}px Letters`;
    boxes[size] = [..."agbjxy01&\u00c5"].map((letter) => {
      const m = c.measureText(letter);
      return [m.width, m.actualBoundingBoxLeft, m.actualBoundingBoxRight, m.actualBoundingBoxAscent, m.actualBoundingBoxDescent];
    });
  }
  const coloured = (alpha) => {
    const o = document.createElement("canvas").getContext("2d", { alpha, willReadFrequently: true });
    o.fillStyle = "#fff";
    o.fillRect(0, 0, 300, 150);
    o.fillStyle = "#000";
    o.font = "16px Letters";
    o.fillText("Hagjx01", 4, 60);
    const { data } = o.getImageData(0, 0, 300, 150);
    let count = 0;
    for (let i = 0; i < data.length; i += 4) count += data[i] !== data[i + 1] || data[i] !== data[i + 2];
    return count;
  };
  return { boxes, coloured: { opaque: coloured(false), clear: coloured(true) } };
};
addEventListener("load", async () => fetch(`/result${location.search}`, { method: "POST", body: JSON.stringify(await read()) }));
