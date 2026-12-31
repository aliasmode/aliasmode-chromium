// Reads what a page can see about the machine, from the window, two iframes
// and three kinds of worker, and posts it all to the test server.
"use strict";

const params = new URLSearchParams(location.search);
const token = params.get("token");
const crossOrigin = params.get("cross");
self.contextName = "window";

function fromFrame(src) {
  return new Promise((resolve) => {
    const frame = document.createElement("iframe");
    const listener = (event) => {
      if (event.source !== frame.contentWindow) return;
      window.removeEventListener("message", listener);
      resolve(event.data);
    };
    window.addEventListener("message", listener);
    frame.style.width = "320px";
    frame.style.height = "200px";
    frame.src = src;
    document.body.appendChild(frame);
  });
}

function fromWorker() {
  return new Promise((resolve) => {
    const worker = new Worker("worker.js");
    worker.onmessage = (event) => resolve(event.data);
    worker.onerror = (event) => resolve({ error: String(event.message) });
  });
}

function fromSharedWorker() {
  return new Promise((resolve) => {
    const worker = new SharedWorker(`shared-worker.js?token=${token}`);
    worker.port.onmessage = (event) => resolve(event.data);
    worker.onerror = (event) => resolve({ error: String(event.message) });
    worker.port.start();
  });
}

async function fromServiceWorker() {
  const registration = await navigator.serviceWorker.register(`sw.js?token=${token}`);
  const worker = registration.installing || registration.waiting || registration.active;
  if (worker.state !== "activated") {
    await new Promise((resolve) => worker.addEventListener("statechange", () => worker.state === "activated" && resolve()));
  }
  return new Promise((resolve) => {
    const channel = new MessageChannel();
    channel.port1.onmessage = (event) => resolve(event.data);
    registration.active.postMessage("collect", [channel.port2]);
  });
}

async function sha256(buffer) {
  const digest = await crypto.subtle.digest("SHA-256", buffer);
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

async function canvasHash() {
  const canvas = document.createElement("canvas");
  canvas.width = 280;
  canvas.height = 60;
  const context = canvas.getContext("2d");
  context.fillStyle = "#f60";
  context.fillRect(10, 5, 120, 40);
  context.fillStyle = "#069";
  context.font = "16px Arial";
  context.fillText("Apostate, 0123456789", 4, 30);
  context.strokeStyle = "rgba(102, 204, 0, 0.7)";
  context.beginPath();
  context.arc(200, 30, 20, 0, Math.PI * 2);
  context.stroke();
  return sha256(context.getImageData(0, 0, canvas.width, canvas.height).data.buffer);
}

// The fingerprint checker's palette probe: draw a path and text, write a
// palette with putImageData and read it back. Returns the bytes that changed.
function canvasPalette() {
  const canvas = document.createElement("canvas");
  canvas.width = 128;
  canvas.height = 128;
  const context = canvas.getContext("2d");
  context.beginPath();
  context.arc(100, 100, 20, 0, 6.28);
  context.fillStyle = "#123";
  context.fill();
  context.font = "14px Arial";
  context.fillText("arm", 2, 120);
  const image = new ImageData(64, 64);
  for (let i = 0; i < 4096; i++) {
    image.data[i * 4] = (i * 37 + 11) & 255;
    image.data[i * 4 + 1] = (i * 91 + 53) & 255;
    image.data[i * 4 + 2] = (i * 17 + 29) & 255;
    image.data[i * 4 + 3] = 255;
  }
  context.putImageData(image, 10, 10);
  const back = context.getImageData(10, 10, 64, 64).data;
  let changed = 0;
  for (let i = 0; i < back.length; i++) if (back[i] !== image.data[i]) changed++;
  return changed;
}

// What stealthpilot.app's checker read to name the browser (0184, 0186,
// 0187, 0188), and one drawing at two places and a full circle from two start
// angles and a gradient from both ends (0185). Stock Chrome gives: 0 bytes different between
// the two places, the two circles and the two gradients, 0 bytes changed by an encoded round trip,
// 0 pixels changed in flat WebGL blocks, every pixel of the viewport drawn, the
// same shader result through every read path, every operation accepted up to a reported limit, and the
// platform's own line ending.
async function readbackChecks() {
  const out = {};
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 64;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  context.beginPath();
  context.arc(32, 32, 20, 0, 6.28);
  context.fill();
  const image = context.createImageData(64, 64);
  for (let i = 0; i < image.data.length; i += 4) {
    image.data[i] = (i * 7) & 255;
    image.data[i + 1] = (i * 13) & 255;
    image.data[i + 2] = (i * 29) & 255;
    image.data[i + 3] = 255;
  }
  context.putImageData(image, 0, 0);
  const decoded = await new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = canvas.toDataURL("image/png");
  });
  out.encodedRoundTrip = null;
  if (decoded) {
    const copy = document.createElement("canvas");
    copy.width = copy.height = 64;
    const copyContext = copy.getContext("2d", { willReadFrequently: true });
    copyContext.drawImage(decoded, 0, 0);
    const back = copyContext.getImageData(0, 0, 64, 64).data;
    let changed = 0;
    for (let i = 0; i < back.length; i++) if (back[i] !== image.data[i]) changed++;
    out.encodedRoundTrip = changed;
  }

  // One drawing at two places in a canvas: the variation is the same at both (0185). The two
  // places are a multiple of 8 pixels apart, the period of Skia's gradient dither.
  const twice = document.createElement("canvas");
  twice.width = 240;
  twice.height = 120;
  const twiceContext = twice.getContext("2d", { willReadFrequently: true });
  for (const dx of [0, 120]) {
    twiceContext.fillStyle = "#1f6feb";
    twiceContext.beginPath();
    twiceContext.arc(dx + 40, 40, 30, 0, Math.PI * 2);
    twiceContext.fill();
    twiceContext.beginPath();
    twiceContext.moveTo(dx + 10, 110);
    twiceContext.bezierCurveTo(dx + 30, 70, dx + 70, 120, dx + 100, 80);
    twiceContext.quadraticCurveTo(dx + 110, 100, dx + 100, 110);
    twiceContext.fill();
    const linear = twiceContext.createLinearGradient(dx + 80, 5, dx + 110, 35);
    linear.addColorStop(0, "#f00");
    linear.addColorStop(1, "#00f");
    twiceContext.fillStyle = linear;
    twiceContext.fillRect(dx + 80, 5, 30, 30);
    const radial = twiceContext.createRadialGradient(dx + 95, 55, 2, dx + 95, 55, 14);
    radial.addColorStop(0, "#fff");
    radial.addColorStop(1, "#080");
    twiceContext.fillStyle = radial;
    twiceContext.fillRect(dx + 80, 40, 30, 30);
  }
  const first = twiceContext.getImageData(0, 0, 120, 120).data;
  const second = twiceContext.getImageData(120, 0, 120, 120).data;
  out.sameDrawingTwoPlaces = 0;
  for (let i = 0; i < first.length; i++) if (first[i] !== second[i]) out.sameDrawingTwoPlaces++;

  // A filled full circle from one arc() call is the same from any start angle (0185).
  const circle = (start) => {
    const c = document.createElement("canvas");
    c.width = c.height = 100;
    const x = c.getContext("2d", { willReadFrequently: true });
    x.beginPath();
    x.arc(50, 50, 40, start, start + Math.PI * 2);
    x.fill();
    return x.getImageData(0, 0, 100, 100).data;
  };
  const fromZero = circle(0);
  const fromOne = circle(1);
  out.fullCircleTwoStarts = 0;
  for (let i = 0; i < fromZero.length; i++) if (fromZero[i] !== fromOne[i]) out.fullCircleTwoStarts++;

  // A closed stroked full circle from one arc() call is also one image from any start angle,
  // and open stroked full circles keep uniform-radius symmetry across start angles (0185).
  const strokedCircle = (start, close) => {
    const c = document.createElement("canvas");
    c.width = c.height = 100;
    const x = c.getContext("2d", { willReadFrequently: true });
    x.lineWidth = 2;
    x.beginPath();
    x.arc(50, 50, 40, start, start + Math.PI * 2);
    if (close) x.closePath();
    x.stroke();
    return x.getImageData(0, 0, 100, 100).data;
  };
  const strokedZero = strokedCircle(0, true);
  const strokedOne = strokedCircle(1, true);
  out.closedStrokedCircleTwoStarts = 0;
  for (let i = 0; i < strokedZero.length; i++) if (strokedZero[i] !== strokedOne[i]) out.closedStrokedCircleTwoStarts++;

  // A gradient written from its other end with its stops reversed is the same image (0185).
  const band = (x0, x1, stops) => {
    const c = document.createElement("canvas");
    c.width = 200;
    c.height = 20;
    const x = c.getContext("2d", { willReadFrequently: true });
    const gradient = x.createLinearGradient(x0, 0, x1, 0);
    for (const [offset, colour] of stops) gradient.addColorStop(offset, colour);
    x.fillStyle = gradient;
    x.fillRect(0, 0, 200, 20);
    return x.getImageData(0, 0, 200, 20).data;
  };
  const forward = band(10, 190, [[0, "#f00"], [0.25, "#0f0"], [1, "#00f"]]);
  const backward = band(190, 10, [[0, "#00f"], [0.75, "#0f0"], [1, "#f00"]]);
  out.gradientBothEnds = 0;
  for (let i = 0; i < forward.length; i++) if (forward[i] !== backward[i]) out.gradientBothEnds++;

  const glCanvas = document.createElement("canvas");
  glCanvas.width = glCanvas.height = 64;
  const gl = glCanvas.getContext("webgl", { preserveDrawingBuffer: true, antialias: false });
  out.webglFlatBlocks = null;
  out.webglCoverGaps = null;
  if (gl) {
    const blocks = [[0, 0, 51, 102, 153], [32, 0, 201, 60, 90], [0, 32, 90, 201, 60], [32, 32, 17, 34, 68]];
    gl.enable(gl.SCISSOR_TEST);
    for (const [x, y, r, g, b] of blocks) {
      gl.scissor(x, y, 32, 32);
      gl.clearColor(r / 255, g / 255, b / 255, 1);
      gl.clear(gl.COLOR_BUFFER_BIT);
    }
    gl.disable(gl.SCISSOR_TEST);
    const pixels = new Uint8Array(64 * 64 * 4);
    gl.readPixels(0, 0, 64, 64, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
    let off = 0;
    for (let y = 0; y < 64; y++) {
      for (let x = 0; x < 64; x++) {
        const block = blocks[(y >= 32 ? 2 : 0) + (x >= 32 ? 1 : 0)];
        const i = (y * 64 + x) * 4;
        if (pixels[i] !== block[2] || pixels[i + 1] !== block[3] || pixels[i + 2] !== block[4] || pixels[i + 3] !== 255) off++;
      }
    }
    out.webglFlatBlocks = off;

    // One triangle over the whole viewport draws every pixel, to the last row and column.
    const cover = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, "attribute vec2 p; void main() { gl_Position = vec4(p, 0.0, 1.0); }"],
                                  [gl.FRAGMENT_SHADER, "void main() { gl_FragColor = vec4(1.0); }"]]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, source);
      gl.compileShader(s);
      gl.attachShader(cover, s);
    }
    gl.bindAttribLocation(cover, 0, "p");
    gl.linkProgram(cover);
    gl.useProgram(cover);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.readPixels(0, 0, 64, 64, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
    let gaps = 0;
    for (let i = 3; i < pixels.length; i += 4) if (pixels[i] !== 255) gaps++;
    out.webglCoverGaps = gaps;
  }

  const gl2 = document.createElement("canvas").getContext("webgl2", { antialias: false });
  out.shaderReads = null;
  out.glLimits = null;
  if (gl2) {
    const words = [0x12345678, 0x9abcdef0, 0x0f1e2d3c, 0x4b5a6978];
    const head = "#version 300 es\nprecision highp float; precision highp int;\n" +
      `const uvec4 k = uvec4(${words.map((w) => `${w >>> 0}u`).join(", ")});\n`;
    const vertex = "#version 300 es\nvoid main() { vec2 c = vec2(float(gl_VertexID == 1) * 4.0 - 1.0, float(gl_VertexID == 2) * 4.0 - 1.0); gl_Position = vec4(c, 0.0, 1.0); }";
    const program = (fragment) => {
      const p = gl2.createProgram();
      for (const [type, source] of [[gl2.VERTEX_SHADER, vertex], [gl2.FRAGMENT_SHADER, fragment]]) {
        const s = gl2.createShader(type);
        gl2.shaderSource(s, source);
        gl2.compileShader(s);
        gl2.attachShader(p, s);
      }
      gl2.linkProgram(p);
      gl2.useProgram(p);
    };
    const target = (internal, format, type, width) => {
      const t = gl2.createTexture();
      gl2.bindTexture(gl2.TEXTURE_2D, t);
      gl2.texImage2D(gl2.TEXTURE_2D, 0, internal, width, 1, 0, format, type, null);
      gl2.bindFramebuffer(gl2.FRAMEBUFFER, gl2.createFramebuffer());
      gl2.framebufferTexture2D(gl2.FRAMEBUFFER, gl2.COLOR_ATTACHMENT0, gl2.TEXTURE_2D, t, 0);
      gl2.viewport(0, 0, width, 1);
    };
    program(head + "out uvec4 o; void main() { o = k; }");
    target(gl2.RGBA32UI, gl2.RGBA_INTEGER, gl2.UNSIGNED_INT, 1);
    gl2.drawArrays(gl2.TRIANGLES, 0, 3);
    const integers = new Uint32Array(4);
    gl2.readPixels(0, 0, 1, 1, gl2.RGBA_INTEGER, gl2.UNSIGNED_INT, integers);
    program(head + "out vec4 o; void main() { uint w = k[int(gl_FragCoord.x)]; o = vec4(uvec4(w >> 24, (w >> 16) & 255u, (w >> 8) & 255u, w & 255u)) / 255.0; }");
    target(gl2.RGBA8, gl2.RGBA, gl2.UNSIGNED_BYTE, 4);
    gl2.drawArrays(gl2.TRIANGLES, 0, 3);
    const reads = [];
    for (let n = 0; n < 3; n++) {
      const bytes = new Uint8Array(16);
      gl2.readPixels(0, 0, 4, 1, gl2.RGBA, gl2.UNSIGNED_BYTE, bytes);
      reads.push([0, 1, 2, 3].map((i) => ((bytes[i * 4] << 24) | (bytes[i * 4 + 1] << 16) | (bytes[i * 4 + 2] << 8) | bytes[i * 4 + 3]) >>> 0));
    }
    out.shaderReads = { expected: words.map((w) => w >>> 0), integers: [...integers], bytes: reads };

    gl2.bindFramebuffer(gl2.FRAMEBUFFER, null);
    const max = gl2.getParameter(gl2.MAX_TEXTURE_SIZE);
    gl2.bindTexture(gl2.TEXTURE_2D, gl2.createTexture());
    while (gl2.getError() !== gl2.NO_ERROR);
    gl2.texImage2D(gl2.TEXTURE_2D, 0, gl2.RGBA, max, 1, 0, gl2.RGBA, gl2.UNSIGNED_BYTE, null);
    const atMax = gl2.getError();
    gl2.texImage2D(gl2.TEXTURE_2D, 0, gl2.RGBA, max + 1, 1, 0, gl2.RGBA, gl2.UNSIGNED_BYTE, null);
    const aboveMax = gl2.getError();
    const renderbufferMax = gl2.getParameter(gl2.MAX_RENDERBUFFER_SIZE);
    gl2.bindRenderbuffer(gl2.RENDERBUFFER, gl2.createRenderbuffer());
    while (gl2.getError() !== gl2.NO_ERROR);
    gl2.renderbufferStorage(gl2.RENDERBUFFER, gl2.RGBA4, renderbufferMax, 1);
    const renderbufferAtMax = gl2.getError();
    const samples = gl2.getParameter(gl2.MAX_SAMPLES);
    const listed = gl2.getInternalformatParameter(gl2.RENDERBUFFER, gl2.RGBA8, gl2.SAMPLES);
    out.glLimits = { max, atMax, aboveMax, renderbufferMax, renderbufferAtMax, samples,
                     listedMax: listed && listed.length ? Math.max(...listed) : 0 };
    const lose = gl2.getExtension("WEBGL_lose_context");
    if (lose) lose.loseContext();
  }
  out.lineEnding = new Blob(["a\nb"], { endings: "native" }).size;
  return out;
}

// One shape by every route a page has to it, and one canvas by every way to read it (0185). Each
// value is a count of bytes that differ, or null where the route gave nothing. Stock Chrome gives 0
// for each, and a page can compare them with no reference data. `options` picks the canvas: the
// default one, or the one a page asks for with willReadFrequently, which this process rasterises.
async function routeChecks(options) {
  const W = 200;
  const H = 160;
  const out = {};
  const differing = (a, b) => {
    let count = 0;
    for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) count++;
    return count;
  };
  const drawn = (draw, width = W, height = H) => {
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d", options);
    draw(context);
    return context.getImageData(0, 0, width, height).data;
  };
  const svg = async (body) => {
    const image = new Image();
    image.src = "data:image/svg+xml," + encodeURIComponent(
      `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}">${body}</svg>`);
    await image.decode();
    return image;
  };

  // The same drawing twice: as SVG, and as canvas calls.
  const ROUND = '<circle cx="70" cy="60" r="31.5" fill="#c03"/>' +
    '<ellipse cx="120" cy="90" rx="45.25" ry="20.5" fill="#284" fill-opacity="0.7"/>';
  const CURVED = '<path d="M 20 130 C 40 60, 110 70, 160 126 Q 90 100, 20 130 Z" fill="#a50"/>' +
    '<rect x="100.5" y="20.5" width="70" height="40" rx="12" fill="#629"/>';
  const GRADIENTS = '<defs><linearGradient id="l" gradientUnits="userSpaceOnUse" x1="10" y1="140" x2="90" y2="156">' +
    '<stop offset="0" stop-color="#f00"/><stop offset="1" stop-color="#00f"/></linearGradient>' +
    '<radialGradient id="r" gradientUnits="userSpaceOnUse" cx="150" cy="138" r="18" fx="150" fy="138" fr="2">' +
    '<stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#080"/></radialGradient></defs>' +
    '<rect x="10" y="140" width="80" height="16" fill="url(#l)"/><rect x="130" y="120" width="40" height="36" fill="url(#r)"/>';
  const round = (x) => {
    x.fillStyle = "#c03";
    x.beginPath();
    x.arc(70, 60, 31.5, 0, Math.PI * 2);
    x.fill();
    x.fillStyle = "rgba(34, 136, 68, 0.7)";
    x.beginPath();
    x.ellipse(120, 90, 45.25, 20.5, 0, 0, Math.PI * 2);
    x.fill();
  };
  const curved = (x) => {
    x.fillStyle = "#a50";
    x.beginPath();
    x.moveTo(20, 130);
    x.bezierCurveTo(40, 60, 110, 70, 160, 126);
    x.quadraticCurveTo(90, 100, 20, 130);
    x.closePath();
    x.fill();
    x.fillStyle = "#629";
    x.beginPath();
    x.roundRect(100.5, 20.5, 70, 40, 12);
    x.fill();
  };
  const gradients = (x) => {
    const linear = x.createLinearGradient(10, 140, 90, 156);
    linear.addColorStop(0, "#f00");
    linear.addColorStop(1, "#00f");
    x.fillStyle = linear;
    x.fillRect(10, 140, 80, 16);
    const radial = x.createRadialGradient(150, 138, 2, 150, 138, 18);
    radial.addColorStop(0, "#fff");
    radial.addColorStop(1, "#080");
    x.fillStyle = radial;
    x.fillRect(130, 120, 40, 36);
  };
  const shapes = (x) => {
    round(x);
    curved(x);
  };

  // A canvas drawing against the SVG image of it, by each way to put the image on a canvas.
  const image = await svg(ROUND + CURVED);
  const fromCanvas = drawn(shapes);
  out.svgImage = differing(fromCanvas, drawn((x) => x.drawImage(image, 0, 0)));
  const bitmap = await createImageBitmap(image);
  out.svgBitmap = differing(fromCanvas, drawn((x) => x.drawImage(bitmap, 0, 0)));
  out.svgPattern = differing(fromCanvas, drawn((x) => {
    x.fillStyle = x.createPattern(image, "no-repeat");
    x.fillRect(0, 0, W, H);
  }));
  out.svgTwiceTheSize = differing(drawn((x) => {
    x.scale(2, 2);
    shapes(x);
  }, W * 2, H * 2), drawn((x) => x.drawImage(image, 0, 0, W * 2, H * 2), W * 2, H * 2));
  out.svgMoved = differing(drawn((x) => {
    x.translate(16, 8);
    shapes(x);
  }), drawn((x) => x.drawImage(image, 16, 8)));
  const gradientImage = await svg(GRADIENTS);
  out.svgGradients = differing(drawn(gradients), drawn((x) => x.drawImage(gradientImage, 0, 0)));
  const clipped = await svg('<defs><clipPath id="c"><circle cx="80" cy="60" r="41.5"/></clipPath></defs>' +
    `<rect width="${W}" height="${H}" fill="#c03" clip-path="url(#c)"/>`);
  out.svgClipPath = differing(drawn((x) => {
    x.beginPath();
    x.arc(80, 60, 41.5, 0, Math.PI * 2);
    x.clip();
    x.fillStyle = "#c03";
    x.fillRect(0, 0, W, H);
  }), drawn((x) => x.drawImage(clipped, 0, 0)));
  // The SVG image as a WebGL texture. The drawing is opaque, so that no route has to undo
  // premultiplied alpha. null where the host gives no WebGL context.
  out.svgTexture = null;
  const gl = document.createElement("canvas").getContext("webgl");
  if (gl) {
    const opaque = await svg(`<rect width="${W}" height="${H}" fill="#fff"/>` + ROUND + CURVED);
    const texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, opaque);
    gl.bindFramebuffer(gl.FRAMEBUFFER, gl.createFramebuffer());
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
    const read = new Uint8Array(W * H * 4);
    gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, read);
    out.svgTexture = differing(drawn((x) => {
      x.fillStyle = "#fff";
      x.fillRect(0, 0, W, H);
      shapes(x);
    }), read);
    const lose = gl.getExtension("WEBGL_lose_context");
    if (lose) lose.loseContext();
  }

  // The same under a transform, given to the canvas and written inside the SVG image. Under a
  // rotation stock Chrome draws a canvas circle and an SVG one a few bytes apart, so that one has
  // the curve and the rounded rectangle only.
  //
  // The SVG parser rounds a written number its own way, and Skia draws some shapes a few bytes
  // apart when the last bit of a matrix value changes (stock Chrome: 11 of 500 curved shapes
  // tried). So the canvas takes each matrix as the SVG image has it.
  const asSvgReadsIt = (matrix) => {
    const group = document.createElementNS("http://www.w3.org/2000/svg", "g");
    group.setAttribute("transform", `matrix(${matrix.join(" ")})`);
    const read = group.transform.baseVal.getItem(0).matrix;
    return [read.a, read.b, read.c, read.d, read.e, read.f];
  };
  const turn = 0.31;
  const MATRICES = {
    svgTurnedAndScaled: [[0.83 * Math.cos(turn), 0.83 * Math.sin(turn), -0.83 * Math.sin(turn), 0.83 * Math.cos(turn),
                          40.5, -12.25], CURVED, curved],
    svgSkewed: [[1.37, 0.12, -0.2, 0.71, 10.3, 20.7], ROUND + CURVED, shapes],
    svgScaledByAFraction: [[1.5, 0, 0, 1.5, 0, 0], ROUND + CURVED, shapes],
    svgMovedByAFraction: [[1, 0, 0, 1, 3.37, 5.61], ROUND + CURVED, shapes],
  };
  for (const [name, [matrix, body, draw]] of Object.entries(MATRICES)) {
    const inside = await svg(`<g transform="matrix(${matrix.join(" ")})">${body}</g>`);
    out[name] = differing(drawn((x) => {
      x.setTransform(...asSvgReadsIt(matrix));
      draw(x);
    }), drawn((x) => x.drawImage(inside, 0, 0)));
  }
  // A circle under a transform against the same circle as a path the page transformed itself.
  const turned = MATRICES.svgTurnedAndScaled[0];
  out.pathTransformedByThePage = differing(drawn((x) => {
    x.setTransform(...turned);
    x.beginPath();
    x.arc(70, 60, 31.5, 0, Math.PI * 2);
    x.fill();
  }), drawn((x) => {
    const circle = new Path2D();
    circle.arc(70, 60, 31.5, 0, Math.PI * 2);
    const path = new Path2D();
    path.addPath(circle, new DOMMatrix(turned));
    x.fill(path);
  }));
  // Inside two saves, a rectangle clip, a move and a scale by fractions, and a curved clip.
  const nested = (x) => {
    x.save();
    x.beginPath();
    x.rect(15.5, 10.5, 150, 120);
    x.clip();
    x.save();
    x.translate(7.25, 3.5);
    x.scale(1.11, 1.11);
    x.beginPath();
    x.arc(90, 70, 66.5, 0, Math.PI * 2);
    x.clip();
  };
  out.svgInsideSaveAndClip = differing(drawn((x) => {
    nested(x);
    shapes(x);
  }), drawn((x) => {
    nested(x);
    x.drawImage(image, 0, 0);
  }));

  // On this canvas, as readbackChecks() has them for the software one (0185): one drawing at two
  // places a multiple of 8 pixels apart, a full circle from two start angles, and a gradient from
  // both ends.
  const twice = drawn((x) => {
    for (const dx of [0, W]) {
      x.setTransform(1, 0, 0, 1, dx, 0);
      shapes(x);
      gradients(x);
    }
  }, W * 2, H);
  out.twoPlaces = 0;
  for (let y = 0; y < H; y++) {
    for (let i = 0; i < W * 4; i++) if (twice[y * W * 8 + i] !== twice[y * W * 8 + W * 4 + i]) out.twoPlaces++;
  }
  const circle = (start) => drawn((x) => {
    x.beginPath();
    x.arc(70, 60, 31.5, start, start + Math.PI * 2);
    x.fill();
  });
  out.twoStarts = differing(circle(0), circle(1));
  // The inside of a circle and the inside of a rectangle under one translucent paint are one
  // colour. A GPU draws a circle, an ellipse and a rounded rectangle with code of their own, and
  // one that reached it as a path came out one level apart from the rectangle.
  const inside = (alpha, draw) => drawn((x) => {
    x.globalAlpha = alpha;
    x.fillStyle = "#284";
    draw(x);
  }).slice((60 * W + 70) * 4, (60 * W + 70) * 4 + 4);
  out.circleInside = 0;
  for (const alpha of [0.3, 0.7]) {
    out.circleInside += differing(inside(alpha, (x) => x.fillRect(30, 20, 80, 80)), inside(alpha, (x) => {
      x.beginPath();
      x.arc(70, 60, 31.5, 0, Math.PI * 2);
      x.fill();
    }));
  }
  const translucent = await svg(['<rect x="10" y="10" width="40" height="40"', '<circle cx="80" cy="30" r="20.5"',
    '<ellipse cx="130" cy="30" rx="22.25" ry="15.5"', '<rect x="10.5" y="70.5" width="40" height="40" rx="8"']
    .map((shape) => `${shape} fill="#284" fill-opacity="0.7"/>`).join(""));
  const insides = drawn((x) => x.drawImage(translucent, 0, 0));
  const at = (px, py) => insides.slice((py * W + px) * 4, (py * W + px) * 4 + 4);
  out.svgInside = differing(at(30, 30), at(80, 30)) + differing(at(30, 30), at(130, 30)) +
    differing(at(30, 30), at(30, 90));
  const band = (x0, x1, stops) => drawn((x) => {
    const gradient = x.createLinearGradient(x0, 0, x1, 0);
    for (const [offset, colour] of stops) gradient.addColorStop(offset, colour);
    x.fillStyle = gradient;
    x.fillRect(0, 0, W, 20);
  });
  out.bothEnds = differing(band(10, 190, [[0, "#f00"], [0.25, "#0f0"], [1, "#00f"]]),
                           band(190, 10, [[0, "#00f"], [0.75, "#0f0"], [1, "#f00"]]));
  // A gradient outside the canvas leaves no trace. Reading its paint turns dithering on for the
  // drawings after it, and a turned pattern shows that.
  const tile = document.createElement("canvas");
  tile.width = tile.height = 24;
  const columns = tile.getContext("2d");
  for (let i = 0; i < 24; i++) {
    columns.fillStyle = `rgb(${i * 10} ${250 - i * 9} ${(i * 37) % 256})`;
    columns.fillRect(i, 0, 1, 24);
  }
  const afterGradientAt = (place) => drawn((x) => {
    x.fillStyle = x.createLinearGradient(0, 0, 9, 9);
    x.fillStyle.addColorStop(0, "#f00");
    x.fillStyle.addColorStop(1, "#00f");
    if (place) x.fillRect(place, place, 10, 10);
    x.setTransform(0.9, 0.4, -0.4, 0.9, 20, 5);
    x.fillStyle = x.createPattern(tile, "repeat");
    x.fillRect(0, 0, 90, 60);
  });
  out.gradientOutside = differing(afterGradientAt(0), afterGradientAt(500));

  // One canvas by every way to read it. The canvas is opaque, so that no route has to undo
  // premultiplied alpha.
  const paint = (x) => {
    x.fillStyle = "#fff";
    x.fillRect(0, 0, W, H);
    shapes(x);
    gradients(x);
  };
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const context = canvas.getContext("2d", options);
  paint(context);
  const pixels = context.getImageData(0, 0, W, H).data;
  const decoded = async (url) => {
    const picture = new Image();
    picture.src = url;
    await picture.decode();
    return drawn((x) => x.drawImage(picture, 0, 0));
  };
  out.readToDataURL = differing(pixels, await decoded(canvas.toDataURL("image/png")));
  out.readToBlob = differing(pixels, await decoded(URL.createObjectURL(await new Promise((resolve) => canvas.toBlob(resolve)))));
  out.readImageBitmap = differing(pixels, drawn(await createImageBitmap(canvas).then((b) => (x) => x.drawImage(b, 0, 0))));
  const offscreen = new OffscreenCanvas(W, H);
  const offscreenContext = offscreen.getContext("2d", options);
  paint(offscreenContext);
  out.readOffscreen = differing(pixels, offscreenContext.getImageData(0, 0, W, H).data);
  out.readConvertToBlob = differing(pixels, await decoded(URL.createObjectURL(await offscreen.convertToBlob())));
  // A captured frame. The capture takes a frame when the canvas, in the document, is drawn again.
  out.readCaptureStream = null;
  if (typeof MediaStreamTrackProcessor === "function") {
    document.body.appendChild(canvas);
    const track = canvas.captureStream(0).getVideoTracks()[0];
    const reader = new MediaStreamTrackProcessor({ track }).readable.getReader();
    const again = setInterval(() => {
      paint(context);
      track.requestFrame();
    }, 100);
    const read = await Promise.race([reader.read(), new Promise((resolve) => setTimeout(() => resolve(null), 6000))]);
    clearInterval(again);
    if (read && read.value) {
      out.readCaptureStream = differing(pixels, drawn((x) => x.drawImage(read.value, 0, 0)));
      read.value.close();
    }
    track.stop();
    canvas.remove();
  }
  return out;
}

// Values stock Google Chrome answers that this build answered differently on
// stealthpilot.app and in the real-variation runs (0189, 0047, 0099):
// Widevine key system access by robustness, and quoted generic family names.
async function stockParityChecks() {
  const out = { widevine: {}, fonts: {} };
  for (const robustness of ["SW_SECURE_CRYPTO", "SW_SECURE_DECODE", "HW_SECURE_ALL"]) {
    try {
      await navigator.requestMediaKeySystemAccess("com.widevine.alpha", [{
        initDataTypes: ["cenc"],
        videoCapabilities: [{ contentType: 'video/mp4; codecs="avc1.42E01E"', robustness }],
      }]);
      out.widevine[robustness] = true;
    } catch (error) {
      out.widevine[robustness] = false;
    }
  }
  const context = document.createElement("canvas").getContext("2d");
  const width = (font) => {
    context.font = font;
    return context.measureText("Cwm fjordbank gly 0123").width;
  };
  for (const generic of ["serif", "sans-serif", "monospace", "system-ui"]) {
    out.fonts[generic] = [width(`16px ${generic}`), width(`16px "${generic}"`)];
  }
  return out;
}

async function audioHash() {
  const context = new OfflineAudioContext(1, 44100, 44100);
  const oscillator = context.createOscillator();
  oscillator.type = "triangle";
  oscillator.frequency.value = 10000;
  const compressor = context.createDynamicsCompressor();
  oscillator.connect(compressor);
  compressor.connect(context.destination);
  oscillator.start(0);
  const buffer = await context.startRendering();
  return sha256(buffer.getChannelData(0).slice(4500, 5000).buffer);
}

function fontWidths(families) {
  const context = document.createElement("canvas").getContext("2d");
  const text = "mmmmmmmmmmlli1WQ@#&";
  const widths = {};
  for (const family of families) {
    const row = {};
    for (const fallback of ["monospace", "serif", "sans-serif"]) {
      context.font = `72px "${family}", ${fallback}`;
      row[fallback] = context.measureText(text).width;
    }
    widths[family] = row;
  }
  return widths;
}

function visibleFonts(families) {
  const base = fontWidths(["__apostate_no_such_font__"])["__apostate_no_such_font__"];
  const widths = fontWidths(families);
  return families.filter((family) => ["monospace", "serif", "sans-serif"].some((fallback) => widths[family][fallback] !== base[fallback]));
}

function genericWidths() {
  const context = document.createElement("canvas").getContext("2d");
  const text = "The quick brown fox jumps over the lazy dog 0123456789";
  const out = {};
  for (const family of ["serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui"]) {
    context.font = `40px ${family}`;
    out[family] = context.measureText(text).width;
  }
  return out;
}

function namedWidth(family) {
  const context = document.createElement("canvas").getContext("2d");
  context.font = `40px "${family}", __apostate_no_such_font__`;
  return context.measureText("The quick brown fox jumps over the lazy dog 0123456789").width;
}

function voices() {
  return new Promise((resolve) => {
    const read = () => speechSynthesis.getVoices().map((voice) => ({ name: voice.name, lang: voice.lang, local: voice.localService, default: voice.default }));
    const now = read();
    if (now.length) return resolve(now);
    speechSynthesis.addEventListener("voiceschanged", () => resolve(read()), { once: true });
    setTimeout(() => resolve(read()), 3000);
  });
}

// Chrome DevTools Protocol clients that enable the Runtime domain serialise
// console arguments, which reads an error's stack. A page sees that read.
function consoleProbe() {
  let read = false;
  const error = new Error("probe");
  Object.defineProperty(error, "stack", { configurable: true, get() { read = true; return ""; } });
  console.debug(error);
  return new Promise((resolve) => setTimeout(() => resolve(read), 300));
}

const AUTOMATION_GLOBALS = [
  "__playwright__binding__", "__pwInitScripts", "__playwright_builtins__", "playwright", "_playwrightInstance",
  "__puppeteer_evaluation_script__", "puppeteer", "callPhantom", "_phantom", "phantom", "__nightmare",
  "domAutomation", "domAutomationController", "_Selenium_IDE_Recorder", "_selenium", "calledSelenium",
  "__webdriver_evaluate", "__selenium_evaluate", "__webdriver_script_function", "__webdriver_script_func",
  "__webdriver_script_fn", "__fxdriver_evaluate", "__driver_unwrapped", "__webdriver_unwrapped",
  "__driver_evaluate", "__selenium_unwrapped", "__fxdriver_unwrapped", "__lastWatirAlert", "__lastWatirConfirm",
  "__lastWatirPrompt", "_WEBDRIVER_ELEM_CACHE", "webdriver", "Cypress", "__cypress", "__stagehand",
];

async function collectWindow(fonts) {
  const media = window.matchMedia.bind(window);
  const devices = await attempt(async () => (await navigator.mediaDevices.enumerateDevices()).map((device) => device.kind));
  const battery = await attempt(async () => {
    const value = await navigator.getBattery();
    return { charging: value.charging, level: value.level, chargingTime: value.chargingTime, dischargingTime: value.dischargingTime };
  });
  const keyboard = await attempt(async () => {
    const map = await navigator.keyboard.getLayoutMap();
    return { size: map.size, KeyQ: map.get("KeyQ"), KeyZ: map.get("KeyZ"), Semicolon: map.get("Semicolon") };
  });
  const audio = new AudioContext();
  const notification = await attempt(async () => (await navigator.permissions.query({ name: "notifications" })).state);
  return {
    screen: {
      width: screen.width, height: screen.height, availWidth: screen.availWidth, availHeight: screen.availHeight,
      availLeft: screen.availLeft, availTop: screen.availTop, colorDepth: screen.colorDepth, pixelDepth: screen.pixelDepth,
      devicePixelRatio: window.devicePixelRatio,
      outerWidth: window.outerWidth, outerHeight: window.outerHeight, innerWidth: window.innerWidth, innerHeight: window.innerHeight,
      screenX: window.screenX, screenY: window.screenY,
    },
    media: {
      dark: media("(prefers-color-scheme: dark)").matches,
      pointerFine: media("(pointer: fine)").matches,
      hover: media("(hover: hover)").matches,
      gamutP3: media("(color-gamut: p3)").matches,
      hdr: media("(dynamic-range: high)").matches,
    },
    audio: { sampleRate: audio.sampleRate, baseLatency: audio.baseLatency, maxChannelCount: audio.destination.maxChannelCount },
    devices,
    battery,
    keyboard,
    voices: await withTimeout(voices(), 4000, "voices"),
    fonts: { visible: visibleFonts(fonts), generic: genericWidths() },
    plugins: [...navigator.plugins].map((plugin) => plugin.name),
    mimeTypes: [...navigator.mimeTypes].map((type) => type.type),
    pdfViewerEnabled: navigator.pdfViewerEnabled,
    chrome: { type: typeof window.chrome, runtime: typeof (window.chrome && window.chrome.runtime) },
    automationGlobals: AUTOMATION_GLOBALS.filter((name) => name !== "webdriver" && name in window),
    windowKeys: Object.getOwnPropertyNames(window).filter((name) => /^(cdc_|\$cdc_|__)/.test(name)),
    consoleStackRead: await consoleProbe(),
    notification: { permission: typeof Notification !== "undefined" ? Notification.permission : null, query: notification },
    canvas: [await canvasHash(), await canvasHash()],
    canvasPalette: canvasPalette(),
    readback: await attempt(readbackChecks),
    routes: {
      ordinary: await attempt(() => routeChecks()),
      software: await attempt(() => routeChecks({ willReadFrequently: true })),
    },
    stockParity: await attempt(stockParityChecks),
    audioHash: [await attempt(audioHash), await attempt(audioHash)],
  };
}

async function main() {
  const fonts = (params.get("fonts") || "").split("|").filter(Boolean);
  const result = { token };
  result.window = await collectContext();
  result.page = await attempt(() => collectWindow(fonts));
  if (params.get("generic")) {
    result.page.fonts.named = Object.fromEntries(params.get("generic").split("|").map((family) => [family, namedWidth(family)]));
  }
  result.sameOriginFrame = await withTimeout(fromFrame(`frame.html?token=${token}&context=same-origin-frame`), 15000, "same-origin frame");
  if (crossOrigin) result.crossOriginFrame = await withTimeout(fromFrame(`${crossOrigin}/frame.html?token=${token}&context=cross-origin-frame`), 15000, "cross-origin frame");
  result.worker = await withTimeout(fromWorker(), 15000, "worker");
  result.sharedWorker = await withTimeout(fromSharedWorker(), 15000, "shared worker");
  result.serviceWorker = await withTimeout(attempt(fromServiceWorker), 15000, "service worker");
  await fetch(`/result?token=${token}`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(result) });
  document.title = "done";
}

main().catch((error) => fetch(`/result?token=${token}`, { method: "POST", body: JSON.stringify({ token, error: String(error && error.stack || error) }) }));
