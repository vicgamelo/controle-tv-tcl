const $ = id => document.getElementById(id);

let toastTimer;
function toast(text) {
  $('toast').textContent = text;
  $('toast').classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $('toast').classList.remove('show'), 4000);
}

async function post(path, body) {
  try {
    const res = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}),
    });
    const data = await res.json();
    if (!res.ok) { toast(data.error || 'Erro'); return null; }
    return data;
  } catch (e) {
    toast('O servidor do controle não respondeu');
    return null;
  }
}

const sendKey = key => {
  if (navigator.vibrate) navigator.vibrate(8);
  return post('/api/key', { key });
};

// teclas: toque envia uma vez; segurar repete nas que fazem sentido (setas, volume, canal)
document.querySelectorAll('[data-key]').forEach(btn => {
  let hold, repeat;
  const release = () => { clearTimeout(hold); clearInterval(repeat); btn.classList.remove('is-pressed'); };
  btn.addEventListener('pointerdown', e => {
    e.preventDefault();
    btn.classList.add('is-pressed');
    sendKey(btn.dataset.key);
    if (btn.hasAttribute('data-repeat')) {
      hold = setTimeout(() => { repeat = setInterval(() => sendKey(btn.dataset.key), 140); }, 450);
    }
  });
  ['pointerup', 'pointerleave', 'pointercancel'].forEach(ev => btn.addEventListener(ev, release));
  btn.addEventListener('keydown', e => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    e.preventDefault();
    e.stopPropagation();
    if (!e.repeat) sendKey(btn.dataset.key);
  });
  btn.addEventListener('contextmenu', e => e.preventDefault());
});

// atalhos do teclado físico
const shortcuts = {
  ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right', Enter: 'ok',
  Escape: 'back', Backspace: 'back', h: 'home', m: 'mute', '+': 'vol_up', '=': 'vol_up', '-': 'vol_down', ' ': 'play_pause',
};
document.addEventListener('keydown', e => {
  if (e.target.tagName === 'INPUT' || e.metaKey || e.ctrlKey || e.altKey) return;
  const key = shortcuts[e.key] || (/^[0-9]$/.test(e.key) ? e.key : null);
  if (key) { e.preventDefault(); sendKey(key); }
});

// digitar na TV
$('textForm').addEventListener('submit', async e => {
  e.preventDefault();
  const text = $('text').value;
  if (text && await post('/api/text', { text })) $('text').value = '';
});
// ocultar o que foi digitado (senhas)
$('reveal').addEventListener('click', () => {
  const hidden = $('text').type !== 'password';
  $('text').type = hidden ? 'password' : 'text';
  $('reveal').setAttribute('aria-pressed', String(hidden));
  $('reveal').setAttribute('aria-label', hidden ? 'Mostrar texto' : 'Ocultar texto');
  $('text').focus();
});

// pareamento
$('pairStart').addEventListener('click', async () => {
  $('pairStart').disabled = true;
  const ok = await post('/api/pair/start');
  $('pairStart').disabled = false;
  if (!ok) return;
  $('pairText').textContent = 'Digite o código de 6 caracteres que apareceu na TV.';
  $('pairStart').hidden = true;
  $('pairForm').hidden = false;
  $('pairCode').focus();
});
$('pairForm').addEventListener('submit', async e => {
  e.preventDefault();
  if (await post('/api/pair/finish', { code: $('pairCode').value })) {
    $('pairCode').value = '';
    refresh();
  }
});

// apps
let renderedApps = '';
function renderApps(apps, current) {
  const signature = JSON.stringify(apps);
  if (signature !== renderedApps) {
    renderedApps = signature;
    $('apps').replaceChildren(...apps.map(app => {
      const tile = document.createElement('button');
      tile.className = 'tile';
      tile.dataset.id = app.id;
      tile.title = app.name;
      const badge = document.createElement('span');
      badge.className = 'badge';
      badge.style.setProperty('--c', app.color);
      badge.textContent = app.initials;
      const label = document.createElement('span');
      label.className = 'label';
      label.textContent = app.name;
      tile.append(badge, label);
      tile.addEventListener('click', async () => {
        tile.classList.add('is-loading');
        await post('/api/app', { id: app.id });
        tile.classList.remove('is-loading');
        refresh();
      });
      return tile;
    }));
    $('appsEmpty').hidden = apps.length > 0;
  }
  document.querySelectorAll('.tile').forEach(tile => tile.classList.toggle('is-active', tile.dataset.id === current));
}
$('refreshApps').addEventListener('click', async () => {
  $('refreshApps').classList.add('is-busy');
  await post('/api/apps/refresh');
  $('refreshApps').classList.remove('is-busy');
  refresh();
});

// estado da TV
const systemApps = { 'com.google.android.tvlauncher': 'Início', 'com.google.android.katniss': 'Assistente' };
async function refresh() {
  let s;
  try {
    s = await (await fetch('/api/status')).json();
  } catch (e) {
    $('dot').className = 'dot off';
    $('state').textContent = 'O servidor do controle não respondeu';
    return;
  }
  $('name').textContent = s.name;
  document.title = 'Controle · ' + s.name;
  $('pair').hidden = !s.needs_pairing;
  if (!s.needs_pairing) { $('pairStart').hidden = false; $('pairForm').hidden = true; }
  $('dot').className = 'dot ' + (s.connected ? 'on' : 'off');
  const current = (s.apps.find(app => app.id === s.app) || {}).name || systemApps[s.app];
  $('state').textContent = s.needs_pairing ? 'Precisa parear'
    : !s.connected ? (s.error || 'Conectando…')
    : s.on === false ? 'Conectada · em espera'
    : 'Conectada' + (current ? ' · ' + current : '');
  $('vol').textContent = s.volume == null ? 'VOL' : s.muted ? 'MUDO' : 'VOL ' + s.volume;
  $('mute').classList.toggle('is-on', !!s.muted);
  renderApps(s.apps, s.app);
  $('fieldState').classList.toggle('ready', !!s.keyboard);
  $('fieldState').textContent = !s.keyboard
    ? 'Selecione o campo de texto na TV e aperte OK.'
    : 'Campo aberto na TV' + (s.field_label ? ': ' + s.field_label : '')
      + (s.field_length != null ? ' · ' + s.field_length + (s.field_length === 1 ? ' caractere' : ' caracteres') : '');
}
refresh();
setInterval(refresh, 1500);
