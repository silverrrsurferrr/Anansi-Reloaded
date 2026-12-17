/* Anansi Reloaded - page logic */
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
let api, S = null, seq = 0, page = 'light', fxGroup = 'All';
const PAGES = {
  light: ['Lighting', 'Live effects rendered in real time and streamed to your keyboard'],
  ind: ['Indicator LEDs', 'Two hidden light zones, unlocked'],
  mac: ['Macro Keys', 'Give M1–M5 and the T1–T7 thumb keys shortcuts, macros, text, media and app launches'],
  lab: ['Key Lab', 'Key tester, rollover test, typing speed and a heatmap of how you type'],
  prof: ['Profiles', 'Lighting setups that switch by hand, by hotkey or by app'],
  dev: ['Device & Onboard', 'Firmware, onboard memory and the raw protocol'],
  set: ['Settings', 'Engine, startup and power behaviour'],
};
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const hex = (r, g, b) => '#' + [r, g, b].map(v => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('');

/* ------------------------------------------------------------ toasts */
function toast(text, kind = 'info', ms = 2600) {
  const t = document.createElement('div');
  t.className = 'toast ' + kind;
  t.innerHTML = `<span class="ti">${kind === 'err' ? '⚠' : kind === 'ok' ? '✓' : '●'}</span><span>${esc(text)}</span>`;
  $('#toasts').appendChild(t);
  setTimeout(() => { t.style.transition = 'opacity .3s'; t.style.opacity = 0; setTimeout(() => t.remove(), 300); }, ms);
}

/* ------------------------------------------------------------ segmented controls */
function segSync(seg) {
  const on = seg.querySelector('button.on'), th = seg.querySelector('.thumb');
  if (!on || !th) return;
  th.style.left = on.offsetLeft + 'px';
  th.style.width = on.offsetWidth + 'px';
}
function segSet(seg, v) { seg.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.v == v)); requestAnimationFrame(() => segSync(seg)); }
function segBind(seg, fn) {
  seg.addEventListener('click', e => { const b = e.target.closest('button'); if (!b || b.disabled) return; segSet(seg, b.dataset.v); fn(b.dataset.v); });
}
window.addEventListener('resize', () => $$('.seg').forEach(segSync));

/* ------------------------------------------------------------ colour picker */
const Picker = (() => {
  const el = $('#picker');
  el.innerHTML = `<div class="sv"><i></i></div><div class="hue"><i></i></div>
    <div class="prow"><div class="prev"></div><input class="hexin" maxlength="7" spellcheck="false"></div>
    <div class="ph">PRESETS</div><div class="presets"></div>`;
  const PRE = ['#ff0000','#ff4000','#ff8000','#ffbf00','#ffff00','#80ff00','#44d62c','#00ff80','#00ffff',
               '#0080ff','#0000ff','#4000ff','#8000ff','#ff00ff','#ff0080','#ffffff','#ffb36b','#000000'];
  el.querySelector('.presets').innerHTML = PRE.map(c => `<i style="background:${c}" data-c="${c}"></i>`).join('');
  let h = 0, s = 1, v = 1, cb = null;
  const sv = el.querySelector('.sv'), hue = el.querySelector('.hue'), inp = el.querySelector('.hexin');
  function toRgb() {
    const f = n => { const k = (n + h * 6) % 6; return v - v * s * Math.max(0, Math.min(k, 4 - k, 1)); };
    return [f(5) * 255, f(3) * 255, f(1) * 255];
  }
  function fromHex(x) {
    const m = /^#?([0-9a-f]{6})$/i.exec(x); if (!m) return false;
    const n = parseInt(m[1], 16), r = (n >> 16) / 255, g = (n >> 8 & 255) / 255, b = (n & 255) / 255;
    const mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn;
    v = mx; s = mx ? d / mx : 0;
    if (d) h = (mx === r ? ((g - b) / d + 6) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4) / 6;
    return true;
  }
  function paint(fromInput) {
    const c = hex(...toRgb());
    sv.style.backgroundColor = `hsl(${h * 360} 100% 50%)`;
    sv.querySelector('i').style.cssText = `left:${s * 100}%;top:${(1 - v) * 100}%`;
    hue.querySelector('i').style.left = h * 100 + '%';
    el.querySelector('.prev').style.background = c;
    if (!fromInput) inp.value = c.toUpperCase();
    return c;
  }
  function emit(fromInput) { const c = paint(fromInput); cb && cb(c); }
  function drag(area, fn) {
    area.addEventListener('pointerdown', e => {
      area.setPointerCapture(e.pointerId);
      const mv = ev => { const r = area.getBoundingClientRect(); fn(Math.max(0, Math.min(1, (ev.clientX - r.left) / r.width)), Math.max(0, Math.min(1, (ev.clientY - r.top) / r.height))); emit(); };
      mv(e);
      area.onpointermove = mv;
      area.onpointerup = () => { area.onpointermove = null; };
    });
  }
  drag(sv, (x, y) => { s = x; v = 1 - y; });
  drag(hue, x => { h = Math.min(x, .999); });
  inp.addEventListener('input', () => { if (fromHex(inp.value.startsWith('#') ? inp.value : '#' + inp.value)) emit(true); });
  el.querySelector('.presets').addEventListener('click', e => { const c = e.target.dataset.c; if (c) { fromHex(c); emit(); } });
  document.addEventListener('pointerdown', e => { if (el.classList.contains('open') && !el.contains(e.target) && !e.target.closest('[data-picker]')) close(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
  function close() { el.classList.remove('open'); cb = null; }
  function open(anchor, color, fn) {
    fromHex(color || '#44d62c'); paint(); cb = fn;
    el.classList.add('open');
    const r = anchor.getBoundingClientRect(), w = 262, ht = el.offsetHeight;
    let x = Math.min(window.innerWidth - w - 12, r.left), y = r.bottom + 8;
    if (y + ht > window.innerHeight - 12) y = Math.max(12, r.top - ht - 8);
    el.style.left = x + 'px'; el.style.top = y + 'px';
  }
  return {open, close};
})();

/* ------------------------------------------------------------ keyboards */
const kbHero = KB.create($('#kbstage'));
const kbThumb = KB.create($('#thumb'), {mini: true});
const kbInd = KB.create($('#indstage'));
kbInd.svg.setAttribute('viewBox', '470 56 136 38');
let labSel = null;
const kbLab = KB.create($('#labstage'), {interactive: true, onKey: id => { showKey(id); if (MAC.isProg(id)) assignKey(id); }});
kbLab.svg.classList.add('interactive');
const ALL_KB = [kbHero, kbThumb, kbInd, kbLab];

/* ------------------------------------------------------------ lighting page */
function effectOrb(id, e) {
  const icon = e.icon;
  let cls = 'o-' + (icon === 'heart' ? 'heart' : icon);
  if (icon === 'chip') cls = 'o-chip ' + ({hw_spectrum: 'spec', hw_breathing: 'breath', hw_blink: 'blink'}[id] || '');
  const inner = icon === 'audio' ? [8, 22, 36, 50, 64, 78].map((x, i) => `<i style="left:${x}%;animation-delay:${-i * .17}s"></i>`).join('')
    : icon === 'cpu' || icon === 'chroma' ? '<i></i>'
    : icon === 'lava' ? [['#ff3d00', 10, 30, 34, 0], ['#ff006e', 48, 10, 30, -2], ['#ffbe0b', 28, 52, 26, -4]].map(([c, x, y, s, d]) => `<i style="background:${c};left:${x}%;top:${y}%;width:${s}px;height:${s}px;animation-delay:${d}s"></i>`).join('')
    : icon === 'fireflies' ? [[18, 30, 0], [62, 22, -.9], [40, 64, -1.7], [78, 60, -.4]].map(([x, y, d]) => `<i style="left:${x}%;top:${y}%;animation-delay:${d}s"></i>`).join('')
    : icon === 'nebula' ? [[20, 25, 0], [70, 30, -.6], [55, 70, -1.1], [30, 75, -.3]].map(([x, y, d]) => `<i style="left:${x}%;top:${y}%;animation-delay:${d}s"></i>`).join('')
    : '';
  return `<div class="orb ${cls}">${inner}</div>`;
}
const NEW = new Set(['lava', 'ocean', 'candle', 'fireflies', 'nebula', 'synthwave', 'glitch', 'chroma', 'zen', 'focus']);
function buildTabs() {
  const tabs = $('#fxtabs');
  tabs.innerHTML = '<div class="thumb"></div>' + ['All', ...S.groups].map(g => `<button data-v="${g}" class="${g === fxGroup ? 'on' : ''}">${g}</button>`).join('');
  segBind(tabs, v => { fxGroup = v; buildTiles(); });
  requestAnimationFrame(() => segSync(tabs));
}
function buildTiles() {
  const ids = Object.keys(S.effects).filter(id => fxGroup === 'All' || S.effects[id].group === fxGroup);
  $('#fxcount').textContent = Object.keys(S.effects).length;
  $('#tiles').innerHTML = ids.map((id, i) => {
    const e = S.effects[id];
    return `<button class="tile ${id === S.profile.effect ? 'sel' : ''}" data-id="${id}" style="animation-delay:${i * 18}ms">
      ${effectOrb(id, e)}<div><div class="grp">${e.group.toUpperCase()}</div><b>${esc(e.name)}</b></div>${NEW.has(id) ? '<span class="new">NEW</span>' : ''}</button>`;
  }).join('');
}
$('#tiles').addEventListener('click', async e => {
  const t = e.target.closest('.tile'); if (!t) return;
  const id = t.dataset.id;
  if (S.effects[id].warn && !S.settings.flash_warning_ok && /flash/i.test(S.effects[id].warn)) {
    toast(S.effects[id].warn, 'err', 4200);
    api.set_setting('flash_warning_ok', true); S.settings.flash_warning_ok = true;
  }
  const params = await api.set_effect(id, null);
  S.profile.effect = id;
  S.profile.params[id] = params;
  $$('.tile').forEach(x => x.classList.toggle('sel', x.dataset.id === id));
  buildPanel();
});

function curParams() {
  const id = S.profile.effect, e = S.effects[id];
  const p = {};
  e.params.forEach(x => p[x.k] = x.default);
  return Object.assign(p, S.profile.params[id] || {});
}
let pushT = null;
function pushParams(p) {
  S.profile.params[S.profile.effect] = p;
  clearTimeout(pushT);
  pushT = setTimeout(() => api.set_params(p), 16);
}
function fmt(x, v) {
  if (x.unit === '%' || x.unit === 'x' || x.unit === 's' || x.unit === 'Hz') return (x.step < 1 ? (+v).toFixed(x.step < .1 ? 2 : 1) : v) + (x.unit === '%' ? '%' : x.unit === 'x' ? '×' : ' ' + x.unit);
  return v + (x.unit ? ' ' + x.unit : '');
}
function buildPanel() {
  const id = S.profile.effect, e = S.effects[id], p = curParams();
  $('#fxname').textContent = e.name;
  $('#nowname').textContent = e.name;
  $('#fxdesc').textContent = e.desc;
  $('#fxicon').innerHTML = effectOrb(id, e);
  const w = $('#fxwarn'); w.textContent = e.warn ? '⚠ ' + e.warn : ''; w.classList.toggle('show', !!e.warn);
  const c = $('#controls');
  c.innerHTML = '';
  if (!e.params.length) c.innerHTML = `<div class="ctl"><div class="lbl">${e.hw ? 'Runs entirely on the keyboard, so there is nothing to tune. Brightness still applies.' : 'Nothing to tune for this effect.'}</div></div>`;
  e.params.forEach(x => {
    const d = document.createElement('div');
    d.className = 'ctl';
    if (x.type === 'color') {
      d.classList.add('inline');
      d.innerHTML = `<div class="lbl">${esc(x.label)}</div><button class="cbtn" data-picker><i style="background:${esc(p[x.k])}"></i><span>${esc(p[x.k].toUpperCase())}</span></button>`;
      const b = d.querySelector('.cbtn');
      b.onclick = () => Picker.open(b, p[x.k], col => { p[x.k] = col; b.querySelector('i').style.background = col; b.querySelector('span').textContent = col.toUpperCase(); pushParams({...p}); });
    } else if (x.type === 'palette') {
      d.innerHTML = `<div class="lbl">${esc(x.label)}<span class="v">${p[x.k].length} colour${p[x.k].length > 1 ? 's' : ''}</span></div><div class="pal"></div>`;
      const pal = d.querySelector('.pal');
      const draw = () => {
        pal.innerHTML = p[x.k].map((col, i) => `<div class="sw" data-i="${i}" data-picker style="background:${esc(col)}">${p[x.k].length > x.min ? '<b data-del="' + i + '">×</b>' : ''}</div>`).join('') + (p[x.k].length < x.max ? '<div class="add" data-picker title="Add colour">+</div>' : '');
        d.querySelector('.lbl .v').textContent = `${p[x.k].length} colour${p[x.k].length > 1 ? 's' : ''}`;
      };
      draw();
      pal.onclick = ev => {
        const del = ev.target.dataset.del;
        if (del !== undefined) { p[x.k] = p[x.k].filter((_, i) => i != del); draw(); pushParams({...p}); return; }
        const sw = ev.target.closest('.sw');
        if (sw) {
          const i = +sw.dataset.i;
          Picker.open(sw, p[x.k][i], col => { p[x.k] = p[x.k].map((v, j) => j === i ? col : v); sw.style.background = col; pushParams({...p}); });
        } else if (ev.target.closest('.add')) {
          const last = p[x.k][p[x.k].length - 1] || '#ffffff';
          p[x.k] = [...p[x.k], last]; draw(); pushParams({...p});
          const sws = pal.querySelectorAll('.sw'), sw2 = sws[sws.length - 1], i = p[x.k].length - 1;
          Picker.open(sw2, last, col => { p[x.k] = p[x.k].map((v, j) => j === i ? col : v); sw2.style.background = col; pushParams({...p}); });
        }
      };
    } else if (x.type === 'range') {
      if (x.min === 0 && x.max === 1 && x.step === 1) {
        d.classList.add('inline');
        d.innerHTML = `<div class="lbl">${esc(x.label)}</div><label class="toggle"><input type="checkbox" ${p[x.k] ? 'checked' : ''}><span class="sw"></span></label>`;
        d.querySelector('input').onchange = ev => { p[x.k] = ev.target.checked ? 1 : 0; pushParams({...p}); };
      } else {
        d.innerHTML = `<div class="lbl">${esc(x.label)}<span class="v">${fmt(x, p[x.k])}</span></div><input type="range" min="${x.min}" max="${x.max}" step="${x.step}" value="${p[x.k]}">`;
        const r = d.querySelector('input'), vv = d.querySelector('.v');
        const fill = () => r.style.setProperty('--p', ((r.value - x.min) / (x.max - x.min) * 100) + '%');
        fill();
        r.oninput = () => { p[x.k] = +r.value; vv.textContent = fmt(x, r.value); fill(); pushParams({...p}); };
      }
    } else if (x.type === 'select') {
      d.innerHTML = `<div class="lbl">${esc(x.label)}</div>`;
      if (x.options.length <= 3) {
        const seg = document.createElement('div');
        seg.className = 'seg sm';
        seg.innerHTML = '<div class="thumb"></div>' + x.options.map(([v, l]) => `<button data-v="${v}" class="${v === p[x.k] ? 'on' : ''}">${esc(l)}</button>`).join('');
        d.appendChild(seg);
        segBind(seg, v => { p[x.k] = v; pushParams({...p}); });
        setTimeout(() => segSync(seg), 30);
      } else {
        const ch = document.createElement('div');
        ch.className = 'chips';
        ch.innerHTML = x.options.map(([v, l]) => `<button class="chip ${v === p[x.k] ? 'on' : ''}" data-v="${v}">${esc(l)}</button>`).join('');
        ch.onclick = ev => { const b = ev.target.closest('.chip'); if (!b) return; ch.querySelectorAll('.chip').forEach(q => q.classList.toggle('on', q === b)); p[x.k] = b.dataset.v; pushParams({...p}); };
        d.appendChild(ch);
      }
    } else if (x.type === 'text') {
      d.innerHTML = `<div class="lbl">${esc(x.label)}</div><input class="txt" maxlength="40" value="${esc(p[x.k])}" spellcheck="false">`;
      d.querySelector('input').oninput = ev => { p[x.k] = ev.target.value || ' '; pushParams({...p}); };
    }
    c.appendChild(d);
  });
  $('#audiobar').classList.toggle('on', id === 'audio');
}
$('#fxreset').onclick = async () => {
  const id = S.profile.effect, p = {};
  S.effects[id].params.forEach(x => p[x.k] = Array.isArray(x.default) ? [...x.default] : x.default);
  await api.set_effect(id, p);
  S.profile.params[id] = p;
  buildPanel();
};
$('#audiobar').innerHTML = Array.from({length: 16}, () => '<i></i>').join('');

const bright = $('#bright');
function paintBright() { bright.style.setProperty('--p', bright.value + '%'); $('#brightv').textContent = bright.value + '%'; }
bright.oninput = () => { paintBright(); S.profile.brightness = +bright.value; api.set_brightness(+bright.value); };
$('#identify').onclick = () => { api.identify(); toast('Flashing your keyboard', 'info', 1600); };

/* ------------------------------------------------------------ indicators */
function buildIndicators() {
  for (const name of ['game', 'macro']) {
    const box = $('#ind-' + name);
    box.innerHTML = S.indicator_modes.map(([v, l]) => `<button class="mode ${S.profile.indicators[name] === v ? 'on' : ''}" data-v="${v}"><i></i>${esc(l)}</button>`).join('');
    box.onclick = e => {
      const b = e.target.closest('.mode'); if (!b) return;
      box.querySelectorAll('.mode').forEach(m => m.classList.toggle('on', m === b));
      S.profile.indicators[name] = b.dataset.v;
      api.set_indicator(name, b.dataset.v);
      if (b.dataset.v === 'beat') api.wants('audio');
    };
  }
}

/* ------------------------------------------------------------ key lab */
let labMode = 'test', tested = new Set(), heatCounts = {};
const LAB_KEYS = KB.ALL.filter(k => !/^[MT]\d$/.test(k) && k !== 'FN');
segBind($('#labmode'), async v => {
  labMode = v;
  if (v === 'heat') { await loadHeat(); kbLab.heat(heatCounts); }
  else kbLab.clearHeat();
});
async function loadHeat() {
  const raw = await api.heat();
  heatCounts = {};
  for (const kid in raw) { const id = KB.idOf(kid); if (id) heatCounts[id] = (heatCounts[id] || 0) + raw[kid]; }
}
$('#labreset').onclick = async () => {
  tested.clear(); kbLab.clear('tested');
  if (labMode === 'heat') { await api.reset_heat(); heatCounts = {}; kbLab.clearHeat(); toast('Heatmap cleared', 'ok'); }
  updateTested();
};
function updateTested() {
  const n = LAB_KEYS.filter(k => tested.has(k)).length;
  $('#tested').textContent = n;
  $('#testedof').textContent = `of ${LAB_KEYS.length} keys`;
  $('#testedbar').style.width = (n / LAB_KEYS.length * 100) + '%';
}
async function showKey(id) {
  if (labSel) kbLab.mark(labSel, 'sel', false);
  labSel = id; kbLab.mark(id, 'sel', true);
  if (!Object.keys(heatCounts).length) await loadHeat();
  $('#keyname').textContent = KB.NAMES[id] || id;
  const n = heatCounts[id] || 0;
  const prog = MAC.isProg(id);
  $('#keyinfo').textContent = prog ? 'Programmable key: give it a shortcut, macro, text, media key or app' : `${n.toLocaleString()} press${n === 1 ? '' : 'es'} recorded`;
  $('#labassign').hidden = !prog;
  $('#labassign').textContent = `Assign ${id}`;
}
// Key Lab: click a macro or thumb key to give it a function, right here
function assignKey(id) {
  MAC.edit(id, $('#kdslot'));
  $('#kdrawer').classList.add('open');
}
function closeAssign() { $('#kdrawer').classList.toggle('open', false); }
$('#labassign').onclick = () => labSel && assignKey(labSel);
$('#kdclose').onclick = closeAssign;
document.addEventListener('keydown', e => { if (e.key === 'Escape' && $('#kdrawer').classList.contains('open') && !e.target.closest('#acap')) closeAssign(); });
const wpmHist = [];
setInterval(() => {
  if (page !== 'lab' || !S) return;
  const cv = $('#wpmgraph'), ctx = cv.getContext('2d');
  const w = cv.width = cv.clientWidth * devicePixelRatio, h = cv.height = 60 * devicePixelRatio;
  ctx.clearRect(0, 0, w, h);
  const max = Math.max(60, ...wpmHist);
  const g = ctx.createLinearGradient(0, 0, 0, h); g.addColorStop(0, 'rgba(75,224,74,.35)'); g.addColorStop(1, 'rgba(75,224,74,0)');
  ctx.beginPath();
  wpmHist.forEach((v, i) => { const x = i / 59 * w, y = h - v / max * (h - 4) - 2; i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); });
  ctx.strokeStyle = '#4be04a'; ctx.lineWidth = 2 * devicePixelRatio; ctx.stroke();
  ctx.lineTo((wpmHist.length - 1) / 59 * w, h); ctx.lineTo(0, h); ctx.fillStyle = g; ctx.fill();
}, 500);

/* ------------------------------------------------------------ profiles */
function profileMenu() {
  const m = $('#profmenu');
  m.innerHTML = S.profiles.map(n => `<button data-p="${esc(n)}" class="${n === S.active ? 'cur' : ''}">${n === S.active ? '●' : '○'} ${esc(n)}<span style="margin-left:auto;color:var(--dim);font-size:11px">${esc(S.effects[S.summaries[n].effect].name)}</span></button>`).join('') +
    '<hr><button data-act="new">+ New profile…</button><button data-act="manage">Manage profiles</button>';
  $('#profname').textContent = S.active;
}
$('#profbtn').onclick = e => { e.stopPropagation(); $('#profmenu').classList.toggle('open'); };
document.addEventListener('click', () => $('#profmenu').classList.remove('open'));
$('#profmenu').onclick = async e => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.p) { load(await api.select_profile(b.dataset.p)); toast(`Profile: ${b.dataset.p}`, 'ok', 1500); }
  else if (b.dataset.act === 'new') newProfile();
  else go('prof');
};
async function newProfile() {
  const n = prompt('Name for the new profile (copies the current one):');
  if (!n) return;
  const r = await api.new_profile(n, true);
  r.error ? toast(r.error, 'err') : load(r);
}
function buildProfiles() {
  $('#plist').innerHTML = S.profiles.map(n => {
    const sm = S.summaries[n], e = S.effects[sm.effect];
    return `<div class="pcard ${n === S.active ? 'act' : ''}" data-p="${esc(n)}">
      <h4>${esc(n)} ${n === S.active ? '<span class="badge">ACTIVE</span>' : ''}</h4>
      <div class="orbs">${effectOrb(sm.effect, e).replace('class="orb', 'style="position:absolute;inset:0" class="orb')}</div>
      <div class="meta">${esc(e.name)} · ${Math.round(sm.brightness)}% brightness</div>
      <div class="apps">${sm.apps.length ? sm.apps.map(a => `<span class="app-chip">${esc(a)}<button data-rm="${esc(a)}" title="Unlink">×</button></span>`).join('') : '<span class="noapps">No linked apps</span>'}</div>
      <div class="acts"><button class="btn sm" data-a="use">Use</button><button class="btn sm" data-a="app">+ App</button>
        <button class="btn sm ghost" data-a="ren">Rename</button><button class="btn sm ghost danger" data-a="del">Delete</button></div></div>`;
  }).join('');
  $('#autosw').checked = S.auto_switch;
  $('#fallback').innerHTML = S.profiles.map(n => `<option ${n === S.default_profile ? 'selected' : ''}>${esc(n)}</option>`).join('');
}
$('#plist').onclick = async e => {
  const card = e.target.closest('.pcard'); if (!card) return;
  const n = card.dataset.p, rm = e.target.dataset.rm, a = e.target.dataset.a;
  if (rm) return load(await api.set_apps(n, S.summaries[n].apps.filter(x => x !== rm)));
  if (a === 'use' || (!a && !e.target.closest('button'))) return load(await api.select_profile(n));
  if (a === 'app') { const exe = await api.pick_exe(); if (exe) load(await api.set_apps(n, [...S.summaries[n].apps, exe])); }
  if (a === 'ren') { const nn = prompt('New name:', n); if (nn && nn !== n) { const r = await api.rename_profile(n, nn); r.error ? toast(r.error, 'err') : load(r); } }
  if (a === 'del') { if (confirm(`Delete profile "${n}"?`)) { const r = await api.delete_profile(n); r.error ? toast(r.error, 'err') : load(r); } }
};
$('#pnew').onclick = newProfile;
$('#pexport').onclick = async () => { if (await api.export_profile()) toast('Profile exported', 'ok'); };
$('#pimport').onclick = async () => { const r = await api.import_profile(); if (r) r.error ? toast(r.error, 'err') : (load(r), toast('Profile imported', 'ok')); };
$('#psynapse').onclick = async () => {
  const r = await api.import_synapse();
  if (!r) return;
  if (r.error) return toast(r.error, 'err', 4000);
  load(r);
  alert('Imported from Razer Synapse\n\n' + r.report);
};
$('#autosw').onchange = e => api.set_auto_switch(e.target.checked, $('#fallback').value);
$('#fallback').onchange = e => api.set_auto_switch($('#autosw').checked, e.target.value);

/* ------------------------------------------------------------ device */
let onbMode = 'static', onbColor = '#44d62c';
segBind($('#onbmode'), v => { onbMode = v; $('#onbcolor').style.visibility = v === 'spectrum' ? 'hidden' : ''; });
function drawOnbColor() { $('#onbcolor').innerHTML = `<button class="cbtn" data-picker><i style="background:${onbColor}"></i><span>${onbColor.toUpperCase()}</span></button>`; }
$('#onbcolor').onclick = e => { const b = e.target.closest('.cbtn'); if (b) Picker.open(b, onbColor, c => { onbColor = c; b.querySelector('i').style.background = c; b.querySelector('span').textContent = c.toUpperCase(); }); };
$('#onbbright').oninput = e => { e.target.style.setProperty('--p', ((e.target.value - 5) / 95 * 100) + '%'); $('#onbbrightv').textContent = e.target.value + '%'; };
$('#onbsave').onclick = async () => {
  const r = await api.save_onboard(onbMode, onbColor, +$('#onbbright').value);
  r.ok ? toast('Saved to the keyboard. It keeps this lighting without the app.', 'ok', 3200) : toast(r.error, 'err');
  readOnboard();
};
async function readOnboard() {
  const st = await api.read_onboard();
  if (st.error) return;
  const names = {0: 'Static', 1: 'Blink', 2: 'Breathing', 4: 'Spectrum'};
  $('#onbnow').innerHTML = `Saved now: <b>${names[st.effect] || 'Mode ' + st.effect}</b> · <span class="swatch" style="background:${st.rgb};box-shadow:none"></span> ${st.rgb.toUpperCase()} · ${Math.round((st.brightness ?? 255) / 2.55)}%`;
}
function drawDevice(d) {
  $('#devkv').innerHTML = [
    ['Status', d.connected ? '<span style="color:var(--accent)">● Connected</span>' : '<span style="color:var(--bad)">● Not found</span>'],
    ['Firmware', esc(d.firmware || '–')], ['Serial', `<span class="mono">${esc(d.serial || '–')}</span>`], ['Connection', esc(d.path)],
    ['Lighting zones', 'Backlight (RGB) · Gaming LED · Macro LED'],
    ['Commands sent', `<span class="mono" id="wcount">${d.writes.toLocaleString()}</span>`], ['Errors', d.errors],
  ].map(([k, v]) => `<div>${k}</div><div>${v}</div>`).join('');
  $('#devlog').innerHTML = d.log.slice().reverse().map(l => `<div class="logline">${new Date(l.t * 1000).toLocaleTimeString()}  ${esc(l.text)}</div>`).join('') || '<div class="empty">Nothing yet.</div>';
}
$('#csend').onclick = async () => {
  const args = $('#cargs').value.trim().split(/[\s,]+/).filter(Boolean);
  const r = await api.raw_command(parseInt($('#ccls').value, 16), parseInt($('#ccmd').value, 16), args.map(a => parseInt(a, 16)), null);
  const line = document.createElement('div');
  const h2 = n => n.toString(16).padStart(2, '0').toUpperCase();
  line.className = r.status === 'ok' ? 'ok' : r.status === 'blocked' ? 'warn' : 'bad';
  line.textContent = `> ${$('#ccls').value.toUpperCase()} ${$('#ccmd').value.toUpperCase()} [${args.join(' ').toUpperCase()}]   ⇒ ${r.status}${r.data ? '  ' + r.data.map(h2).join(' ') : ''}${r.error ? '  ' + r.error : ''}`;
  $('#clog').prepend(line);
};

/* ------------------------------------------------------------ settings */
function buildSettings() {
  $$('[data-set]').forEach(i => { i.checked = !!S.settings[i.dataset.set]; });
  segSet($('#fpsseg'), S.settings.fps);
  $('#idle').value = S.settings.idle_minutes;
  paintIdle();
  $('#nstart').value = S.settings.night_start; $('#nend').value = S.settings.night_end;
  $('#ndim').value = S.settings.night_dim; $('#nwarm').value = S.settings.night_warm; paintNight();
  paintNotify();
  paintGaming();
  paintExtras();
}
/* popups, on-air light, chatter filter */
function paintExtras() {
  $('#osdpos').value = S.settings.osd_pos || 'bottom';
  $('#airstyle').value = S.settings.onair_style || 'pulse';
  notifyBtn($('#aircolor'), S.settings.onair_color || '#ff1a1a', c => { S.settings.onair_color = c; api.set_setting('onair_color', c); });
  $('#chat').value = S.settings.chatter_ms || 0;
  paintChat();
  paintChatList();
}
function paintChat() { const v = +$('#chat').value; $('#chat').style.setProperty('--p', v + '%'); $('#chatv').textContent = v ? `${v} ms` : 'Off'; }
async function paintChatList() {
  const r = await api.chatter();
  if (!r) return;
  const rows = Object.entries(r.counts || {}).sort((a, b) => b[1] - a[1]).slice(0, 12);
  $('#chatlist').innerHTML = rows.length ? rows.map(([id, n]) => { const [vk, ext] = id.split(':'); return `<span>${esc(MAC.vkName(+vk, ext === '1'))}<b>${n}</b></span>`; }).join('')
    : '<div class="hint">No doubled-up keys seen yet.</div>';
}
$('#chat').oninput = paintChat;
$('#chat').onchange = () => { S.settings.chatter_ms = +$('#chat').value; api.set_setting('chatter_ms', S.settings.chatter_ms); };
$('#chatreset').onclick = async () => { await api.reset_chatter(); paintChatList(); };
$('#osdpos').onchange = () => { S.settings.osd_pos = $('#osdpos').value; api.set_setting('osd_pos', S.settings.osd_pos); };
$('#airstyle').onchange = () => { S.settings.onair_style = $('#airstyle').value; api.set_setting('onair_style', S.settings.onair_style); };
$('#osdtest').onclick = () => api.test_osd();
/* gaming mode (part of the active profile) */
function paintGaming() {
  const g = S.profile.gaming || {on: false, win: true, alttab: false, altf4: false};
  $('#gprof').textContent = S.active.toUpperCase();
  $$('[data-game]').forEach(i => { i.checked = !!g[i.dataset.game]; });
}
$$('[data-game]').forEach(i => i.onchange = async () => {
  const g = await api.set_gaming(i.dataset.game, i.checked);
  if (g) { S.profile.gaming = g; paintGaming(); }
});
/* night shift */
const HOURS = Array.from({length: 24}, (_, h) => `<option value="${h}">${String(h).padStart(2, '0')}:00</option>`).join('');
$('#nstart').innerHTML = HOURS; $('#nend').innerHTML = HOURS;
function paintNight() {
  for (const [id, lbl] of [['ndim', 'ndimv'], ['nwarm', 'nwarmv']]) { const v = +$('#' + id).value; $('#' + id).style.setProperty('--p', v + '%'); $('#' + lbl).textContent = v + '%'; }
}
for (const [id, key] of [['nstart', 'night_start'], ['nend', 'night_end'], ['ndim', 'night_dim'], ['nwarm', 'night_warm']]) {
  $('#' + id).oninput = paintNight;
  $('#' + id).onchange = () => { const v = +$('#' + id).value; S.settings[key] = v; api.set_setting(key, v); };
}
/* notification flash */
function notifyBtn(btn, col, fn) {
  const paint = c => { btn.querySelector('i').style.background = c; btn.querySelector('span').textContent = c.toUpperCase(); };
  paint(col);
  btn.onclick = e => { e.stopPropagation(); Picker.open(btn, col, c => { col = c; paint(c); fn(c); }); };
}
function paintNotify() {
  notifyBtn($('#ncolor'), S.settings.notify_color, c => { S.settings.notify_color = c; api.set_setting('notify_color', c); });
  const apps = S.settings.notify_apps || {};
  const list = $('#napps');
  list.innerHTML = Object.keys(apps).length ? '' : '<div class="hint">No app colours yet: every app uses the default colour.</div>';
  for (const exe of Object.keys(apps).sort()) {
    const row = document.createElement('div');
    row.className = 'approw';
    row.innerHTML = `<b>${esc(exe)}</b><button class="cbtn" data-picker><i></i><span></span></button><button class="x" title="Remove">×</button>`;
    notifyBtn(row.querySelector('.cbtn'), apps[exe], c => { apps[exe] = c; api.set_setting('notify_apps', apps); });
    row.querySelector('.x').onclick = () => { delete apps[exe]; api.set_setting('notify_apps', apps); paintNotify(); };
    list.appendChild(row);
  }
}
async function addNotifyApp(exe) {
  if (!exe) return;
  const apps = S.settings.notify_apps = S.settings.notify_apps || {};
  if (!apps[exe]) apps[exe] = '#7a5cff';
  await api.set_setting('notify_apps', apps);
  paintNotify();
}
$('#naddsel').onfocus = async () => {
  const apps = await api.running_apps();
  $('#naddsel').innerHTML = '<option value="">Add an open app…</option>' + apps.map(a => `<option>${esc(a)}</option>`).join('');
};
$('#naddsel').onchange = () => { addNotifyApp($('#naddsel').value); $('#naddsel').value = ''; };
$('#nbrowse').onclick = async () => addNotifyApp(await api.pick_exe());
$('#ntest').onclick = () => api.test_notify(S.settings.notify_color);
$$('[data-set]').forEach(i => i.onchange = async () => {
  const r = await api.set_setting(i.dataset.set, i.checked);
  if (r && r.error) { toast(r.error, 'err'); i.checked = !i.checked; } else S.settings[i.dataset.set] = i.checked;
});
/* ------------------------------------------------------------ updates */
let upDismissed = null, upBusy = false;
function drawUpdate(u) {
  $('#upver').textContent = 'v' + u.current;
  const busy = u.status === 'downloading' || u.status === 'installing';
  const msg = {
    idle: 'Checks GitHub for new versions.', checking: 'Checking…',
    uptodate: 'You have the latest version.',
    available: u.can_install ? `Version ${u.latest} is available.` : `Version ${u.latest} is available on GitHub.`,
    downloading: `Downloading version ${u.latest}… ${Math.round(u.progress * 100)}%`,
    installing: 'Installing… the app restarts in a moment.',
    error: u.error || 'Something went wrong.'}[u.status];
  $('#upmsg').textContent = msg;
  $('#upmsg').classList.toggle('err', u.status === 'error');
  $('#upgo').hidden = !(u.status === 'available' || (u.status === 'error' && u.latest && u.latest !== u.current)) || busy;
  $('#upgo').textContent = u.can_install ? 'Update now' : 'Download';
  $('#upcheck').disabled = busy || u.status === 'checking';
  $('#upprog').hidden = !busy;
  $('#upprog i').style.width = (busy ? Math.max(4, u.progress * 100) : 0) + '%';
}
async function installUpdate() {
  const u = (await api.update_state());
  if (!u.can_install) { api.open_release(); return; }
  if (await api.install_update()) toast(`Updating to ${u.latest}…`, 'info', 4000);
}
$('#upcheck').onclick = () => api.check_update();
$('#upgo').onclick = installUpdate;
$('#uprel').onclick = () => api.open_release();

segBind($('#fpsseg'), v => { api.set_setting('fps', +v); S.settings.fps = +v; });
function paintIdle() { const v = +$('#idle').value; $('#idle').style.setProperty('--p', v / 60 * 100 + '%'); $('#idlev').textContent = v ? `After ${v} min` : 'Never'; }
$('#idle').oninput = paintIdle;
$('#idle').onchange = () => { api.set_setting('idle_minutes', +$('#idle').value); S.settings.idle_minutes = +$('#idle').value; };
$('#killsyn').onclick = async () => { (await api.close_synapse()) ? toast('Razer Synapse closed', 'ok') : toast('Synapse is still running (it may need admin rights to close)', 'err'); };
$('#quit').onclick = () => api.quit();

/* ------------------------------------------------------------ navigation */
function go(p) {
  page = p;
  closeAssign();
  $$('#nav button').forEach(b => b.classList.toggle('active', b.dataset.page === p));
  $$('.page').forEach(s => s.classList.toggle('active', s.id === 'page-' + p));
  const [t, d] = PAGES[p];
  const h = $('#ptitle'), dd = $('#pdesc');
  h.textContent = t; dd.textContent = d;
  h.classList.remove('enter'); dd.classList.remove('enter'); void h.offsetWidth; h.classList.add('enter'); dd.classList.add('enter');
  requestAnimationFrame(() => $$('.page.active .seg').forEach(segSync));
  if (p === 'dev') { api.device_info().then(drawDevice); readOnboard(); }
  if (p === 'lab' && labMode === 'heat') loadHeat().then(() => kbLab.heat(heatCounts));
  if (p === 'mac') MAC.open();
}
$('#nav').onclick = e => { const b = e.target.closest('button'); if (b) go(b.dataset.page); };
$$('#nav button').forEach(b => { b.title = (b.querySelector('svg')?.nextSibling?.textContent || b.textContent).trim(); });   // names for the icon-only menu in narrow windows

/* ------------------------------------------------------------ live loop */
let lastDev = 0, wpmT = 0, lastToastT = 0;
function banner(key, html, bind) {
  const ban = $('#banner');
  if (ban.dataset.k !== key) { ban.dataset.k = key; ban.innerHTML = html; if (bind) bind(); }
  ban.classList.add('show');
}
async function tick() {
  let f;
  try { f = await api.frame(seq); } catch (e) { setTimeout(tick, 500); return; }
  const k = (S ? S.profile.brightness : 100) / 100;
  const [r, g, b] = f.raw.map(v => v * k);
  ALL_KB.forEach(kb => kb.setColor(r, g, b));
  const leds = Object.assign({}, f.leds, f.locks || {});
  ALL_KB.forEach(kb => kb.setLeds(leds));
  const disp = Math.max(r, g, b) < 18 ? 'rgb(60,66,76)' : `rgb(${r | 0},${g | 0},${b | 0})`;
  document.documentElement.style.setProperty('--live', disp);
  $('#curhex').textContent = hex(r, g, b).toUpperCase();
  // status
  const chip = $('#livechip');
  chip.classList.toggle('off', !f.connected); chip.classList.toggle('paused', !!f.paused && f.connected);
  $('#livetxt').textContent = !f.connected ? 'OFFLINE' : f.paused ? 'PAUSED' : `LIVE · ${f.fps} FPS`;
  $('#cdot').className = 'dot ' + (f.connected ? 'on' : 'bad');
  $('#ctext').textContent = f.connected ? 'Connected' : f.bootloader ? 'Needs repair' : 'Not found';
  const ban = $('#banner');
  ban.classList.toggle('urgent', !!f.bootloader);
  // Each banner is built once and left alone while it stays the same: rebuilding it every
  // frame (every 30 ms) replaced its buttons between mouse-down and mouse-up, losing clicks.
  if (f.bootloader) {
    // The keyboard is in its firmware-update bootloader: it can't type and its lights are off.
    banner('boot', '⚠ <span>Your Anansi is in <b>firmware-update mode</b>, so it can\'t type and its lights are off. Unplugging won\'t fix it. '
      + 'Run Razer\'s official firmware updater with the keyboard plugged in, and it will be back in about a minute.</span>'
      + '<button class="btn sm" id="bfix">Get Razer\'s updater</button>',
      () => { $('#bfix').onclick = () => api.open_updater(); });
  }
  else if (!f.connected) banner('offline', '⚠ The Razer Anansi isn\'t connected. Plug it in and it will be picked up automatically.');
  else if (f.synapse) banner('synapse', '⚠ Razer Synapse is running and can overwrite your lighting. <button class="btn sm" id="bkill">Close Synapse</button>',
    () => { $('#bkill').onclick = () => $('#killsyn').click(); });
  else if (f.update && f.update.status === 'available' && f.update.can_install && upDismissed !== f.update.latest) {
    const latest = f.update.latest;
    banner('update:' + latest, `⬆ <span>Version <b>${esc(latest)}</b> is available.</span><button class="btn sm primary" id="bup">Update now</button><button class="btn sm ghost" id="bupx">Later</button>`,
      () => {
        $('#bup').onclick = installUpdate;
        $('#bupx').onclick = () => { upDismissed = latest; ban.classList.remove('show'); };
      });
  }
  else if (f.paused) banner('paused:' + f.paused, `● Lighting paused: ${esc(f.paused)}.`);
  else ban.classList.remove('show');
  // The service repeats a toast for 0.6 s so a slow frame can't miss it: show each one once.
  if (f.toast && f.toast.t !== lastToastT) { lastToastT = f.toast.t; toast(f.toast.text, 'info', 1800); }
  if (f.macro) MAC.frame(f.macro);
  if (f.update) drawUpdate(f.update);
  if (S && (f.active !== S.active || f.gaming !== !!(S.profile.gaming && S.profile.gaming.on))) load(await api.get_state());
  // keys
  for (const [, kid, down] of f.events) {
    const id = KB.idOf(kid); if (!id) continue;
    kbLab.press(id, down); kbHero.press(id, down && page === 'light' && false);
    if (down) { tested.add(id); kbLab.mark(id, 'tested', true); heatCounts[id] = (heatCounts[id] || 0) + 1; if (page === 'lab') showKey(id); }
  }
  if (f.events.length) updateTested();
  seq = f.seq;
  $('#wpm').textContent = f.wpm;
  $('#rollover').textContent = f.rollover;
  if (performance.now() - wpmT > 500) { wpmT = performance.now(); wpmHist.push(f.wpm); if (wpmHist.length > 60) wpmHist.shift(); }
  if (f.effect === 'audio' && f.audio.bands) $$('#audiobar i').forEach((el, i) => el.style.height = (2 + f.audio.bands[i] * 44) + 'px');
  if (f.effect === 'audio' && f.audio.ok === false) $('#fxmeta').textContent = 'Audio capture unavailable';
  else $('#fxmeta').textContent = f.status ? f.status : f.connected ? `${f.writes.toLocaleString()} commands sent` : '';
  if (page === 'dev' && performance.now() - lastDev > 1000) { lastDev = performance.now(); api.device_info().then(drawDevice); }
  const sub = $('#devsub');
  if (S) sub.textContent = f.connected ? `Firmware ${S.device.firmware || ''} · USB` : 'Plug in your keyboard';
  setTimeout(tick, document.hidden ? 500 : 30);
}

/* ------------------------------------------------------------ load */
function load(state) {
  if (!state || state.error) return;
  S = state;
  profileMenu();
  buildTabs(); buildTiles(); buildPanel();
  bright.value = S.profile.brightness; paintBright();
  buildIndicators(); buildProfiles(); buildSettings();
  drawOnbColor();
  if (page === 'mac') MAC.open();
}

function bindWindow() {
  $('#wmin').onclick = () => api.win_min();
  $('#wmax').onclick = async () => { await api.win_max(); setTimeout(async () => document.body.classList.toggle('maxed', await api.win_is_max()), 150); };
  $('#wclose').onclick = () => api.win_close();
  $$('[data-drag]').forEach(el => {
    el.addEventListener('mousedown', e => { if (e.button === 0 && e.detail === 1) api.win_drag(); });
    el.addEventListener('dblclick', () => $('#wmax').click());
  });
}

async function boot() {
  api = window.pywebview.api;
  bindWindow();
  load(await api.get_state());
  go('light');
  tick();
}
window.addEventListener('pywebviewready', boot);

// In Key Lab every key is a test key: never let Space/Enter/arrows activate or scroll the UI.
document.addEventListener('keydown', e => {
  if (page === 'lab' && !/INPUT|TEXTAREA|SELECT/.test(e.target.tagName) && !e.target.closest('#kdrawer') &&
      [' ', 'Enter', 'Tab', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'PageUp', 'PageDown', 'Home', 'End', 'Backspace'].includes(e.key)) e.preventDefault();
}, true);
document.addEventListener('mouseup', e => { const b = e.target.closest('button'); if (b) b.blur(); });
