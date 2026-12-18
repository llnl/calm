// The linked, printable image remains in place until its SVG is ready.
(() => {
  function stepControls(figure, title, frames) {
    const controls = document.createElement("div");
    controls.className = "registry-controls";
    controls.setAttribute("role", "group");
    controls.setAttribute("aria-label", title);
    controls.innerHTML = `
      <button type="button">Previous</button>
      <input type="range" min="0" step="1">
      <button type="button">Next</button>
      <output aria-live="off"></output>`;
    const slider = controls.querySelector("input");
    slider.setAttribute("aria-label", title);
    slider.max = frames.length - 1;
    slider.value = frames.findIndex(frame => frame.getAttribute("display") === "inline");
    figure.querySelector("figcaption").before(controls);
    return controls;
  }

  function energyReadout(figure, svg, map, inputs) {
    const [left, base, width] = map.dataset.map.split(" ").map(Number);
    const n = Number(map.dataset.grid);
    const values = map.dataset.values.split(" ").map(Number);
    const cursor = map.querySelector("[data-cursor]");
    const output = map.querySelector("[data-energy]");
    const link = figure.querySelector("a");
    const view = svg.documentElement.viewBox.baseVal;
    // Keep the standalone SVG link outside the maps. Tapping either map
    // selects a grid node on both, using the ordinary slider controls.
    let pointer;
    link.addEventListener("pointerup", event => { pointer = event; });
    link.addEventListener("click", event => {
      if (!event.detail || event.ctrlKey || event.metaKey || event.shiftKey) return;
      const rect = link.getBoundingClientRect();
      // Some browsers round click positions to whole CSS pixels. Retain
      // the fractional pointer coordinate on the small mobile plots.
      const point = pointer && Math.abs(pointer.clientX - event.clientX) < 1
        && Math.abs(pointer.clientY - event.clientY) < 1 ? pointer : event;
      const u = ((point.clientX - rect.left) * view.width / rect.width - left) / width;
      const v = (base - (point.clientY - rect.top) * view.height / rect.height) / width;
      // Round before testing the border so both halves of a seam tile
      // remain selectable even when its centre falls between pixels.
      const i = Math.round(u * n);
      const j = Math.round(v * n);
      if (i < 0 || i > n || j < 0 || j > n) return;
      event.preventDefault();
      inputs[0].value = i / n;
      inputs[1].value = j / n;
      for (const input of inputs) input.dispatchEvent(new Event("input"));
    });

    return (u, v) => {
      // At 1 the cursor reaches the far edge, which shares the energy at 0.
      const i = Math.round(u * n) % n;
      const j = Math.round(v * n) % n;
      const value = (values[j * n + i] / 1000).toFixed(3);
      cursor.setAttribute("transform", `translate(${left + u * width} ${base - v * width})`);
      output.textContent = value + " meV/Å²";
      return value + " millielectronvolts per square angstrom above the grid minimum";
    };
  }

  // The two cells share q. Each SVG layer carries its own column vectors in Å.
  function mountRegistryPair(figure, svg) {
    const fractions = svg.querySelector("[data-fractions]");
    const inputs = fractions.dataset.fractions.split(" ").map((start, i) => {
      const row = document.createElement("div");
      row.className = "registry-controls";
      const axis = i === 0 ? "q₁" : "q₂";
      row.innerHTML = `
        <label for="shift-${i}">${axis}</label>
        <input id="shift-${i}" type="range" min="0" max="1" step="0.01">
        <output for="shift-${i}" aria-live="off"></output>`;
      figure.querySelector("figcaption").before(row);
      const input = row.querySelector("input");
      input.value = start;
      input.setAttribute("aria-label", axis + (i === 0 ? ", first cell vector" : ", second cell vector"));
      return input;
    });
    const cells = [...svg.querySelectorAll("[data-basis]")].map(cell => {
      const [ux, uy, vx, vy] = cell.dataset.basis.split(" ").map(Number);
      const plane = cell.querySelector("[data-oxide-scale]");
      const vector = cell.querySelector("[data-vector-scale]");
      const map = cell.querySelector("[data-map]");
      const energy = map && energyReadout(figure, svg, map, inputs);
      const line = vector?.querySelector("line");
      const tip = vector?.querySelector("circle:last-child");
      const dx = cell.querySelector('[data-component="x"]');
      const dy = cell.querySelector('[data-component="y"]');
      return (u, v) => {
        const x = u * ux + v * vx;
        const y = u * uy + v * vy;
        // SVG y increases downward. The translated plane already includes its images.
        const scale = Number(plane.dataset.oxideScale);
        plane.setAttribute("transform", `translate(${x * scale} ${-y * scale})`);
        if (energy) return energy(u, v);
        const vectorScale = Number(vector.dataset.vectorScale);
        line.setAttribute("x2", x * vectorScale);
        line.setAttribute("y2", -y * vectorScale);
        tip.setAttribute("cx", x * vectorScale);
        tip.setAttribute("cy", -y * vectorScale);
        dx.textContent = x.toFixed(3) + " Å";
        dy.textContent = y.toFixed(3) + " Å";
        return `x ${x.toFixed(3)}, y ${y.toFixed(3)} angstroms`;
      };
    });
    function draw() {
      const q = inputs.map(input => input.valueAsNumber);
      const label = "q = (" + q.map(n => n.toFixed(2)).join(", ") + ")";
      fractions.textContent = label;
      const [square, oblique] = cells.map(update => update(...q));
      inputs.forEach((input, i) => {
        input.nextElementSibling.value = q[i].toFixed(2);
        input.setAttribute("aria-valuetext", `${label}. Square ${square}. Oblique ${oblique}.`);
      });
    }
    for (const input of inputs) input.addEventListener("input", draw);
    draw();
    figure.classList.add("is-interactive");
  }

  function mount(figure, svg) {
    if (svg.querySelector("[data-fractions]")) return mountRegistryPair(figure, svg);
    const frames = [...svg.querySelectorAll("[data-frame]")];
    const plane = svg.getElementById("oxide");
    const width = Number(plane?.dataset.period);
    const stepped = frames.length > 1;
    if (!stepped && !width) return;

    const controls = stepped
      ? stepControls(figure, svg.querySelector("title").textContent, frames)
      : figure.querySelector(".registry-controls");
    const slider = controls.querySelector("input");
    const output = controls.querySelector("output");
    const [back, next] = controls.querySelectorAll("button");
    const last = Number(slider.max);
    const narration = figure.querySelector(".calm-narration");

    function draw() {
      const n = slider.valueAsNumber;
      if (stepped) {
        frames.forEach((frame, i) => frame.setAttribute("display", n === i ? "inline" : "none"));
        const { frame, summary } = frames[n].dataset;
        output.value = frame;
        slider.setAttribute("aria-valuetext", frame + ". " + summary);
        if (narration) narration.textContent = summary;
        back.disabled = n === 0;
        next.disabled = n === last;
      } else {
        plane.setAttribute("transform", "translate(" + n * width + " 0)");
        output.value = n.toFixed(2);
        slider.setAttribute("aria-valuetext", output.value + " cell widths");
      }
    }

    slider.addEventListener("input", draw);
    if (stepped) {
      back.addEventListener("click", () => {
        slider.stepDown();
        draw();
      });
      next.addEventListener("click", () => {
        slider.stepUp();
        draw();
      });
    }
    draw();
    figure.classList.add("is-interactive");
    controls.hidden = false;
  }

  for (const figure of document.querySelectorAll(".calm-registry, .calm-steps, .calm-registry-pair")) {
    const image = figure.querySelector("a img");
    const drawing = document.createElement("object");
    drawing.type = "image/svg+xml";
    drawing.data = image.src;
    drawing.tabIndex = -1;
    drawing.setAttribute("aria-hidden", "true");
    drawing.addEventListener("load", () => {
      if (drawing.contentDocument) mount(figure, drawing.contentDocument);
    }, { once: true });
    image.parentNode.append(drawing);
  }
})();
