// The width and the box of letters of a web font (DejaVu Sans) and of an emoji, and the colours at their edges, for test_letters.py.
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
  // A word drawn in black on white: its box, and a sum of its pixels.
  const words = {};
  for (const font of ["8px", "9.3px", "13.3333px", "17px", "24px", "italic 8px", "italic 13px", "italic 21.7px", "bold 9px", "bold 16px", "bold italic 11px"]) {
    const o = document.createElement("canvas").getContext("2d", { alpha: false, willReadFrequently: true });
    o.fillStyle = "#fff";
    o.fillRect(0, 0, 300, 150);
    o.fillStyle = "#000";
    o.font = `${font} Letters`;
    o.fillText("Hagjx01&\u00c5", 10, 60);
    const m = o.measureText("Hagjx01&\u00c5");
    const sum = o.getImageData(0, 0, 300, 150).data.reduce((h, value) => Math.imul(h ^ value, 16777619) >>> 0, 2166136261);
    words[font] = [m.width, m.actualBoundingBoxLeft, m.actualBoundingBoxRight, m.actualBoundingBoxAscent, m.actualBoundingBoxDescent, sum.toString(16)];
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
  const emoji = {};
  for (const size of [12, 16, 17, 20, 23.5, 24, 26, 31.5, 48.5, 100.25, 300]) {
    c.font = `${size}px 'Apple Color Emoji'`;
    const m = c.measureText("\u{1F600}");
    emoji[size] = [m.width, m.actualBoundingBoxLeft, m.actualBoundingBoxRight, m.actualBoundingBoxAscent, m.actualBoundingBoxDescent,
      m.fontBoundingBoxAscent, m.fontBoundingBoxDescent];
  }
  const pictures = {};
  for (const size of [12, 16, 17, 20, 24, 26, 31.5, 40]) {
    pictures[size] = [10.25, 10.5].map((at) => {
      const o = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
      o.font = `${size}px 'Apple Color Emoji'`;
      o.fillText("\u{1F600}", at, 56);
      const { data } = o.getImageData(0, 0, 72, 72);
      const inked = [...Array(72 * 72).keys()].filter((i) => data[i * 4 + 3]);
      const columns = inked.map((i) => i % 72);
      return [Math.min(...columns), Math.floor(inked[0] / 72), Math.max(...columns), Math.floor(inked.at(-1) / 72)];
    });
  }
  return { boxes, words, emoji, pictures, coloured: { opaque: coloured(false), clear: coloured(true) } };
};
addEventListener("load", async () => fetch(`/result${location.search}`, { method: "POST", body: JSON.stringify(await read()) }));
