// Run outside the published site. Inspect the real pages, scripts and SVGs.
function check(ok, message) {
  if (!ok) throw new Error(message);
}

function setSlider(input, value) {
  input.value = value;
  input.dispatchEvent(new Event("input"));
}

function checkFigure(figure) {
  const object = figure.querySelector("object");
  const svg = object?.contentDocument;
  check(figure.matches(".is-interactive") && svg && object.checkVisibility({visibilityProperty: true}),
    "Interactive SVG failed to load " + figure.querySelector("img").src);
  const inputs = figure.querySelectorAll("input");
  const buttons = [...figure.querySelectorAll(".registry-controls button")];
  check(buttons.every(button => ["Previous", "Next"].includes(button.textContent.trim())),
    "Playback control reached the published manual");
  if (figure.matches(".calm-steps")) {
    const frames = [...svg.querySelectorAll("[data-frame]")];
    check(frames.length > 1, "Missing construction steps");
    for (const [i, frame] of frames.entries()) {
      setSlider(inputs[0], i);
      const visible = frames.filter(f => f.getAttribute("display") === "inline");
      check(visible.length === 1 && visible[0] === frame &&
        figure.querySelector("output").value === frame.dataset.frame,
        "Wrong frame or label for " + frame.dataset.frame);
    }
    const [back, next] = buttons;
    check(buttons.length === 2 && next.disabled, "Manual next button must stop at the last frame");
    back.click();
    check(inputs[0].valueAsNumber === frames.length - 2, "Previous did not step back");
    next.click();
    check(inputs[0].valueAsNumber === frames.length - 1, "Next did not step forward");
    setSlider(inputs[0], 0);
    check(back.disabled, "Manual previous button must stop at the first frame");
    return frames.length;
  }
  if (figure.matches(".calm-registry")) {
    const plane = svg.getElementById("oxide");
    setSlider(inputs[0], 0.25);
    check(figure.querySelector("output").value === "0.25" &&
      plane.getAttribute("transform") === "translate(" + Number(plane.dataset.period) / 4 + " 0)",
      "Registry slider did not shift the oxide");
  } else {
    // Compare with the published square and oblique worked examples.
    const energy = figure.matches(".calm-landscapes");
    const selector = energy ? "[data-energy]" : "[data-component]";
    const read = () => [...svg.querySelectorAll(selector)].map(el => el.textContent).join(", ");
    check(inputs.length === 2, "Missing registry controls");
    for (const input of inputs) setSlider(input, 0);
    check(read() === (energy ? "0.000 meV/Å², 2.874 meV/Å²" :
      "0.000 Å, 0.000 Å, 0.000 Å, 0.000 Å"), "Unexpected origin " + read());
    for (const input of inputs) setSlider(input, 0.25);
    check(read() === (energy ? "9.518 meV/Å², 2.874 meV/Å²" :
      "1.630 Å, 1.630 Å, 2.203 Å, 2.531 Å"), "Unexpected quarter shift " + read());
    if (energy) {
      setSlider(inputs[0], 0.4);
      setSlider(inputs[1], 0.02);
      check(read() === "6.899 meV/Å², 0.000 meV/Å²", "Unexpected grid minimum " + read());
    }
  }
  return 0;
}

async function checkPage(frame, expected) {
  const doc = frame.contentDocument;
  const article = doc.querySelector("article");
  check(article, "Missing article");
  check(!article.textContent.includes("--8<--"), "Unexpanded tutorial excerpt");
  for (const id of expected.anchors) check(article.contains(doc.getElementById(id)), "Missing anchor #" + id);
  for (const line of expected.imports) check(article.textContent.includes(line), "Stale API description " + line);
  const blocks = [...article.querySelectorAll("pre code")].map(el => el.textContent.trimEnd());
  let previous = -1;
  for (const block of expected.code) {
    previous = blocks.indexOf(block.trimEnd(), previous + 1);
    check(previous !== -1, "Missing, misplaced or stale code " + block.slice(0, 90));
  }

  if (expected.math) {
    const startup = frame.contentWindow.MathJax?.startup;
    check(startup?.promise, "MathJax failed to load. Check access to the CDN.");
    await startup.promise;
    const math = article.querySelectorAll(".arithmatex");
    check(math.length === expected.math, "Missing mathematical expressions");
    for (const expr of math) {
      const rendered = expr.querySelector("mjx-container");
      // MathJax 3 can show unknown commands as red text without an merror.
      check(rendered?.offsetWidth && rendered.offsetHeight &&
        !expr.querySelector('mjx-merror, [data-mjx-error], mjx-mtext[style*="color: red"]'),
        "MathJax rendering error in " + expr.innerText.replace(/\s+/g, " "));
    }
  }

  const figures = article.querySelectorAll(".calm-steps, .calm-registry, .calm-registry-pair");
  check(figures.length === expected.figures, "Missing interactive figure");
  return [...figures].reduce((n, figure) => n + checkFigure(figure), 0);
}

async function run() {
  const result = document.querySelector("#result");
  const frame = document.createElement("iframe");
  frame.width = 1280;
  frame.height = 900;
  document.body.append(frame);
  const checks = await (await fetch("checks.json")).json();
  let math = 0, figures = 0, frames = 0, code = 0;
  for (const [path, expected] of Object.entries(checks)) {
    result.textContent = "Checking " + path + "/";
    await new Promise(resolve => {
      frame.onload = resolve;
      frame.src = "site/" + path + "/";
    });
    frames += await checkPage(frame, expected);
    math += expected.math;
    figures += expected.figures;
    code += expected.code.length;
  }
  check(math && figures && frames && code, "Incomplete browser test inventory");
  result.textContent = "Passed " + Object.keys(checks).length + " pages, " + code +
    " code blocks, " + math + " expressions, " + figures + " figures and " + frames + " frames.";
}

run().catch(error => {
  document.querySelector("#result").textContent += " " + error.message;
});
