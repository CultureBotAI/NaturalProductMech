// Both the corpus and filing-pathway pages use this signed record profile.
var panel = document.getElementById('content-filters');
var controls = panel ? Array.from(panel.querySelectorAll('[data-content-filter]')) : [];
var facets = panel && globalThis.MechContentFacets &&
  globalThis.MechContentFacets.create(JSON.parse(panel.dataset.profile));
if (panel) {
  panel.hidden = !facets;
  document.getElementById('content-unavailable').hidden = Boolean(facets);
  var labels = JSON.parse(panel.dataset.labels);
  var initial = new URLSearchParams(window.location.search);
  controls.forEach(function (control) {
    var value = initial.get(control.name);
    if (Object.hasOwn(labels, value)) {
      control.value = value;
      if (control.selectedIndex < 0) control.add(new Option(labels[value] + ' (0)', value, false, true));
      panel.open = true;
    }
  });
}
function matchContent() {
  return facets && facets.matching(Object.fromEntries(
    controls.map(function (control) { return [control.dataset.contentFilter, control.value]; })
  ));
}
function rememberContent(url) {
  controls.forEach(function (control) {
    if (control.value) url.searchParams.set(control.name, control.value);
    else url.searchParams.delete(control.name);
  });
}
