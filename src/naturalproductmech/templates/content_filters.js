// Native form state survives an unavailable optional renderer or a missing control.
var contentProfile = {{ profile | tojson }};
var stateLabels = {{ state_labels | tojson }};
var featureKeys = contentProfile.features.map(feature => feature.key);
var selectedContent = new Map();
var panel = document.getElementById('content-filters');
var unavailableNote = document.getElementById('content-unavailable');
var controls = panel ? Array.from(panel.querySelectorAll('[data-content-filter]')) : [];
var counts;
var contentUnavailable = false;
var facets = readContent();
if (panel) panel.hidden = !facets;

function readContent() {
  if (!panel || controls.length !== featureKeys.length || !featureKeys.every(key =>
    controls.some(control => control.dataset.contentFilter === key))) return null;
  try {
    var reader = globalThis.MechContentFacets.create(contentProfile);
    try {
      counts = reader.counts(rows.map(row => row.dataset.contentVector));
    } catch {
      var valid = reader.matching({});
      rows.forEach(function (row) {
        try { valid(row.dataset.contentVector); }
        catch { row.querySelector('.mech-content-strip')?.replaceWith('Content assessment unavailable'); }
      });
      return null;
    }
    return reader;
  } catch { return null; }
}

function restoreContent() {
  selectedContent.clear();
  var params = new URLSearchParams(globalThis.location?.search || '');
  featureKeys.forEach(function (key) {
    var state = params.get('content-' + key);
    if (state) selectedContent.set(key, state);
  });
  controls.forEach(function (control) {
    var key = control.dataset.contentFilter;
    var state = selectedContent.get(key) || '';
    control.value = state;
    if (control.selectedIndex < 0) {
      var known = Object.hasOwn(stateLabels, state);
      var label = known ? stateLabels[state] : 'Unsupported content state';
      label += facets && known ? ' (' + counts[key][state] + ')' : ' (count unavailable)';
      var option = new Option(label, state, false, true);
      option.dataset.bookmark = '';
      control.add(option);
    }
    if (state) panel.open = true;
  });
}
restoreContent();

controls.forEach(function (control) {
  control.addEventListener('change', function () {
    var key = control.dataset.contentFilter;
    if (control.value) selectedContent.set(key, control.value);
    else selectedContent.delete(key);
  });
});

function matchContent() {
  controls.forEach(function (control) {
    control.querySelectorAll('option[data-bookmark]:not(:checked)').forEach(option => option.remove());
  });
  contentUnavailable = selectedContent.size > 0 && (!facets ||
    Array.from(selectedContent.values()).some(state => !Object.hasOwn(stateLabels, state)));
  if (unavailableNote) {
    unavailableNote.hidden = Boolean(facets) && !contentUnavailable;
    unavailableNote.textContent = contentUnavailable
      ? 'Results for the selected content filters are unavailable. Reload to retry or reset the filters to browse all records.'
      : 'Content filters are unavailable. Search and other filters are available.';
  }
  if (contentUnavailable) return () => false;
  return selectedContent.size ? facets.matching(Object.fromEntries(selectedContent)) : null;
}
function resetContent() {
  selectedContent.clear();
  controls.forEach(function (control) { control.value = ''; });
}
function rememberContent(url) {
  featureKeys.forEach(function (key) {
    if (selectedContent.has(key)) url.searchParams.set('content-' + key, selectedContent.get(key));
    else url.searchParams.delete('content-' + key);
  });
}
