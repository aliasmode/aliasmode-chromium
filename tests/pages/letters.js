// The width and the box of letters of a web font (DejaVu Sans) and of an emoji, and the colours at their edges, for test_letters.py.
const sumOf = (pixels) => pixels.reduce((h, value) => Math.imul(h ^ value, 16777619) >>> 0, 2166136261).toString(16);
const boxOf = (m) => [m.width, m.actualBoundingBoxLeft, m.actualBoundingBoxRight, m.actualBoundingBoxAscent, m.actualBoundingBoxDescent];
const read = async () => {
  document.fonts.add(await new FontFace("Letters", "url(letters.ttf)").load());
  const c = document.createElement("canvas").getContext("2d");
  const boxes = {};
  for (const size of [13, 19, 26, 32]) {
    c.font = `${size}px Letters`;
    boxes[size] = [..."agbjxy01&\u00c5"].map((letter) => boxOf(c.measureText(letter)));
  }
  // A word drawn in black on white.
  const draw = (font, how, alpha = false) => {
    const o = document.createElement("canvas").getContext("2d", { alpha, willReadFrequently: true });
    o.fillStyle = "#fff";
    o.fillRect(0, 0, 300, 150);
    o.fillStyle = "#000";
    o.font = `${font} Letters`;
    o.textRendering = how === "thin" ? "geometricPrecision" : "auto";
    how === "outlined" ? o.strokeText("Hagjx01&\u00c5", 10, 60) : o.fillText("Hagjx01&\u00c5", 10, 60);
    return o;
  };
  // Its box, and a sum of its pixels.
  const words = {};
  for (const font of ["8px", "9.3px", "13.3333px", "17px", "24px", "italic 8px", "italic 13px", "italic 21.7px", "bold 9px", "bold 16px", "bold italic 11px"]) {
    const o = draw(font);
    words[font] = [...boxOf(o.measureText("Hagjx01&\u00c5")), sumOf(o.getImageData(0, 0, 300, 150).data)];
  }
  // How many pixels its ink would fill. macOS draws "thin" text thin only where
  // coloured edges are impossible: on a canvas that is not opaque.
  const ink = {};
  for (const font of ["13px", "13.3333px", "16px", "24px", "40px", "italic 24px", "bold 24px"]) {
    ink[font] = [["filled"], ["thin"], ["thin", true], ["outlined"]].map(([how, alpha]) =>
      draw(font, how, alpha).getImageData(0, 0, 300, 150).data.reduce((sum, value, i) => sum + (i % 4 ? 0 : 255 - value), 0) / 255);
  }
  // How high the "o" and the "X" of a font are, two bars with these names. In "Capitals" the "o" is higher than the "X", as
  // in fonts of capitals; at 650 it is lower, and the "X" ends between two whole units.
  for (const name of ["Bars", "Capitals", "Thousand"])
    document.fonts.add(await new FontFace(name, `url(${name.toLowerCase()}.ttf)`, { weight: "400 900" }).load());
  const heights = {};
  for (const font of ["Bars", "Capitals", "650 Capitals", "Thousand"]) for (const how of ["thin", "filled"]) {
    const [name, weight = 400] = font.split(" ").reverse();
    heights[`${font}, ${how}`] = Array.from({ length: 12 }, (_, i) => [..."oX"].map((letter) => {
      const o = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
      o.font = `${weight} ${i + 7}px ${name}`;
      o.textRendering = how === "thin" ? "geometricPrecision" : "auto";
      o.fillText(letter, 0, 30);
      return o.getImageData(Math.round(0.28 * (i + 7)), 0, 1, 30).data.reduce((sum, value, k) => sum + (k % 4 === 3 ? value : 0), 0) / 255;
    }));
  }
  // A variable font of 32 units at a weight between its two designs: the width and the ink of two letters.
  document.fonts.add(await new FontFace("Steps", "url(steps.ttf)", { weight: "400 900" }).load());
  const varied = [..."ab"].map((letter) => {
    const o = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    o.font = "550 32px Steps";
    o.fillText(letter, 10, 40);
    return [o.measureText(letter).width, o.getImageData(0, 0, 64, 64).data.reduce((sum, value, i) => sum + (i % 4 === 3 ? value : 0), 0) / 255];
  });
  c.font = "550 100px Capitals";
  const between = c.measureText("X").width;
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
    emoji[size] = [...boxOf(m), m.fontBoundingBoxAscent, m.fontBoundingBoxDescent];
  }
  // The box of what a text leaves on a canvas, how many pixels its ink fills, and a sum of its pixels.
  const trace = (font, text, at = 10) => {
    const o = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    o.font = font;
    o.fillText(text, at, 56);
    const { data } = o.getImageData(0, 0, 72, 72);
    const inked = [...Array(72 * 72).keys()].filter((i) => data[i * 4 + 3]);
    const columns = inked.map((i) => i % 72);
    const [left, top, right, bottom] = [Math.min(...columns), Math.floor(inked[0] / 72), Math.max(...columns), Math.floor(inked.at(-1) / 72)];
    const pixels = o.getImageData(left, top, right - left + 1, bottom - top + 1).data;
    return [left, top, right, bottom, pixels.reduce((sum, value, i) => sum + (i % 4 === 3 ? value : 0), 0) / 255, sumOf(pixels)];
  };
  const pictures = {};
  const digits = {};
  for (const size of [12, 16, 17, 20, 24, 26, 31.5, 40]) {
    const font = `${size}px 'Apple Color Emoji'`;
    pictures[size] = [10.25, 10.5].map((at) => trace(font, "\u{1F600}", at));
    digits[size] = trace(font, "0");
  }
  // The ink of letters of cubic curves whose parts run the wrong way: a ring with a dot, a sign above a letter, two boxes over
  // each other as crossing parts and as one in the other, a line that is no box, three rings, and a sign above 1024 and 1025 steps.
  document.fonts.add(await new FontFace("Turned", "url(turned.otf)").load());
  const turned = [..."ABCDFHIMN"].map((letter) => trace("16px Turned", letter)[4]);
  // A font of the page that has a picture and a digit too.
  document.fonts.add(await new FontFace("Pictures", "url(pictures.ttf)").load());
  const own = {};
  for (const size of [9, 12, 17, 26, 40]) {
    c.font = `${size}px Pictures`;
    own[size] = [...["\u{1F600}", "0"].map((text) => boxOf(c.measureText(text))), trace(c.font, "0").at(-1)];
  }
  // Sums of the pixels of two letters that are layers of flat colours, and of one whose curve points lie on its corners: small
  // letters, and the same as paths.
  document.fonts.add(await new FontFace("Layers", "url(layers.ttf)").load());
  const layers = {};
  for (const how of ["12px AB", "24px AB", "24px AB turned", "24px C", "33px C outlined", "300px BC"]) {
    const [size, text, way] = how.split(" ");
    const o = Object.assign(document.createElement("canvas"), { width: 600, height: 300 }).getContext("2d", { willReadFrequently: true });
    o.font = `${size} Layers`;
    o.rotate(way === "turned" ? 0.2 : 0);
    way === "outlined" ? o.strokeText(text, 60.25, 250) : o.fillText(text, 60.25, 250);
    layers[how] = sumOf(o.getImageData(0, 0, 600, 300).data);
  }
  // How high a line and its word are, and where the word is, when a font has a height that no system can round, and the same
  // for its depth and its gap.
  const huge = {};
  for (const how of ["2147483648%", "1000000000000%", "30000000000000000000%", "30000000000000000000% all"]) {
    const [size, all] = how.split(" ");
    const other = all ? size : "50%";
    const face = new FontFace(`Huge ${how}`, "url(layers.ttf)", { ascentOverride: size, descentOverride: other, lineGapOverride: other });
    document.fonts.add(await face.load());
    const line = document.body.appendChild(Object.assign(document.createElement("div"), { innerHTML: "<span>A</span>" }));
    line.style = `position: absolute; top: 0; font: 100px "Huge ${how}"`;
    huge[how] = [line.offsetHeight, line.firstChild.offsetHeight, line.firstChild.offsetTop];
  }
  return { boxes, words, ink, heights, varied, between, emoji, pictures, digits, turned, own, layers, huge, coloured: { opaque: coloured(false), clear: coloured(true) } };
};
addEventListener("load", async () => fetch(`/result${location.search}`, { method: "POST", body: JSON.stringify(await read()) }));
