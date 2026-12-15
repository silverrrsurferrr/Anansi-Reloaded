/* Anansi Reloaded - Macro Keys (M1-M5 macro keys, T1-T7 thumb keys): page, and the editor Key Lab borrows */
const MAC = (() => {
  const MKEYS = ['M1', 'M2', 'M3', 'M4', 'M5'], TKEYS = ['T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7'];
  const KEYS = [...MKEYS, ...TKEYS];
  const kname = k => (k[0] === 'T' ? 'Thumb key ' : 'Macro key ') + k;
  const TYPES = [
    ['none', 'Default', 'Works as it always has'], ['keys', 'Shortcut', 'A key or key combination'],
    ['macro', 'Macro', 'A recorded sequence'], ['mouse', 'Mouse', 'Click or scroll'], ['text', 'Text', 'Types a phrase'],
    ['media', 'Media', 'Play, skip, volume'], ['launch', 'Launch', 'An app, file or website'],
    ['profile', 'Profile', 'Switch lighting profile'], ['lights', 'Lighting', 'Effects and brightness'],
    ['timer', 'Timer', 'Cooldown countdown'], ['disable', 'Disable', 'Does nothing'],
  ];
  const TOKENS = [['{date}', 'Date'], ['{time}', 'Time'], ['{datetime}', 'Date + time'], ['{weekday}', 'Weekday'],
    ['{clipboard}', 'Clipboard'], ['{counter}', 'Counter'], ['{random:gg|wp|nice}', 'Random pick']];
  const MEDIA = [['play', 'Play / Pause'], ['next', 'Next track'], ['prev', 'Previous track'], ['stop', 'Stop'],
    ['volup', 'Volume up'], ['voldown', 'Volume down'], ['mute', 'Mute']];
  const MOUSE = [['left', 'Left click'], ['right', 'Right click'], ['middle', 'Middle click'], ['double', 'Double click'],
    ['back', 'Back (button 4)'], ['forward', 'Forward (button 5)'], ['wheelup', 'Scroll up'], ['wheeldown', 'Scroll down'],
    ['wheelleft', 'Scroll left'], ['wheelright', 'Scroll right']];
  const BTN = {left: 'Left button', right: 'Right button', middle: 'Middle button', back: 'Button 4', forward: 'Button 5'};
  const MBUTTON = ['left', 'middle', 'right', 'back', 'forward'];       // by MouseEvent.button
  const mouseName = w => MOUSE.find(m => m[0] === w)[1];
  const stepName = s => s.wait ? `Pause ${s.ms}ms` : s.mouse ? BTN[s.mouse] || mouseName(s.mouse) : vkName(s.vk, s.ext);
  const isPress = s => !s.wait && !(s.mouse && !BTN[s.mouse]);          // has a matching release
  const sameInput = (a, b) => isPress(a) && isPress(b) && a.vk === b.vk && a.mouse === b.mouse && !!a.ext === !!b.ext;
  const pressCount = steps => { const n = steps.filter(s => !s.up && !s.wait).length; return n === 1 ? '1 press' : `${n} presses`; };
  // the other half of a press or release, or -1
  function partner(steps, i) {
    const s = steps[i];
    if (!isPress(s)) return -1;
    for (let j = i + (s.up ? -1 : 1); j >= 0 && j < steps.length; j += s.up ? -1 : 1)
      if (sameInput(steps[j], s) && steps[j].up !== s.up) return j;
    return -1;
  }
  const LIGHTS = [['toggle', 'Lights on / off'], ['next_effect', 'Next effect'], ['prev_effect', 'Previous effect'],
    ['bright_up', 'Brighter'], ['bright_down', 'Dimmer']];
  // e.code values that sit on the extended scan-code page (so the right key is replayed)
  const EXT = new Set(['ControlRight', 'AltRight', 'NumpadEnter', 'NumpadDivide', 'Insert', 'Delete', 'Home', 'End', 'PageUp',
    'PageDown', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'MetaLeft', 'MetaRight', 'ContextMenu', 'PrintScreen', 'NumLock']);
  const VKN = {8: 'Backspace', 9: 'Tab', 12: 'Clear', 13: 'Enter', 16: 'Shift', 17: 'Ctrl', 18: 'Alt', 19: 'Pause', 20: 'Caps Lock',
    27: 'Esc', 32: 'Space', 33: 'Page Up', 34: 'Page Down', 35: 'End', 36: 'Home', 37: '←', 38: '↑', 39: '→', 40: '↓',
    44: 'Print Screen', 45: 'Insert', 46: 'Delete', 91: 'Win', 92: 'Win', 93: 'Menu', 106: 'Num *', 107: 'Num +', 109: 'Num −',
    110: 'Num .', 111: 'Num /', 144: 'Num Lock', 145: 'Scroll Lock', 160: 'Shift', 161: 'Right Shift', 162: 'Ctrl',
    163: 'Right Ctrl', 164: 'Alt', 165: 'Right Alt', 173: 'Mute', 174: 'Volume −', 175: 'Volume +', 176: 'Next track',
    177: 'Previous track', 178: 'Stop', 179: 'Play / Pause', 186: ';', 187: '=', 188: ',', 189: '-', 190: '.', 191: '/',
    192: '`', 219: '[', 220: '\\', 221: ']', 222: "'"};
  const NUMNAV = {45: '0', 35: '1', 40: '2', 34: '3', 37: '4', 12: '5', 39: '6', 36: '7', 38: '8', 33: '9', 46: '.'};
  const MODS = new Set([16, 17, 18, 91, 92, 160, 161, 162, 163, 164, 165]);

  function vkName(vk, ext) {
    if (vk >= 48 && vk <= 57) return String.fromCharCode(vk);
    if (vk >= 65 && vk <= 90) return String.fromCharCode(vk);
    if (vk >= 96 && vk <= 105) return 'Num ' + (vk - 96);
    if (vk >= 112 && vk <= 135) return 'F' + (vk - 111);
    if (vk === 13 && ext) return 'Num Enter';
    if (vk === 17 && ext) return 'Right Ctrl';
    if (vk === 18 && ext) return 'Right Alt';
    if (!ext && NUMNAV[vk] !== undefined && vk !== 12) return 'Num ' + NUMNAV[vk];
    return VKN[vk] || 'Key ' + vk;
  }
  const MODORDER = [162, 163, 160, 161, 164, 165, 91, 92];
  const parts = code => code.split('+').map(c => { const [vk, ext] = c.split(':'); return {vk: +vk, ext: ext === '1'}; })
    .sort((a, b) => (MODS.has(b.vk) - MODS.has(a.vk)) || (MODORDER.indexOf(a.vk) - MODORDER.indexOf(b.vk)));
  const codeName = code => parts(code).map(p => vkName(p.vk, p.ext)).join(' + ');
  // modifiers only: the key runs its action when tapped (how the thumb keys come set up)
  const isTap = code => !!code && parts(code).every(p => MODS.has(p.vk));
  const combo = keys => keys.map(k => vkName(k.vk, k.ext)).join(' + ');

  let layer = 1;
  const B = () => (layer === 2 ? st.binds2 : st.binds);
  let st = null, sel = 'M1', kb = null, home = null, learnT = 0, lastLearned = 0, lastFired = 0;
  const saveT = {};          // per key, so switching keys can't drop or misdirect a save
  let rec = null;            // macro recording in progress
  let grab = null;           // cancels a pending "press a key" for the step editor
  let stepSel = -1;          // selected macro step
  const draft = {};          // per key: unsaved editor state per type

  function summary(a, key = sel) {
    if (!a) return 'Default key';
    // a key that only sends modifiers holds nothing unless takeover is on
    if (a.hold !== undefined || a.takeover)
      a = {...a, hold: st && isTap(st.learned[key]) ? !!a.takeover : a.hold};
    switch (a.type) {
      case 'keys': return (a.hold ? 'Hold ' : '') + combo(a.keys);
      case 'mouse': return (a.hold ? 'Hold ' : '') + mouseName(a.what);
      case 'macro': return `Macro · ${pressCount(a.steps)} · ` +
        ({once: a.count > 1 ? `×${a.count}` : 'once', held: 'while held', toggle: 'toggle'})[a.repeat];
      case 'timer': return `Timer · ${a.seconds >= 60 ? Math.floor(a.seconds / 60) + ' min' + (a.seconds % 60 ? ' ' + a.seconds % 60 + ' s' : '') : a.seconds + ' s'}${a.label ? ' · ' + a.label : ''}`;
      case 'text': return '“' + (a.text.length > 22 ? a.text.slice(0, 22) + '…' : a.text) + '”';
      case 'media': return MEDIA.find(m => m[0] === a.what)[1];
      case 'launch': return 'Open ' + a.target.split(/[\\/]/).filter(Boolean).pop();
      case 'profile': return a.what === 'next' ? 'Next profile' : a.what === 'prev' ? 'Previous profile' : 'Profile: ' + a.what;
      case 'lights': return LIGHTS.find(m => m[0] === a.what)[1];
      case 'disable': return 'Disabled';
    }
    return '';
  }

  function init() {
    if (!kb) {
      home = $('#macedit').parentElement;
      kb = KB.create($('#macstage'), {interactive: true, onKey: id => { if (KEYS.includes(id)) pick(id); }});
      kb.svg.setAttribute('viewBox', '10 88 280 172');
      kb.svg.classList.add('macsvg');
      $('#macon').onchange = async e => { await api.set_setting('macros_enabled', e.target.checked); refreshBadge(); toast(e.target.checked ? 'Macro keys on' : 'Macro keys off: every key types normally', 'info'); };
      $('#mtest').onclick = () => { api.test_macro(sel); toast(`Testing ${sel}`, 'info', 1200); };
      $('#mstop').onclick = () => api.stop_macros();
      $('#mprofl').onclick = e => { e.preventDefault(); go('prof'); };
    }
  }

  async function open() {
    init();
    if ($('#macedit').parentElement !== home) home.appendChild($('#macedit'));
    st = await api.macro_state();
    $('#macon').checked = st.enabled;
    draw();
  }

  // Key Lab: show the editor for one key inside another panel
  async function edit(id, host) {
    init();
    host.appendChild($('#macedit'));
    st = await api.macro_state();
    $('#macon').checked = st.enabled;
    sel = id;
    draw();
  }
  const shown = () => !!$('#macedit').offsetParent;
  const isProg = id => KEYS.includes(id);

  function pick(id) {
    if (rec) stopRecording();
    if (grab) grab();
    if (id !== sel) stepSel = -1;
    sel = id;
    draw();
  }

  function draw() {
    if (!st) return;
    drawList();
    drawEditor();
  }

  function drawList() {
    $('#macprof').textContent = st.profile.toUpperCase();
    for (const k of KEYS) {
      kb.mark(k, 'sel', k === sel);
      kb.mark(k, 'tested', !!st.learned[k]);
      kb.mark(k, 'bound', !!(st.binds[k] || st.binds2[k] || k === st.layer_key));
    }
    const row = k => {
      const learned = st.learned[k], isL = k === st.layer_key, a = isL ? {} : B()[k];
      return `<div class="mrow ${k === sel ? 'on' : ''}" data-k="${k}">
        <div class="mkey ${a ? 'bound' : ''}">${k}</div>
        <div class="mtxt"><b>${isL ? 'Holds Layer 2' : esc(summary(a, k))}</b><small>${learned ? 'Sends ' + esc(codeName(learned)) : 'Not set up yet'}</small></div>
        <i class="mdot ${!learned ? 'off' : a ? 'on' : ''}"></i></div>`;
    };
    const layerBar = `<div class="mlayer"><button class="chip ${layer === 1 ? 'on' : ''}" data-ly="1">Layer 1</button>
      <button class="chip ${layer === 2 ? 'on' : ''}" data-ly="2">Layer 2</button>
      <select class="selbox" id="lykey" title="Hold this key to use Layer 2"><option value="">No layer key</option>${KEYS.filter(k => st.learned[k]).map(k => `<option value="${k}" ${k === st.layer_key ? 'selected' : ''}>Hold ${k} for Layer 2</option>`).join('')}</select>
      <button class="btn sm" id="mrec">● Record a macro</button>
      <small class="hint">Layer 2 gives every key a second job while the layer key is held. Record: type your keys, then press <span class="kbd">Ctrl</span>+<span class="kbd">Alt</span>+<span class="kbd">Insert</span> (with global hotkeys on) or use the button, then press the M or T key to save it.</small></div>`;
    $('#mlist').innerHTML = layerBar + '<div class="mgrp">MACRO KEYS</div>' + MKEYS.map(row).join('') + '<div class="mgrp">THUMB KEYS</div>' + TKEYS.map(row).join('');
    $$('#mlist .mrow').forEach(r => r.onclick = () => pick(r.dataset.k));
    $$('#mlist [data-ly]').forEach(b => b.onclick = () => {
      layer = +b.dataset.ly;
      for (const k of Object.keys(draft)) delete draft[k];
      if (rec) stopRecording();
      draw();
    });
    $('#lykey').onchange = async e => { await api.set_layer_key(e.target.value || null); st = await api.macro_state(); draw(); };
    $('#mrec').onclick = async () => { await api.record_toggle(); toast('Recording: type your keys. Ctrl+Alt+Insert finishes, Esc cancels.', 'info', 3500); };
    refreshBadge();
  }

  function refreshBadge() {
    if (!st) return;
    const n = KEYS.filter(k => (st.binds[k] || st.binds2[k] || k === st.layer_key) && st.learned[k]).length;
    const b = $('#macbadge'); b.textContent = n || ''; b.classList.toggle('show', n > 0 && st.enabled);
  }

  function drawLearn() {
    const learned = st.learned[sel], box = $('#mlearn');
    const learning = learnT && performance.now() - learnT < 20000;
    if (learning) {
      box.innerHTML = `<div class="learn active"><div class="pulse"><span>${sel}</span></div>
        <div><b>Press ${sel} on your keyboard now</b><small>Listening… press it once and let go. Nothing gets typed.</small></div>
        <button class="btn sm ghost" id="lcancel">Cancel</button></div>`;
      $('#lcancel').onclick = cancelLearn;
      return;
    }
    if (!learned) {
      box.innerHTML = `<div class="learn"><div class="lico">?</div>
        <div><b>Teach Anansi Reloaded this key</b><small>The ${sel[0] === 'T' ? 'thumb' : 'macro'} keys don't have codes of their own: each sends whatever key is stored for it on the keyboard. Press ${sel} once so the app knows which one.</small></div>
        <button class="btn primary sm" id="lgo">Set up ${sel}</button></div>`;
      $('#lgo').onclick = startLearn;
      return;
    }
    const nm = esc(codeName(learned)), tap = isTap(learned), multi = learned.includes('+');
    const id = !multi && KB.idOf(learned), clash = tap || multi || (id && !/^[MT]\d$/.test(id));
    const why = tap
      ? `That's the same signal as your real <b>${nm}</b>, so ${sel} runs its action when it's <b>tapped</b>: pressed and let go quickly, with no other key or click. A quick tap of your real ${nm} on its own does the same. ${(B()[sel] && B()[sel].takeover) || st.layer_key === sel
        ? `Because <b>Hold</b> is on, holding your real ${nm} on its own does it too.`
        : 'Holding it, or using it in shortcuts like Ctrl + C, works as normal.'}`
      : `That's the same signal as your real <b>${nm}</b>${multi ? '' : ' key'}, so while ${sel} has an action, pressing ${multi ? 'that combination' : 'that key'} runs it too. The keyboard stores it this way (Razer Synapse can change it), and software can't tell the two apart. Keep these in a game profile so ${nm} works normally everywhere else.`;
    box.innerHTML = `<div class="learn done"><div class="lico ok">✓</div>
      <div><b>${sel} sends <span class="kcap">${nm}</span></b><small>${clash ? why
        : `Only ${sel} sends this, so nothing else on your keyboard is affected.`}</small></div>
      <div class="lbtns"><button class="btn sm" id="lre">Re-learn</button><button class="btn sm ghost" id="lforget">Forget</button></div></div>`;
    box.querySelector('.learn').classList.toggle('clash', !!clash);
    $('#lre').onclick = startLearn;
    $('#lforget').onclick = async () => { await api.forget_macro_key(sel); st = await api.macro_state(); draw(); };
  }

  async function startLearn() {
    if (rec) stopRecording();
    learnT = performance.now();
    await api.learn_macro_key(sel);
    drawLearn();
    setTimeout(() => { if (learnT && performance.now() - learnT >= 20000) { cancelLearn(); toast(`Didn't hear ${sel}. Try again, and make sure the keyboard is plugged in.`, 'err', 4000); } }, 20100);
  }
  async function cancelLearn() { learnT = 0; await api.cancel_learn(); drawLearn(); }

  function drawEditor() {
    $('#mbadge').textContent = sel;
    $('#mname').textContent = kname(sel);
    const isLayerKey = st.layer_key === sel;
    $('#msub').textContent = isLayerKey ? 'Holds Layer 2' : summary(B()[sel]) + (layer === 2 ? ' · Layer 2' : '');
    $('#mname').textContent = kname(sel) + (layer === 2 ? ' · Layer 2' : '');
    drawLearn();
    $('#atypes').hidden = isLayerKey;
    const a = isLayerKey ? null : B()[sel], type = (draft[sel] && draft[sel].type) || (a ? a.type : 'none');
    $('#atypes').innerHTML = TYPES.map(([t, n, d]) => `<button class="atype ${t === type ? 'on' : ''}" data-t="${t}"><b>${n}</b><small>${d}</small></button>`).join('');
    $$('#atypes .atype').forEach(b => b.onclick = () => {
      if (rec) stopRecording();
      if (grab) grab();
      stepSel = -1;
      const t = b.dataset.t;
      draft[sel] = {type: t};
      if (t === 'none' || t === 'disable') save({type: t === 'disable' ? 'disable' : 'none'});
      else if (t === 'media') save({type: 'media', what: 'play'});
      else if (t === 'lights') save({type: 'lights', what: 'toggle'});
      else if (t === 'mouse') save({type: 'mouse', what: 'left'});
      else if (t === 'profile') save({type: 'profile', what: 'next'});
      else if (t === 'timer') save({type: 'timer', seconds: 30, label: '', popup: true, sound: false, again: 'restart'});
      drawEditor();
    });
    $('#mtest').disabled = !a;
    $('#mactsec').classList.toggle('dim', !st.learned[sel]);
    const cur = a && a.type === type ? a : null, ed = $('#aedit');
    ed.innerHTML = '';
    if (grab) grab();
    if (isLayerKey) { ed.innerHTML = `<p class="aphint"><b>${sel}</b> is your layer key: hold it and every other key does its Layer 2 action. Pick “No layer key” in the list to give ${sel} its own action again.</p>`; return; }
    ({none: edNone, timer: edTimer, keys: edKeys, macro: edMacro, mouse: edMouse, text: edText, media: edMedia, launch: edLaunch,
      profile: edProfile, lights: edLights, disable: edDisable})[type](ed, cur);
  }

  function save(action, quiet) {
    const key = sel, ly = layer, bs = ly === 2 ? st.binds2 : st.binds;
    clearTimeout(saveT[key + ly]);
    saveT[key + ly] = setTimeout(async () => {
      const r = await api.set_macro(key, action, ly);
      if (r) bs[key] = r; else delete bs[key];
      // a quiet save comes from an editor that is still being used: leave it as it is
      if (quiet) {
        drawList();
        if (key === sel && ly === layer) { $('#msub').textContent = summary(bs[key]); $('#mtest').disabled = !bs[key]; }
        return;
      }
      draw();
      toast(r ? `${key}: ${summary(r, key)}` : `${key} works as a normal key again`, 'ok', 1500);
    }, 250);
  }

  // ---------------------------------------------------------- editors
  function edNone(ed) { ed.innerHTML = `<p class="aphint">${sel} types whatever the keyboard sends for it, as if this app weren't running.</p>`; }
  function edDisable(ed) { ed.innerHTML = `<p class="aphint">${sel} is switched off: pressing it does nothing at all. Handy if you keep knocking it by accident.</p>`; }

  function chips(list, cur, on) {
    return `<div class="achips">${list.map(([v, n]) => `<button class="chip ${v === cur ? 'on' : ''}" data-v="${esc(v)}">${esc(n)}</button>`).join('')}</div>`;
  }
  function bindChips(ed, fn) { ed.querySelectorAll('.achips .chip').forEach(c => c.onclick = () => { ed.querySelectorAll('.achips .chip').forEach(x => x.classList.toggle('on', x === c)); fn(c.dataset.v); }); }

  // for keys that only send modifiers: holding is opt-in, because it takes over the real ones
  function takeoverRow(on) {
    const nm = esc(codeName(st.learned[sel] || ''));
    return `<div class="opt flat"><div class="k">Hold while ${sel} is held<small>Off: ${sel} runs on a tap, and holding it is still ${nm}. On: after a quarter of a second ${sel} holds your action instead. <b>Your real ${nm} then does the same when held on its own</b>, so use this only in a game profile.</small></div>
      <label class="toggle"><input type="checkbox" id="atake" ${on ? 'checked' : ''}><span class="sw"></span></label></div>`;
  }

  function edMouse(ed, a) {
    let what = a ? a.what : 'left', hold = a ? !!a.hold : false, take = a ? !!a.takeover : false;
    const tapKey = isTap(st.learned[sel]);
    ed.innerHTML = chips(MOUSE, what) +
      `<div class="opt flat" id="mholdw"><div class="k">Hold while ${sel} is held<small>The button stays down for as long as you hold ${sel}.</small></div>
      <label class="toggle"><input type="checkbox" id="mhold" ${hold ? 'checked' : ''}><span class="sw"></span></label></div>` +
      `<div id="mtakew">${tapKey ? takeoverRow(take) : ''}</div>`;
    const showHold = () => { $('#mholdw').hidden = !BTN[what] || tapKey; $('#mtakew').hidden = !BTN[what]; };
    const put = () => save({type: 'mouse', what, hold, takeover: take});
    bindChips(ed, v => { what = v; showHold(); put(); });
    $('#mhold').onchange = e => { hold = e.target.checked; put(); };
    if (tapKey) $('#atake').onchange = e => { take = e.target.checked; put(); };
    showHold();
  }

  function edMedia(ed, a) { ed.innerHTML = chips(MEDIA, a ? a.what : 'play'); bindChips(ed, v => save({type: 'media', what: v})); }
  function edLights(ed, a) { ed.innerHTML = chips(LIGHTS, a ? a.what : 'toggle'); bindChips(ed, v => save({type: 'lights', what: v})); }
  function edProfile(ed, a) {
    ed.innerHTML = chips([['next', 'Next profile'], ['prev', 'Previous profile'], ...st.profiles.map(p => [p, p])], a ? a.what : 'next');
    bindChips(ed, v => save({type: 'profile', what: v}));
  }

  function edTimer(ed, a) {
    const t = {seconds: 30, label: '', popup: true, sound: false, again: 'restart', ...(a || {})};
    ed.innerHTML = `<div class="row"><input class="txt" id="tsec" type="number" min="1" max="3600" value="${t.seconds}" style="width:96px"><span class="aphint" style="margin:0 10px">seconds</span>
      <input class="txt grow" id="tlbl" maxlength="30" placeholder="Name, e.g. Smoke grenade" value="${esc(t.label)}"></div>
      <div class="opt flat"><div class="k">Countdown popup<small>Shows the name when it starts and counts down the last 3 seconds.</small></div><label class="toggle"><input type="checkbox" id="tpop" ${t.popup ? 'checked' : ''}><span class="sw"></span></label></div>
      <div class="opt flat"><div class="k">Beep when ready</div><label class="toggle"><input type="checkbox" id="tbeep" ${t.sound ? 'checked' : ''}><span class="sw"></span></label></div>
      <div class="opt flat"><div class="k">Pressing again cancels it<small>Otherwise it restarts.</small></div><label class="toggle"><input type="checkbox" id="tagain" ${t.again === 'cancel' ? 'checked' : ''}><span class="sw"></span></label></div>
      <p class="aphint">Press ${sel} to start a cooldown. The macro LED blinks while it runs (faster for the last 5 seconds), then the whole keyboard pulses green and a popup says it's ready. The Anansi has one backlight colour, so it can't light a single key.</p>`;
    const go = quiet => save({type: 'timer', seconds: Math.max(1, Math.min(3600, +$('#tsec').value || 30)), label: $('#tlbl').value,
      popup: $('#tpop').checked, sound: $('#tbeep').checked, again: $('#tagain').checked ? 'cancel' : 'restart'}, quiet);
    ['#tsec', '#tlbl'].forEach(i => { $(i).oninput = () => go(true); $(i).onchange = () => go(false); });
    ['#tpop', '#tbeep', '#tagain'].forEach(i => $(i).onchange = () => go(true));
  }

  function edText(ed, a) {
    ed.innerHTML = `<textarea class="atext" id="atext" maxlength="2000" placeholder="Type the text ${sel} should type, e.g. gg wp!">${esc(a ? a.text : '')}</textarea>
      <div class="achips tokens">${TOKENS.map(([v, n]) => `<button class="chip" data-tok="${esc(v)}" title="${esc(v)}">${n}</button>`).join('')}</div>
      <p class="aphint">Typed exactly as written, in any language, emoji included. New lines press Enter. Click a button to add a smart bit that is filled in each time: the date, time, whatever is on your clipboard, a running counter (<code>{counter:name}</code> keeps separate counts) or a random pick (<code>{random:a|b|c}</code>).</p>`;
    $$('#aedit [data-tok]').forEach(b => b.onclick = () => {
      const t = $('#atext'), s = t.selectionStart, e = t.selectionEnd;
      t.value = t.value.slice(0, s) + b.dataset.tok + t.value.slice(e);
      t.focus(); t.selectionStart = t.selectionEnd = s + b.dataset.tok.length;
      save({type: 'text', text: t.value}, true);
    });
    $('#atext').oninput = e => save({type: 'text', text: e.target.value}, true);
    $('#atext').onchange = e => save({type: 'text', text: e.target.value});
  }

  function edLaunch(ed, a) {
    ed.innerHTML = `<div class="row"><input class="txt grow" id="alaunch" placeholder="C:\\Games\\game.exe  or  https://…" value="${esc(a ? a.target : '')}">
      <button class="btn sm" id="abrowse">Browse…</button></div>
      <p class="aphint">Opens a program, shortcut, file, folder or web address.</p>`;
    $('#alaunch').onchange = e => save({type: 'launch', target: e.target.value});
    $('#abrowse').onclick = async () => { const p = await api.pick_program(); if (p) { $('#alaunch').value = p; save({type: 'launch', target: p}); } };
  }

  const keyOf = e => ({vk: e.keyCode, ext: EXT.has(e.code)});

  function edKeys(ed, a) {
    let keys = a ? a.keys.slice() : [], hold = a ? !!a.hold : false, take = a ? !!a.takeover : false;
    const tapKey = isTap(st.learned[sel]);
    ed.innerHTML = `<div class="capture" tabindex="0" id="acap"><span id="acapt">${keys.length ? esc(combo(keys)) : 'Click here, then press the keys'}</span><small id="acaps"></small></div>
      <div class="opt flat" ${isTap(st.learned[sel]) ? 'hidden' : ''}><div class="k">Hold while ${sel} is held<small>The key stays down for as long as you hold ${sel}. Best for games (move, sprint, push-to-talk).</small></div>
      <label class="toggle"><input type="checkbox" id="ahold" ${hold ? 'checked' : ''}><span class="sw"></span></label></div>` +
      (tapKey ? takeoverRow(take) : '');
    const put = () => save({type: 'keys', keys, hold, takeover: take});
    if (tapKey) $('#atake').onchange = e => { take = e.target.checked; if (keys.length) put(); };
    const cap = $('#acap');
    let down = [], live = new Set();
    cap.onfocus = () => { $('#acaps').textContent = 'Listening… press a key or combination'; cap.classList.add('live'); };
    cap.onblur = () => { $('#acaps').textContent = ''; cap.classList.remove('live'); };
    cap.onkeydown = e => {
      e.preventDefault(); e.stopPropagation();
      if (e.repeat) return;
      if (!live.size) down = [];
      const k = keyOf(e);
      live.add(k.vk);
      if (!down.some(d => d.vk === k.vk)) down.push(k);
      $('#acapt').textContent = combo(down);
    };
    cap.onkeyup = e => {
      e.preventDefault(); e.stopPropagation();
      live.delete(e.keyCode);
      if (!live.size && down.length) {
        // modifiers first, then the rest in the order pressed
        keys = [...down.filter(k => MODS.has(k.vk)), ...down.filter(k => !MODS.has(k.vk))].slice(0, 6);
        $('#acapt').textContent = combo(keys);
        put();
        cap.blur();
      }
    };
    $('#ahold').onchange = e => { hold = e.target.checked; if (keys.length) put(); };
  }

  function edMacro(ed, a) {
    const m = a ? JSON.parse(JSON.stringify(a)) : {type: 'macro', steps: [], repeat: 'once', count: 1, timing: 'recorded', delay: 30};
    if (m.repeat === 'held' && isTap(st.learned[sel])) m.repeat = 'once';
    ed.innerHTML = `<div class="recbar"><button class="btn sm rec" id="arec"><i></i><span>Record</span></button>
        <span class="recinfo" id="arecinfo">${m.steps.length ? `${pressCount(m.steps)}` : 'Press Record, type the sequence, press Stop'}</span>
        <button class="btn sm ghost" id="aclear" ${m.steps.length ? '' : 'disabled'}>Clear</button></div>
      <div class="msteps" id="asteps"></div>
      <div class="medit">
        <div class="mrowx" id="aselbar" hidden><b id="aselname"></b>
          <button class="btn sm ghost" id="aleft">◀ Earlier</button><button class="btn sm ghost" id="aright">Later ▶</button>
          <button class="btn sm ghost" id="arekey">Change key</button>
          <label class="mdelay" id="adelbefw"><span id="adelbefl">Delay before (ms)</span><input class="num" id="adelbef" type="number" min="0" max="10000"></label>
          <button class="btn sm ghost danger" id="adel">Delete</button></div>
        <div class="mrowx"><span class="mlbl">INSERT</span>
          <select class="selbox" id="ainswhat"><option value="key">Key press</option>${MOUSE.filter(x => x[0] !== 'double').map(([v, n]) => `<option value="${v}">${n}</option>`).join('')}<option value="wait">Pause</option></select>
          <select class="selbox" id="ainswhere"><option value="after">after selected</option><option value="before">before selected</option></select>
          <button class="btn sm" id="ains">Insert</button></div>
      </div>
      <div class="mopts">
        <div><div class="mlbl">REPEAT</div><div class="seg sm" id="arep"><div class="thumb"></div>
          <button data-v="once">Once</button><button data-v="held" ${isTap(st.learned[sel]) ? 'hidden' : ''}>While held</button><button data-v="toggle">Toggle on/off</button></div></div>
        <div id="acountw"><div class="mlbl">TIMES</div><input class="num" id="acount" type="number" min="1" max="99" value="${m.count}"></div>
        <div><div class="mlbl">TIMING</div><select class="selbox" id="atiming">
          <option value="recorded">As recorded</option><option value="fixed">Fixed delay</option><option value="none">As fast as possible</option></select></div>
        <div id="adelayw"><div class="mlbl">DELAY (MS)</div><input class="num" id="adelay" type="number" min="0" max="10000" value="${m.delay}"></div>
      </div>`;
    const commit = () => { if (m.steps.length) save(m, true); };
    const steps = () => {
      const el = $('#asteps');
      if (stepSel >= m.steps.length) stepSel = -1;
      el.innerHTML = m.steps.length ? m.steps.map((s, i) => {
        const gap = i && m.timing !== 'none' && !s.wait ? `<span class="mgap">${m.timing === 'fixed' ? m.delay : s.ms}ms</span>` : '';
        const mark = s.wait || (s.mouse && !BTN[s.mouse]) ? '' : s.up ? '↑ ' : '↓ ';
        return `${gap}<span class="mstep ${s.up ? 'up' : 'dn'} ${i === stepSel ? 'sel' : ''}" data-i="${i}">${mark}${esc(stepName(s))}</span>`;
      }).join('') : '<span class="empty">No steps yet. Press Record, or insert steps below.</span>';
      const s = m.steps[stepSel];
      $('#aselbar').hidden = !s;
      if (s) {
        $('#aselname').textContent = `Step ${stepSel + 1}: ${s.wait ? 'Pause' : stepName(s)}${s.wait || (s.mouse && !BTN[s.mouse]) ? '' : s.up ? ' up' : ' down'}`;
        $('#aleft').disabled = stepSel === 0;
        $('#aright').disabled = stepSel === m.steps.length - 1;
        $('#arekey').hidden = s.wait || !!s.mouse;
        $('#adelbefw').hidden = !(s.wait || m.timing === 'recorded');
        $('#adelbefl').textContent = s.wait ? 'Length (ms)' : 'Delay before (ms)';
        $('#adelbef').value = s.ms;
      }
    };
    const changed = () => {
      $('#aclear').disabled = !m.steps.length;
      $('#arecinfo').textContent = m.steps.length ? `${pressCount(m.steps)}` : 'Press Record, type the sequence, press Stop';
      steps();
      if (m.steps.length) return save(m, true);
      save({type: 'none'}, true); draft[sel] = {type: 'macro'};
    };
    const nextKey = fn => {
      if (grab) grab();
      const done = () => { window.removeEventListener('keydown', down, true); window.removeEventListener('keyup', swallow, true); grab = null; };
      const swallow = e => { e.preventDefault(); e.stopPropagation(); };
      const down = e => { swallow(e); if (e.repeat) return; const k = keyOf(e); done(); fn(k); };
      window.addEventListener('keydown', down, true);
      window.addEventListener('keyup', swallow, true);
      grab = () => { done(); $('#arecinfo').textContent = ''; };
      $('#arecinfo').textContent = 'Press the key now…';
    };
    const insert = items => {
      const at = stepSel < 0 ? m.steps.length : $('#ainswhere').value === 'before' ? stepSel : stepSel + 1;
      if (m.steps.length + items.length > 400) return toast('A macro holds up to 400 steps', 'err');
      m.steps.splice(at, 0, ...items);
      stepSel = at + items.length - 1;
      changed();
    };
    $('#ains').onclick = () => {
      if (rec) stopRecording();
      const what = $('#ainswhat').value;
      if (what === 'key') nextKey(k => insert([{...k, up: false, ms: 30}, {...k, up: true, ms: 30}]));
      else if (what === 'wait') insert([{wait: true, ms: 100}]);
      else if (BTN[what]) insert([{mouse: what, up: false, ms: 30}, {mouse: what, up: true, ms: 30}]);
      else insert([{mouse: what, up: false, ms: 30}]);
    };
    const move = d => {
      const j = stepSel + d;
      if (j < 0 || j >= m.steps.length) return;
      [m.steps[stepSel], m.steps[j]] = [m.steps[j], m.steps[stepSel]];
      stepSel = j; changed();
    };
    $('#aleft').onclick = () => move(-1);
    $('#aright').onclick = () => move(1);
    $('#adel').onclick = () => {
      const other = partner(m.steps, stepSel);
      const gone = [stepSel, other].filter(i => i >= 0).sort((a, b) => b - a);
      gone.forEach(i => m.steps.splice(i, 1));
      stepSel = Math.min(gone[gone.length - 1], m.steps.length - 1);
      changed();
    };
    $('#arekey').onclick = () => nextKey(k => {
      const other = partner(m.steps, stepSel);
      for (const i of [stepSel, other]) if (i >= 0) Object.assign(m.steps[i], k);
      changed();
    });
    $('#adelbef').onchange = e => { m.steps[stepSel].ms = Math.max(0, Math.min(10000, +e.target.value || 0)); changed(); };
    $('#asteps').onclick = e => {
      const c = e.target.closest('.mstep');
      if (rec || !c) return;
      stepSel = +c.dataset.i; steps();
    };
    const opts = () => {
      $$('#arep button').forEach(b => b.classList.toggle('on', b.dataset.v === m.repeat));
      segSync($('#arep'));
      $('#acountw').style.display = m.repeat === 'once' ? '' : 'none';
      $('#adelayw').style.display = m.timing === 'fixed' ? '' : 'none';
      $('#atiming').value = m.timing;
      steps();
    };
    $$('#arep button').forEach(b => b.onclick = () => { m.repeat = b.dataset.v; opts(); commit(); });
    $('#acount').onchange = e => { m.count = Math.max(1, Math.min(99, +e.target.value || 1)); e.target.value = m.count; commit(); };
    $('#atiming').onchange = e => { m.timing = e.target.value; opts(); commit(); };
    $('#adelay').onchange = e => { m.delay = Math.max(0, Math.min(10000, +e.target.value || 0)); e.target.value = m.delay; opts(); commit(); };
    $('#aclear').onclick = () => { m.steps = []; stepSel = -1; changed(); };
    $('#arec').onclick = () => rec ? stopRecording() : (stepSel = -1, startRecording(m, () => {
      opts(); $('#aclear').disabled = !m.steps.length;
      $('#arecinfo').textContent = m.steps.length ? `${pressCount(m.steps)}` : 'Nothing recorded';
      commit();
      if (m.steps.length) toast(`${sel}: macro saved`, 'ok', 1500);
    }));
    requestAnimationFrame(opts);
  }

  function startRecording(m, done) {
    if (grab) grab();
    const btn = $('#arec'), pad = $('#asteps'), buttons = new Set();
    $('#aselbar').hidden = true;
    m.steps = [];
    let last = 0;
    const held = new Set();
    const add = step => {
      const now = performance.now();
      m.steps.push({...step, ms: m.steps.length ? Math.min(10000, Math.round(now - last)) : 0});
      last = now;
      $('#arecinfo').textContent = `Recording… ${pressCount(m.steps)}`;
      if (m.steps.length >= 400) stopRecording();
    };
    // mouse buttons and the wheel are recorded while the pointer is over the step list
    const onDown = e => { e.preventDefault(); const b = MBUTTON[e.button]; if (b) { buttons.add(b); add({mouse: b, up: false}); } };
    const onUp = e => { const b = MBUTTON[e.button]; if (buttons.has(b)) { e.preventDefault(); buttons.delete(b); add({mouse: b, up: true}); } };
    const onWheel = e => { e.preventDefault(); add({mouse: e.deltaY < 0 ? 'wheelup' : e.deltaY > 0 ? 'wheeldown' : e.deltaX < 0 ? 'wheelleft' : 'wheelright', up: false}); };
    const onMenu = e => e.preventDefault();
    pad.classList.add('recording');
    pad.innerHTML = '<span class="empty">Type now. To record mouse clicks or scrolling, do them inside this box.</span>';
    pad.addEventListener('mousedown', onDown);
    window.addEventListener('mouseup', onUp, true);
    pad.addEventListener('wheel', onWheel, {passive: false});
    pad.addEventListener('contextmenu', onMenu);
    const onKey = e => {
      if (e.repeat) { e.preventDefault(); return; }
      e.preventDefault(); e.stopPropagation();
      const up = e.type === 'keyup', k = keyOf(e);
      if (up && !held.has(k.vk)) return;           // a key that was already down when recording started
      up ? held.delete(k.vk) : held.add(k.vk);
      add({...k, up});
    };
    window.addEventListener('keydown', onKey, true);
    window.addEventListener('keyup', onKey, true);
    btn.classList.add('on'); btn.querySelector('span').textContent = 'Stop';
    $('#arecinfo').textContent = 'Recording… type the sequence now';
    rec = {stop() {
      window.removeEventListener('keydown', onKey, true);
      window.removeEventListener('keyup', onKey, true);
      pad.removeEventListener('mousedown', onDown);
      window.removeEventListener('mouseup', onUp, true);
      pad.removeEventListener('wheel', onWheel);
      pad.removeEventListener('contextmenu', onMenu);
      pad.classList.remove('recording');
      // release anything still held at the end, so the macro never leaves a key down
      for (const vk of held) m.steps.push({vk, ext: false, up: true, ms: 0});
      for (const b of buttons) m.steps.push({mouse: b, up: true, ms: 0});
      btn.classList.remove('on'); btn.querySelector('span').textContent = 'Record';
      done();
    }};
  }
  function stopRecording() { if (rec) { const r = rec; rec = null; r.stop(); } }

  // ---------------------------------------------------------- live state from the frame loop
  function frame(m) {
    if (m.learned && m.learned[2] !== lastLearned) {
      const first = !lastLearned;
      lastLearned = m.learned[2];
      if (!first || learnT) {
        learnT = 0;
        api.macro_state().then(s => {
          st = s;
          if (shown()) { draw(); toast(`${m.learned[0]} learned: it sends ${codeName(m.learned[1])}`, 'ok'); }
        });
      }
    }
    if (learnT && !m.learning && shown() && performance.now() - learnT > 1500 && performance.now() - learnT < 20000) {
      // the service stopped listening (e.g. it restarted): reflect that
      learnT = 0; drawLearn();
    }
    if (m.fired && m.fired[1] !== lastFired) {
      lastFired = m.fired[1];
      if (kb) { kb.mark(m.fired[0], 'fire', true); setTimeout(() => kb.mark(m.fired[0], 'fire', false), 260); }
      const row = document.querySelector(`#mlist .mrow[data-k="${m.fired[0]}"]`);
      if (row) { row.classList.remove('fire'); void row.offsetWidth; row.classList.add('fire'); }
    }
    const stopb = $('#mstop');
    if (stopb) stopb.hidden = !(m.running && m.running.length);
  }

  return {open, edit, isProg, frame, vkName, summary, codeName};
})();
