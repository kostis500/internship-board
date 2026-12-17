// Internship Board: one page, built from data.json. Markup is made with DOM calls, never innerHTML,
// because titles and locations come from employer feeds.

const PAGE = 60;

// Quick toggles narrow the list together: Remote + Under 18 shows only listings that are both.
const TOGGLES = [
  { id: 'remote', label: 'Remote', test: (item) => item.remote },
  { id: 'teen', label: 'Under 18', test: (item) => item.teen },
  { id: 'teen-software', label: 'Under-18 software', test: (item) => item.teenSoftware },
  { id: 'simulations', label: 'Job simulations', test: (item) => item.simulation },
  { id: 'new', label: 'New this week', test: (item) => item.fresh },
];
// Inside one group any picked value may match; across groups every group must match.
const GROUPS = [
  { id: 'type', param: 'role', label: 'Role' },
  { id: 'region', param: 'region', label: 'Region' },
  { id: 'level', param: 'level', label: 'Level' },
  { id: 'field', param: 'industry', label: 'Industry' },
];

const $ = (selector) => document.querySelector(selector);
const els = {
  q: $('#q'), toggles: $('#toggles'), filtersBtn: $('#filters-btn'), panel: $('#panel'), groups: $('#groups'),
  org: $('#org'), stats: $('#stats'), closing: $('#closing'), cards: $('#cards'), count: $('#count'),
  active: $('#active'), clear: $('#clear'), rows: $('#rows'), empty: $('#empty'), more: $('#more'),
  theme: $('#theme'), board: $('#board'),
};
const state = { q: '', show: new Set(), type: new Set(), region: new Set(), level: new Set(), field: new Set(), org: '', shown: PAGE };
const labels = { type: new Map(), region: new Map(), level: new Map(), field: new Map() };
const buttons = { show: new Map(), type: new Map(), region: new Map(), level: new Map(), field: new Map() };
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

const slug = (text) => fold(text).replace(/&/g, 'and').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

function toItems(data) {
  const roles = data.roles.map((role) => ({
    kind: 'role',
    org: role.org,
    title: role.title,
    url: role.locations[0].url,
    field: [slug(role.field)],
    fieldName: role.field,
    type: role.types,
    region: role.regions,
    level: role.levels,
    locations: role.locations,
    remote: role.remote,
    fresh: role.new,
    teen: role.highSchool,
    teenSoftware: role.highSchool && role.types.includes('software'),
    recheck: role.recheck,
    added: role.added,
  }));
  const programs = data.programs
    .filter((program) => daysUntil(program.deadline || program.reviewBy) >= 0)
    .map((program) => ({
      kind: 'program',
      org: program.org,
      title: program.title,
      url: program.url,
      field: ['programs'],
      fieldName: 'Programs',
      topic: program.field,
      type: program.types,
      region: program.regions,
      level: program.levels,
      locations: [{ name: program.location }],
      remote: program.remote,
      fresh: false,
      teen: program.under18,
      teenSoftware: program.teenSoftware,
      simulation: program.simulation,
      ages: program.ages,
      eligibility: program.eligibility,
      eligibilityUrl: program.eligibilityUrl,
      format: program.format,
      season: program.season,
      deadline: program.deadline,
      note: program.note,
      details: program.details,
    }));
  const all = [...roles, ...programs];
  for (const item of all) {
    item.haystack = fold([item.org, item.title, item.fieldName, item.topic, item.format, item.season, ...item.locations.map((l) => l.name),
      ...item.type.map((key) => labels.type.get(key)), ...item.region.map((key) => labels.region.get(key)),
      item.remote ? 'remote' : '', item.teen ? 'high school under 18' : ''].filter(Boolean).join(' '));
  }
  return all.sort((a, b) => Number(b.fresh) - Number(a.fresh)
    || a.org.localeCompare(b.org, 'en', { sensitivity: 'base' })
    || a.title.localeCompare(b.title, 'en', { sensitivity: 'base' }));
}

// `skip` leaves one filter out, so each button can count what picking it would give.
function matches(item, terms, skip) {
  for (const toggle of TOGGLES) {
    if (skip !== toggle.id && state.show.has(toggle.id) && !toggle.test(item)) return false;
  }
  for (const group of GROUPS) {
    const picked = state[group.id];
    if (skip !== group.id && picked.size && !item[group.id].some((key) => picked.has(key))) return false;
  }
  if (skip !== 'org' && state.org && item.org !== state.org) return false;
  return terms.every((word) => item.haystack.includes(word));
}

const words = () => fold(state.q).split(/\s+/).filter(Boolean);
const activeCount = () => state.show.size + GROUPS.reduce((sum, group) => sum + state[group.id].size, 0) + (state.org ? 1 : 0);

// ------------------------------------------------------------------ url

function readUrl() {
  const params = new URLSearchParams(location.search);
  const list = (name, known) => new Set((params.get(name) || '').split(',').filter((key) => known.has(key)));
  state.q = params.get('q') || '';
  state.show = list('show', new Set(TOGGLES.map((toggle) => toggle.id)));
  for (const group of GROUPS) state[group.id] = list(group.param, labels[group.id]);
  state.org = update.orgs.includes(params.get('company')) ? params.get('company') : '';
}

function writeUrl() {
  const params = new URLSearchParams();
  if (state.q) params.set('q', state.q);
  if (state.show.size) params.set('show', [...state.show].join(','));
  for (const group of GROUPS) if (state[group.id].size) params.set(group.param, [...state[group.id]].join(','));
  if (state.org) params.set('company', state.org);
  const query = params.toString().replace(/%2C/g, ',');
  history.replaceState(null, '', query ? `?${query}` : location.pathname);
}

// ------------------------------------------------------------------ render

function renderStats(data) {
  const roles = items.filter((item) => item.kind === 'role');
  const real = items.filter((item) => !item.simulation); // job simulations are practice, not openings
  const stat = (label, value) => h('div', null, h('dt', null, label), h('dd', null, value));
  els.stats.replaceChildren(
    stat('Listings', real.length.toLocaleString('en-US')),
    stat('Organizations', String(new Set(real.map((item) => item.org)).size)),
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
        item.teen ? h('span', { class: 'chip chip--teen' }, item.eligibility || `Ages ${item.ages}`) : null,
        h('span', { class: 'chip' }, item.locations[0].name)),
      h('div', { class: 'card__when' }, h('b', null, longDate(item.deadline)), h('span', { class: 'card__left' }, leftText(days))),
      h('div', { class: 'weeks', 'aria-hidden': 'true' },
        Array.from({ length: 16 }, (_, i) => h('i', { class: i < weeks ? 'on' : null }))),
    );
  }));
}

function pick(set, key) {
  if (set.has(key)) set.delete(key); else set.add(key);
  state.shown = PAGE;
  update();
}

function toggleButton(label, onclick) {
  const count = h('span', { class: 'n' });
  const button = h('button', { type: 'button', class: 'tog', 'aria-pressed': 'false', onclick },
    h('i', { class: 'tick', 'aria-hidden': 'true' }), label, count);
  button.count = count;
  return button;
}

// Buttons are made once and only their state changes, so keyboard focus stays put while filtering.
function buildFilters() {
  els.toggles.replaceChildren(...TOGGLES.map((toggle) => {
    const button = toggleButton(toggle.label, () => pick(state.show, toggle.id));
    buttons.show.set(toggle.id, button);
    return button;
  }));
  els.groups.replaceChildren(...GROUPS.map((group) => {
    const row = h('div', { class: 'chips', role: 'group', 'aria-labelledby': `g-${group.id}` },
      [...labels[group.id]].map(([key, label]) => {
        const button = toggleButton(label, () => pick(state[group.id], key));
        buttons[group.id].set(key, button);
        return button;
      }));
    return h('div', { class: 'group' }, h('span', { class: 'group__label', id: `g-${group.id}` }, group.label), row);
  }));
}

function paintButton(button, on, count) {
  button.setAttribute('aria-pressed', String(on));
  button.count.textContent = count.toLocaleString('en-US');
  button.disabled = !on && count === 0;
  button.hidden = button.dataset.hideEmpty === 'yes' && count === 0 && !on;
}

function renderFilters(terms) {
  for (const toggle of TOGGLES) {
    const count = items.filter((item) => toggle.test(item) && matches(item, terms, toggle.id)).length;
    const button = buttons.show.get(toggle.id);
    if (toggle.id === 'new') button.dataset.hideEmpty = 'yes';
    paintButton(button, state.show.has(toggle.id), count);
  }
  for (const group of GROUPS) {
    const counts = new Map();
    for (const item of items) {
      if (!matches(item, terms, group.id)) continue;
      for (const key of item[group.id]) counts.set(key, (counts.get(key) || 0) + 1);
    }
    for (const [key, button] of buttons[group.id]) paintButton(button, state[group.id].has(key), counts.get(key) || 0);
  }

  const orgCounts = new Map();
  for (const item of items) if (matches(item, terms, 'org')) orgCounts.set(item.org, (orgCounts.get(item.org) || 0) + 1);
  els.org.replaceChildren(
    h('option', { value: '' }, 'All companies'),
    ...update.orgs.map((name) => h('option', { value: name }, `${name} (${orgCounts.get(name) || 0})`)),
  );
  els.org.value = state.org;
  els.org.classList.toggle('is-set', Boolean(state.org));

  const n = activeCount();
  els.filtersBtn.querySelector('.n').textContent = n ? String(n) : '';
}

// What is switched on, as removable chips under the search, so it stays visible with the panel closed.
function renderActive() {
  const chip = (label, off) => h('button', { type: 'button', class: 'pill', onclick: off, 'aria-label': `Remove ${label}` },
    label, h('span', { 'aria-hidden': 'true' }, '×'));
  const pills = [];
  for (const toggle of TOGGLES) if (state.show.has(toggle.id)) pills.push(chip(toggle.label, () => pick(state.show, toggle.id)));
  for (const group of GROUPS) {
    for (const key of state[group.id]) pills.push(chip(labels[group.id].get(key), () => pick(state[group.id], key)));
  }
  if (state.org) pills.push(chip(state.org, () => { state.org = ''; state.shown = PAGE; update(); }));
  els.active.replaceChildren(...pills);
  els.active.hidden = pills.length === 0;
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
    if (item.format) chips.push(h('span', { class: 'chip' }, item.format));
    if (item.ages !== '—') {
      const eligibility = item.eligibility || `Ages ${item.ages}`;
      const props = { class: `chip${item.teen ? ' chip--teen' : ''}` };
      chips.push(item.eligibilityUrl
        ? h('a', { ...props, href: item.eligibilityUrl, target: '_blank', rel: 'noopener' }, eligibility)
        : h('span', props, eligibility));
    }
    chips.push(h('span', { class: 'chip' }, item.season));
    if (item.deadline) {
      const days = daysUntil(item.deadline);
      chips.push(h('span', { class: `chip chip--date${days <= 14 ? ' chip--warn' : ''}` }, `Closes ${shortDate(item.deadline)}`));
    } else if (item.note) {
      chips.push(h('span', { class: 'chip' }, item.note));
    }
  } else {
    if (item.teen) chips.push(h('span', { class: 'chip chip--teen' }, 'High school'));
    if (item.level.includes('phd') && !item.level.includes('undergrad')) chips.push(h('span', { class: 'chip' }, 'PhD'));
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

  renderFilters(terms);
  renderActive();

  els.rows.replaceChildren(...visible.map(row));
  els.empty.hidden = found.length > 0;
  els.more.hidden = found.length <= visible.length;
  els.more.textContent = `Show ${Math.min(PAGE, found.length - visible.length)} more`;

  const filtered = Boolean(state.q || activeCount());
  els.count.replaceChildren(filtered
    ? h('span', null, h('b', null, plural(found.length, 'listing')), ` match${found.length === 1 ? 'es' : ''}`)
    : h('span', null, h('b', null, plural(found.length, 'listing')), ', newest first, then A to Z by company'));
  els.clear.hidden = !filtered;
  writeUrl();
}

// ------------------------------------------------------------------ wiring

function setPanel(open) {
  els.panel.hidden = !open;
  els.filtersBtn.setAttribute('aria-expanded', String(open));
}

function wire() {
  let timer;
  els.q.value = state.q;
  els.q.addEventListener('input', () => {
    clearTimeout(timer);
    timer = setTimeout(() => { state.q = els.q.value.trim(); state.shown = PAGE; update(); }, 120);
  });
  els.org.addEventListener('change', () => { state.org = els.org.value; state.shown = PAGE; update(); });
  els.filtersBtn.addEventListener('click', () => {
    const open = els.panel.hidden;
    setPanel(open);
    if (open && els.board.getBoundingClientRect().top < 0) els.board.scrollIntoView({ block: 'start' });
  });
  els.more.addEventListener('click', () => {
    const first = els.rows.children.length;
    state.shown += PAGE;
    update();
    els.rows.children[first]?.querySelector('a')?.focus({ preventScroll: true });
  });
  els.clear.addEventListener('click', () => {
    state.q = '';
    state.org = '';
    state.shown = PAGE;
    state.show.clear();
    for (const group of GROUPS) state[group.id].clear();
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
    for (const [key, label] of data.facets.types) labels.type.set(key, label);
    for (const [key, label] of data.facets.regions) labels.region.set(key, label);
    for (const [key, label] of data.facets.levels) labels.level.set(key, label);
    for (const name of data.fields) labels.field.set(slug(name), name);
    items = toItems(data);
    if (items.some((item) => item.kind === 'program')) labels.field.set('programs', 'Programs');
    for (const group of GROUPS) {
      for (const key of labels[group.id].keys()) {
        if (!items.some((item) => item[group.id].includes(key))) labels[group.id].delete(key);
      }
    }
    update.orgs = [...new Set(items.map((item) => item.org))].sort((a, b) => a.localeCompare(b, 'en', { sensitivity: 'base' }));
    readUrl();
    // Filters start open on wide screens, where there is room, and open from a button on phones.
    setPanel(matchMedia('(min-width: 761px)').matches);
    buildFilters();
    renderStats(data);
    renderCards();
    wire();
    update();
  })
  .catch((error) => {
    console.error(error);
    els.count.textContent = 'The listings could not be loaded. Refresh the page to try again.';
  });
