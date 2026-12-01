// XSD Creator and Validator, web interface. No framework, no build step.
const $ = id => document.getElementById(id);

// ---- appearance -----------------------------------------------------------
const schemes = ['system', 'light', 'dark'];
const icons = {
  system: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/></svg>',
  light: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
  dark: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>',
};
let scheme = localStorage.getItem('xsd-color-scheme') || 'system';
const applyScheme = () => {
  const dark = scheme === 'dark' || (scheme === 'system' && matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  $('scheme').innerHTML = icons[scheme];
  $('scheme').title = $('scheme').ariaLabel = `Appearance: ${scheme}`;
};
$('scheme').addEventListener('click', () => {
  scheme = schemes[(schemes.indexOf(scheme) + 1) % schemes.length];
  localStorage.setItem('xsd-color-scheme', scheme);
  applyScheme();
});
applyScheme();

// ---- tabs -----------------------------------------------------------------
const tabs = ['generate', 'validate'];
const showTab = name => {
  for (const t of tabs) {
    $(`tab-${t}`).setAttribute('aria-selected', String(t === name));
    $(`panel-${t}`).hidden = t !== name;
  }
};
tabs.forEach(t => $(`tab-${t}`).addEventListener('click', () => showTab(t)));

// ---- file input and drag & drop ------------------------------------------
// Name of the XML the schema was generated from, for the download name.
let sourceName = 'schema';
const remember = (target, file) => {
  if (target === 'gen-xml') sourceName = file.name.replace(/\.[^.]+$/, '') || 'schema';
};
document.querySelectorAll('input[type=file]').forEach(input =>
  input.addEventListener('change', async () => {
    const file = input.files?.[0];
    if (file) {
      $(input.dataset.target).value = await file.text();
      remember(input.dataset.target, file);
    }
    input.value = '';
  })
);
document.querySelectorAll('.drop').forEach(area => {
  area.addEventListener('dragover', e => { e.preventDefault(); area.classList.add('dragging'); });
  area.addEventListener('dragleave', () => area.classList.remove('dragging'));
  area.addEventListener('drop', async e => {
    e.preventDefault();
    area.classList.remove('dragging');
    const file = e.dataTransfer?.files?.[0];
    if (file) {
      area.value = await file.text();
      remember(area.id, file);
    }
  });
});

// ---- helpers --------------------------------------------------------------
const post = async (path, fields) => {
  const body = new FormData();
  for (const [k, v] of Object.entries(fields)) body.append(k, v);
  const res = await fetch(path, { method: 'POST', body });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map(d => d.msg).join('; ') : data.detail;
    throw new Error(detail || `${res.status} ${res.statusText}`);
  }
  return data;
};

const escape = s => s.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
// Minimal XML highlighting: tag names, attribute names and values.
const highlight = xml =>
  escape(xml).replace(/(&lt;\/?)([\w:.-]+)((?:\s+[\w:.-]+=&quot;[^&]*?&quot;)*)(\s*\/?&gt;)/g, (_, open, tag, attrs, close) =>
    `${open}<span class="tok-tag">${tag}</span>${attrs.replace(/([\w:.-]+)=(&quot;[^&]*?&quot;)/g, '<span class="tok-attr">$1</span>=<span class="tok-val">$2</span>')}${close}`
  );

// ---- generate -------------------------------------------------------------
let lastXsd = '';
const genButtons = ['gen-copy', 'gen-download', 'gen-to-validate'];
$('gen-run').addEventListener('click', async () => {
  const xml = $('gen-xml').value.trim();
  if (!xml) { $('gen-status').textContent = 'Paste or open an XML file first.'; return; }
  $('gen-run').disabled = true;
  $('gen-status').textContent = 'Generating…';
  try {
    const { xsd } = await post('/api/generate', { xml_text: xml, strict: $('gen-strict').checked });
    lastXsd = xsd;
    $('gen-out').innerHTML = highlight(xsd);
    $('gen-status').textContent = `${xsd.split('\n').length - 1} lines · ${$('gen-strict').checked ? 'typed values' : 'all values xs:string'}`;
    genButtons.forEach(id => ($(id).disabled = false));
  } catch (err) {
    lastXsd = '';
    $('gen-out').innerHTML = `<span class="placeholder">${escape(err.message)}</span>`;
    $('gen-status').textContent = 'No schema generated.';
    genButtons.forEach(id => ($(id).disabled = true));
  } finally {
    $('gen-run').disabled = false;
  }
});
$('gen-copy').addEventListener('click', async () => {
  await navigator.clipboard.writeText(lastXsd);
  $('gen-status').textContent = 'Copied to the clipboard.';
});
$('gen-download').addEventListener('click', () => {
  const url = URL.createObjectURL(new Blob([lastXsd], { type: 'application/xml' }));
  Object.assign(document.createElement('a'), { href: url, download: `${sourceName}.xsd` }).click();
  URL.revokeObjectURL(url);
});
$('gen-to-validate').addEventListener('click', () => {
  $('val-xml').value = $('gen-xml').value;
  $('val-xsd').value = lastXsd;
  showTab('validate');
  $('val-run').focus();
});

// ---- validate -------------------------------------------------------------
const jumpTo = (line, column) => {
  const area = $('val-xml');
  const lines = area.value.split('\n');
  const offset = lines.slice(0, line - 1).reduce((n, l) => n + l.length + 1, 0) + Math.max(0, column - 1);
  area.focus();
  area.setSelectionRange(offset, offset);
  area.scrollTop = (line - 3) * 20;
};
$('val-run').addEventListener('click', async () => {
  const summary = $('val-summary');
  const list = $('val-issues');
  list.innerHTML = '';
  summary.className = 'summary';
  summary.textContent = 'Validating…';
  try {
    const result = await post('/api/validate', { xml_text: $('val-xml').value, xsd_text: $('val-xsd').value });
    if (result.valid) {
      summary.classList.add('ok');
      summary.textContent = 'Valid: the document matches the schema.';
      return;
    }
    summary.classList.add('bad');
    summary.textContent = `Invalid: ${result.issues.length} ${result.issues.length === 1 ? 'problem' : 'problems'}`;
    for (const issue of result.issues) {
      const li = document.createElement('li');
      const pos = document.createElement('button');
      pos.className = 'pos';
      pos.textContent = `L${issue.line}:${issue.column}`;
      pos.title = 'Show in the XML';
      pos.addEventListener('click', () => jumpTo(issue.line, issue.column));
      const msg = document.createElement('span');
      msg.textContent = issue.message;
      li.append(pos, msg);
      list.append(li);
    }
  } catch (err) {
    summary.classList.add('bad');
    summary.textContent = err.message;
  }
});
