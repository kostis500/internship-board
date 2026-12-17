// Internship Board: one page, built from data.json. Markup is made with DOM calls, never innerHTML,
// because titles and locations come from employer feeds.

const PAGE = 60;
const MODES = [
  { id: 'all', label: 'All' },
  { id: 'remote', label: 'Remote' },
  { id: 'new', label: 'New this week' },
  { id: 'teen', label: 'Under 18' },
];

const $ = (selector) => document.querySelector(selector);
const els = {
  q: $('#q'), modes: $('#modes'), field: $('#field'), org: $('#org'), stats: $('#stats'),
  closing: $('#closing'), cards: $('#cards'), count: $('#count'), clear: $('#clear'),
  rows: $('#rows'), empty: $('#empty'), more: $('#more'), theme: $('#theme'),
};
const state = { q: '', mode: 'all', field: '', org: '', shown: PAGE };
let items = [];

function h(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value == null || value === false) continue;
    if (key === 'class') node.className = value;
    else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? '' : value);
  }
  for (const child of children.flat()) {
    if (child == null || child === false) continue;
    node.append(child instanceof Node ? child : String(child));
  }
  return node;
}

const fold = (text) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
const plural = (n, word) => `${n.toLocaleString('en-US')} ${word}${n === 1 ? '' : 's'}`;
const today = (() => { const d = new Date(); return Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()); })();
const daysUntil = (iso) => Math.round((Date.parse(iso) - today) / 86400000);
const longDate = (iso) => new Date(iso + 'T00:00:00Z').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' });
const shortDate = (iso) => new Date(iso + 'T00:00:00Z').toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });

function leftText(days) {
  if (days === 0) return 'closes today';
  if (days === 1) return '1 day left';
  return `${days} days left`;
}

// ------------------------------------------------------------------ data

function toItems(data) {
  const roles = data.roles.map((role) => ({
    kind: 'role',
    org: role.org,
    title: role.title,
    url: role.locations[0].url,
    field: role.field,
    locations: role.locations,
    remote: role.remote,
    fresh: role.new,
    teen: role.highSchool,
    recheck: role.recheck,
    added: role.added,
  }));
  const programs = data.programs
    .filter((program) => !program.deadline || daysUntil(program.deadline) >= 0)
    .map((program) => ({
      kind: 'program',
      org: program.org,
      title: program.title,
      url: program.url,
      field: 'Programs',
      topic: program.field,
      locations: [{ name: program.location }],
      remote: false,
      fresh: false,
      teen: program.under18,
      ages: program.ages,
      season: program.season,
      deadline: program.deadline,
      note: program.note,
      details: program.details,
    }));
  const all = [...roles, ...programs];
  for (const item of all) {
    item.haystack = fold([item.org, item.title, item.field, item.topic, item.season, ...item.locations.map((l) => l.name),
      item.remote ? 'remote' : '', item.teen ? 'high school under 18' : ''].filter(Boolean).join(' '));
  }
  return all.sort((a, b) => Number(b.fresh) - Number(a.fresh)
    || a.org.localeCompare(b.org, 'en', { sensitivity: 'base' })
    || a.title.localeCompare(b.title, 'en', { sensitivity: 'base' }));
}

function matches(item, words, ignore) {
  if (ignore !== 'mode') {
    if (state.mode === 'remote' && !item.remote) return false;
    if (state.mode === 'new' && !item.fresh) return false;
    if (state.mode === 'teen' && !item.teen) return false;
  }
  if (ignore !== 'field' && state.field && item.field !== state.field) return false;
  if (ignore !== 'org' && state.org && item.org !== state.org) return false;
  return words.every((word) => item.haystack.includes(word));
}

const words = () => fold(state.q).split(/\s+/).filter(Boolean);

// ------------------------------------------------------------------ url

function readUrl() {
  const params = new URLSearchParams(location.search);
  state.q = params.get('q') || '';
  state.mode = MODES.some((mode) => mode.id === params.get('show')) ? params.get('show') : 'all';
  state.field = params.get('field') || '';
  state.org = params.get('company') || '';
}

function writeUrl() {
  const params = new URLSearchParams();
  if (state.q) params.set('q', state.q);
  if (state.mode !== 'all') params.set('show', state.mode);
  if (state.field) params.set('field', state.field);
  if (state.org) params.set('company', state.org);
  const query = params.toString();
  history.replaceState(null, '', query ? `?${query}` : location.pathname);
}

// ------------------------------------------------------------------ render

function renderStats(data) {
  const roles = items.filter((item) => item.kind === 'role');
  const stat = (label, value) => h('div', null, h('dt', null, label), h('dd', null, value));
  els.stats.replaceChildren(
    stat('Open internships', items.length.toLocaleString('en-US')),
    stat('Organizations', String(data.organizations)),
    stat('Remote', String(roles.filter((item) => item.remote).length)),
    stat('Updated', shortDate(data.updated)),
  );
}

function renderCards() {
  const programs = items
    .filter((item) => item.kind === 'program' && item.deadline)
    .sort((a, b) => a.deadline.localeCompare(b.deadline))
    .slice(0, 8);
  els.closing.hidden = programs.length === 0;
  els.cards.replaceChildren(...programs.map((item) => {
    const days = daysUntil(item.deadline);
    const weeks = Math.min(Math.ceil(days / 7), 16);
    return h('li', { class: `card${days <= 14 ? ' is-soon' : ''}` },
      h('span', { class: 'card__org' }, item.org),
      h('a', { href: item.url, target: '_blank', rel: 'noopener' }, item.title),
      h('div', { class: 'card__tags' },
        item.teen ? h('span', { class: 'chip chip--teen' }, `Ages ${item.ages}`) : null,
        h('span', { class: 'chip' }, item.locations[0].name)),
      h('div', { class: 'card__when' }, h('b', null, longDate(item.deadline)), h('span', { class: 'card__left' }, leftText(days))),
      h('div', { class: 'weeks', 'aria-hidden': 'true' },
        Array.from({ length: 16 }, (_, i) => h('i', { class: i < weeks ? 'on' : null }))),
    );
  }));
}

function renderModes() {
  const terms = words();
  const live = MODES.filter((mode) => mode.id !== 'new' || items.some((item) => item.fresh));
  els.modes.replaceChildren(...live.map((mode) => {
    const saved = state.mode;
    state.mode = mode.id;
    const count = items.filter((item) => matches(item, terms)).length;
    state.mode = saved;
    return h('button', {
      type: 'button',
      'aria-pressed': String(state.mode === mode.id),
      onclick: () => { state.mode = mode.id; state.shown = PAGE; update(); },
    }, mode.label, h('span', null, count.toLocaleString('en-US')));
  }));
}

function fillSelect(select, values, value, all) {
  const terms = words();
  const key = select === els.field ? 'field' : 'org';
  const counts = new Map();
  for (const item of items) {
    if (matches(item, terms, key)) counts.set(item[key], (counts.get(item[key]) || 0) + 1);
  }
  select.replaceChildren(
    h('option', { value: '' }, all),
    ...values.map((name) => h('option', { value: name, selected: name === value }, `${name} (${counts.get(name) || 0})`)),
  );
  select.value = value;
  select.classList.toggle('is-set', Boolean(value));
}

function where(item) {
  if (item.locations.length === 1) return item.locations[0].name;
  return item.locations.flatMap((loc, i) => [
    i ? ' · ' : null,
    h('a', { href: loc.url, target: '_blank', rel: 'noopener' }, loc.name),
  ]);
}

function row(item) {
  const chips = [];
  if (item.fresh) chips.push(h('span', { class: 'chip chip--new' }, 'New'));
  if (item.remote) chips.push(h('span', { class: 'chip chip--remote' }, 'Remote'));
  if (item.kind === 'program') {
    if (item.ages !== '—') chips.push(h('span', { class: `chip${item.teen ? ' chip--teen' : ''}` }, `Ages ${item.ages}`));
    chips.push(h('span', { class: 'chip' }, item.season));
    if (item.deadline) {
      const days = daysUntil(item.deadline);
      chips.push(h('span', { class: `chip chip--date${days <= 14 ? ' chip--warn' : ''}` }, `Closes ${shortDate(item.deadline)}`));
    } else if (item.note) {
      chips.push(h('span', { class: 'chip' }, item.note));
    }
  } else {
    if (item.teen) chips.push(h('span', { class: 'chip chip--teen' }, 'High school'));
    if (item.recheck) chips.push(h('span', { class: 'chip chip--warn' }, 'Recheck posting'));
  }
  return h('li', { class: 'row' },
    h('span', { class: 'row__org' }, item.org),
    h('div', { class: 'row__main' },
      h('a', { class: 'row__title', href: item.url, target: '_blank', rel: 'noopener' }, item.title),
      chips.length || item.details
        ? h('div', { class: 'row__sub' }, chips, item.details ? h('span', { class: 'row__note' }, item.details) : null)
        : null),
    h('span', { class: 'row__where' }, where(item)),
  );
}

function update() {
  const terms = words();
  const found = items.filter((item) => matches(item, terms));
  const visible = found.slice(0, state.shown);

  renderModes();
  fillSelect(els.field, update.fields, state.field, 'All fields');
  fillSelect(els.org, update.orgs, state.org, 'All companies');

  els.rows.replaceChildren(...visible.map(row));
  els.empty.hidden = found.length > 0;
  els.more.hidden = found.length <= visible.length;
  els.more.textContent = `Show ${Math.min(PAGE, found.length - visible.length)} more`;

  const filtered = state.q || state.mode !== 'all' || state.field || state.org;
  els.count.replaceChildren(filtered
    ? h('span', null, h('b', null, plural(found.length, 'internship')), ` match${found.length === 1 ? 'es' : ''}`)
    : h('span', null, h('b', null, plural(found.length, 'internship')), ', newest first, then A to Z by company'));
  els.clear.hidden = !filtered;
  writeUrl();
}

// ------------------------------------------------------------------ wiring

function wire() {
  let timer;
  els.q.value = state.q;
  els.q.addEventListener('input', () => {
    clearTimeout(timer);
    timer = setTimeout(() => { state.q = els.q.value.trim(); state.shown = PAGE; update(); }, 120);
  });
  els.field.addEventListener('change', () => { state.field = els.field.value; state.shown = PAGE; update(); });
  els.org.addEventListener('change', () => { state.org = els.org.value; state.shown = PAGE; update(); });
  els.more.addEventListener('click', () => {
    const first = els.rows.children.length;
    state.shown += PAGE;
    update();
    els.rows.children[first]?.querySelector('a')?.focus({ preventScroll: true });
  });
  els.clear.addEventListener('click', () => {
    Object.assign(state, { q: '', mode: 'all', field: '', org: '', shown: PAGE });
    els.q.value = '';
    update();
    els.q.focus();
  });
  document.addEventListener('keydown', (event) => {
    const typing = /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement?.tagName);
    if (event.key === '/' && !typing && !event.metaKey && !event.ctrlKey) {
      event.preventDefault();
      els.q.focus();
      els.q.select();
    } else if (event.key === 'Escape' && document.activeElement === els.q && els.q.value) {
      els.q.value = '';
      state.q = '';
      update();
    }
  });
}

function wireTheme() {
  const set = (dark) => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    els.theme.setAttribute('aria-pressed', String(dark));
  };
  set(document.documentElement.dataset.theme === 'dark');
  els.theme.addEventListener('click', () => {
    const dark = document.documentElement.dataset.theme !== 'dark';
    set(dark);
    try { localStorage.setItem('theme', dark ? 'dark' : 'light'); } catch (e) { /* private mode */ }
  });
}

wireTheme();
fetch('data.json', { cache: 'no-cache' })
  .then((response) => {
    if (!response.ok) throw new Error(response.statusText);
    return response.json();
  })
  .then((data) => {
    items = toItems(data);
    update.fields = [...data.fields, ...(items.some((item) => item.kind === 'program') ? ['Programs'] : [])];
    update.orgs = [...new Set(items.map((item) => item.org))].sort((a, b) => a.localeCompare(b, 'en', { sensitivity: 'base' }));
    readUrl();
    renderStats(data);
    renderCards();
    wire();
    update();
  })
  .catch(() => {
    els.count.textContent = 'The listings could not be loaded. Refresh the page to try again.';
  });
