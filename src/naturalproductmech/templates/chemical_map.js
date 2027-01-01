(() => {
  "use strict";

  const root = document.getElementById("chemical-map");
  if (!root) return;

  const canvas = document.getElementById("map-canvas");
  const context = canvas.getContext("2d");
  const resultCount = document.getElementById("map-search-count");
  const showMore = document.getElementById("map-show-more");
  let resultLimit = 20;
  const search = document.getElementById("map-search");
  const classFilter = document.getElementById("map-class");
  const colorMode = document.getElementById("map-color");
  const reset = document.getElementById("map-reset");
  const status = document.getElementById("map-status");
  const legend = document.getElementById("map-legend");
  const selection = document.getElementById("map-selection");
  const results = document.getElementById("map-results");
  const tooltip = document.getElementById("map-tooltip");
  const table = document.getElementById("map-table");
  const emptySelection = selection.innerHTML;

  // NPClassifier's seven pathways plus UNCLASSIFIED. The pathway is the
  // corpus's filing decision and it is COMPUTED, so this colours by what the
  // classifier said, not by an asserted class.
  const classColors = {
    ALKALOIDS: "#6c4ca5",
    AMINO_ACIDS_AND_PEPTIDES: "#3764a5",
    CARBOHYDRATES: "#168477",
    FATTY_ACIDS: "#8b6a18",
    POLYKETIDES: "#b45f35",
    SHIKIMATES_AND_PHENYLPROPANOIDS: "#be3f70",
    TERPENOIDS: "#2f7d4f",
    UNCLASSIFIED: "#64748b",
    OTHER: "#64748b"
  };
  const alternatePalettes = {
    input: {SMILES: "#3764a5", INCHI_FALLBACK: "#d36b28"},
    fragments: {single: "#3764a5", multiple: "#be3f70"}
  };

  const state = {
    records: [],
    byId: new Map(),
    points: [],
    pathwayRows: [],
    visible: [],
    tableRows: [],
    plottedMatches: [],
    selected: null,
    hovered: null,
    bounds: null,
    width: 0,
    height: 0,
    dpr: 1
  };

  function colorKey(record) {
    if (colorMode.value === "input") return record.structure_input;
    if (colorMode.value === "fragments") {
      return record.fragment_count > 1 ? "multiple" : "single";
    }
    return record.np_pathway;
  }

  function pointColor(record) {
    if (colorMode.value === "class") {
      return classColors[record.np_pathway] || "#64748b";
    }
    return alternatePalettes[colorMode.value][colorKey(record)] || "#64748b";
  }

  function rebuildLegend() {
    const entries = new Map();
    state.visible.forEach((record) => entries.set(colorKey(record), pointColor(record)));
    legend.replaceChildren();
    [...entries.entries()].sort(([left], [right]) => left.localeCompare(right))
      .forEach(([label, color]) => {
        const item = document.createElement("span");
        const swatch = document.createElement("i");
        swatch.style.backgroundColor = color;
        item.append(swatch, document.createTextNode(label.replaceAll("_", " ")));
        legend.append(item);
      });
  }

  function resizeCanvas() {
    const rect = canvas.getBoundingClientRect();
    state.dpr = Math.min(window.devicePixelRatio || 1, 2);
    state.width = Math.max(320, Math.round(rect.width));
    state.height = Math.max(420, Math.round(rect.height));
    canvas.width = Math.round(state.width * state.dpr);
    canvas.height = Math.round(state.height * state.dpr);
    context.setTransform(state.dpr, 0, 0, state.dpr, 0, 0);
    draw();
  }

  function projected(record) {
    const padding = 24;
    const width = Math.max(1, state.bounds.maxX - state.bounds.minX);
    const height = Math.max(1, state.bounds.maxY - state.bounds.minY);
    return {
      x: padding + ((record.x - state.bounds.minX) / width) * (state.width - 2 * padding),
      y: state.height - padding -
        ((record.y - state.bounds.minY) / height) * (state.height - 2 * padding)
    };
  }

  function draw() {
    if (!state.bounds || !context) return;
    context.clearRect(0, 0, state.width, state.height);
    context.fillStyle = getComputedStyle(canvas).backgroundColor;
    context.fillRect(0, 0, state.width, state.height);
    state.visible.forEach((record) => {
      const point = projected(record);
      const selected = state.selected && record.identifier === state.selected.identifier;
      const hovered = state.hovered && record.identifier === state.hovered.identifier;
      context.beginPath();
      context.arc(point.x, point.y, selected ? 6 : hovered ? 5 : 2.6, 0, Math.PI * 2);
      context.fillStyle = pointColor(record);
      context.globalAlpha = selected || hovered ? 1 : 0.72;
      context.fill();
      if (selected) {
        context.lineWidth = 2;
        context.strokeStyle = "#111827";
        context.stroke();
      }
    });
    context.globalAlpha = 1;
  }

  function nearestPoint(event) {
    const rect = canvas.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;
    let closest = null;
    let closestDistance = 144;
    state.visible.forEach((record) => {
      const point = projected(record);
      const squared = (point.x - x) ** 2 + (point.y - y) ** 2;
      if (squared < closestDistance) {
        closest = record;
        closestDistance = squared;
      }
    });
    return closest;
  }

  function selectRecord(record, updateUrl = true) {
    state.selected = record;
    selection.replaceChildren();
    const heading = document.createElement("h2");
    heading.append(mapRecordLink(record.identifier, record.label));
    const identity = document.createElement("p");
    identity.className = "meta";
    identity.textContent = record.identifier;
    const badges = document.createElement("p");
    badges.className = "map-badges";
    [record.np_pathway.replaceAll("_", " "), record.structure_input]
      .concat(record.fragment_count > 1 ? [`${record.fragment_count} fragments`] : [])
      .forEach((text) => {
        const badge = document.createElement("span");
        badge.className = "pill plain";
        badge.textContent = text;
        badges.append(badge);
      });
    const structure = document.createElement("p");
    const code = document.createElement("code");
    code.textContent = record.canonical_isomeric_smiles;
    structure.append(code);
    const neighborHeading = document.createElement("h3");
    neighborHeading.textContent = "Nearest chemical neighbors";
    const neighborList = document.createElement("ol");
    neighborList.className = "map-neighbors";
    record.neighbors.forEach((neighbor) => {
      const target = state.byId.get(neighbor.identifier);
      const item = document.createElement("li");
      const button = document.createElement(target ? "button" : "span");
      if (target) {
        button.type = "button";
        button.className = "map-neighbor-select";
        button.addEventListener("click", () => selectRecord(target));
      }
      button.textContent = target ? target.label : neighbor.label || neighbor.identifier || "Unnamed compound";
      const distance = document.createElement("span");
      distance.textContent = `distance ${neighbor.distance.toFixed(3)}`;
      item.append(button, distance);
      neighborList.append(item);
    });
    selection.append(heading, identity, badges, structure, neighborHeading, neighborList);
    status.textContent = `Selected ${record.label}; showing ${state.visible.length} points.`;
    if (updateUrl) {
      const url = new URL(window.location.href);
      url.searchParams.set("id", record.identifier);
      history.replaceState(null, "", url);
    }
    draw();
  }

  // Search narrows the table and the list of selectable points. Keep the
  // whole selected pathway on the canvas for context.
  function applySearch() {
    resultLimit = 20;
    const query = search.value.trim().toLocaleLowerCase();
    state.tableRows = query
      ? state.pathwayRows.filter((record) => record.search.includes(query))
      : state.pathwayRows;
    state.plottedMatches = query ? state.tableRows.filter(hasPosition) : state.visible;
    updateResults();
    renderTable();
  }

  function updateResults() {
    results.replaceChildren();
    showMore.hidden = true;
    resultCount.textContent = "";
    if (!search.value.trim()) {
      const item = document.createElement("li");
      item.textContent = "Enter a name, synonym, or identifier.";
      results.append(item);
      return;
    }
    const matches = state.plottedMatches;
    const total = state.tableRows.length;
    const noun = total === 1 ? "compound" : "compounds";
    resultCount.textContent = `${total} matching ${noun} in the table. ` +
      `${matches.length} plotted (${Math.min(matches.length, resultLimit)} listed).`;
    showMore.hidden = matches.length <= resultLimit;
    if (!matches.length) {
      const item = document.createElement("li");
      item.textContent = total ? "See the table below for matches without coordinates." : "No compounds match.";
      results.append(item);
      return;
    }
    matches.slice(0, resultLimit).forEach((record) => {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = record.label;
      button.addEventListener("click", () => selectRecord(record));
      const id = document.createElement("span");
      id.textContent = record.identifier;
      item.append(button, id);
      results.append(item);
    });
  }

  function applyFilters() {
    const selectedClass = classFilter.value;
    state.pathwayRows = state.records.filter(
      (record) => !selectedClass || record.np_pathway === selectedClass
    );
    state.visible = state.pathwayRows.filter(hasPosition);
    if (state.selected && !state.visible.includes(state.selected)) {
      state.selected = null;
      selection.innerHTML = "<h2>Select a compound</h2><p>The previous selection is hidden by the class filter.</p>";
    }
    status.textContent = `Showing ${state.visible.length} of ${state.points.length} plotted compounds.`;
    rebuildLegend();
    applySearch();
    draw();
  }

  function renderTable() {
    if (!table || !table.open) return;
    const rows = document.createDocumentFragment();
    state.tableRows.forEach((record) => {
      const row = document.createElement("tr");
      const name = document.createElement("th");
      name.scope = "row";
      name.append(mapRecordLink(record.identifier, record.label));
      if (!hasPosition(record)) name.append(" (no coordinates)");
      const cells = [record.identifier, record.np_pathway.replaceAll("_", " ").toLowerCase(),
        record.structure_input, String(record.fragment_count)].map((text, index) => {
        const cell = document.createElement("td");
        if (index === 0) cell.className = "mono";
        cell.textContent = text;
        return cell;
      });
      row.append(name, ...cells);
      rows.append(row);
    });
    document.getElementById("map-table-body").replaceChildren(rows);
    document.getElementById("map-table-count").textContent =
      `${state.tableRows.length} of ${state.records.length} table rows · ` +
      `${state.plottedMatches.length} of ${state.points.length} plotted compounds`;
  }

  function showTooltip(event, record) {
    if (!record) {
      tooltip.hidden = true;
      return;
    }
    tooltip.textContent = `${record.label} · ${record.identifier}`;
    const stage = canvas.parentElement.getBoundingClientRect();
    tooltip.style.left = `${event.clientX - stage.left + 12}px`;
    tooltip.style.top = `${event.clientY - stage.top + 12}px`;
    tooltip.hidden = false;
  }

  async function initialize() {
    try {
      const response = await fetch(root.dataset.source);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const artifact = await response.json();
      const aliasesResponse = await fetch(root.dataset.identifiers);
      if (!aliasesResponse.ok) throw new Error(`Identifier index HTTP ${aliasesResponse.status}`);
      const aliases = await aliasesResponse.json();
      state.records = artifact.records;
      const byIdentifier = new Map(Object.entries(aliases));
      state.records.forEach(record => {
        const names = byIdentifier.get(record.identifier) || [];
        record.search = [record.identifier, record.label, record.compound_classes, ...record.synonyms,
          ...names].join("\n").toLocaleLowerCase();
        if (record.identifier) state.byId.set(record.identifier, record);
      });
      state.points = state.records.filter(hasPosition);
      state.bounds = mapBounds(state.points);
      [...new Set(state.records.map((record) => record.np_pathway))]
        .sort()
        .forEach((name) => {
          const option = document.createElement("option");
          option.value = name;
          option.textContent = name.replaceAll("_", " ");
          classFilter.append(option);
        });
      const params = new URL(window.location.href).searchParams;
      const initialQ = params.get("q");
      if (initialQ) search.value = initialQ;
      const initialPathway = params.get("pathway");
      if (initialPathway) classFilter.value = initialPathway;
      const initialColor = params.get("color");
      if (initialColor) colorMode.value = initialColor;
      applyFilters();
      resizeCanvas();
      const requested = params.get("id");
      if (requested && state.byId.has(requested)) selectRecord(state.byId.get(requested), false);
    } catch (error) {
      status.textContent = `Chemical map could not be loaded: ${error.message}`;
      status.classList.add("error");
    }
  }

  function syncUrl() {
    const url = new URL(window.location.href);
    if (search.value.trim()) url.searchParams.set("q", search.value.trim());
    else url.searchParams.delete("q");
    if (classFilter.value) url.searchParams.set("pathway", classFilter.value);
    else url.searchParams.delete("pathway");
    if (colorMode.value && colorMode.value !== "class") url.searchParams.set("color", colorMode.value);
    else url.searchParams.delete("color");
    history.replaceState(null, "", url);
  }

  search.addEventListener("input", () => {
    syncUrl();
    applySearch();
  });
  showMore.addEventListener("click", () => { resultLimit += 20; updateResults(); });
  classFilter.addEventListener("change", () => {
    syncUrl();
    applyFilters();
  });
  colorMode.addEventListener("change", () => {
    syncUrl();
    rebuildLegend();
    draw();
  });
  if (table) table.addEventListener("toggle", renderTable);
  reset.addEventListener("click", () => {
    search.value = "";
    classFilter.value = "";
    colorMode.value = "class";
    // Reset clears the selection with the filter, rather than leaving the
    // panel saying a filter that no longer applies hid it.
    state.selected = null;
    selection.innerHTML = emptySelection;
    const url = new URL(window.location.href);
    url.searchParams.delete("id");
    url.searchParams.delete("q");
    url.searchParams.delete("pathway");
    url.searchParams.delete("color");
    history.replaceState(null, "", url);
    applyFilters();
  });
  canvas.addEventListener("click", (event) => {
    const record = nearestPoint(event);
    if (record) selectRecord(record);
  });
  canvas.addEventListener("pointermove", (event) => {
    state.hovered = nearestPoint(event);
    canvas.style.cursor = state.hovered ? "pointer" : "default";
    showTooltip(event, state.hovered);
    draw();
  });
  canvas.addEventListener("pointerleave", () => {
    state.hovered = null;
    tooltip.hidden = true;
    draw();
  });
  new ResizeObserver(resizeCanvas).observe(canvas);
  initialize();
})();
