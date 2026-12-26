let last = '';
let current = null;
let relinking = false; // the host asked to link another TV
const say = text => { $('message').textContent = text; };

async function run(button, path, data) {
  button.disabled = true;
  let ok = true;
  try { await api(path, data); say(''); } catch (err) { say(err.message); ok = false; }
  await refresh();
  button.disabled = false;
  return ok;
}

const remove = (button, song) => run(button, 'remove', { n: song.n });

function render(s) {
  const tv = s.settings.tv || t('the TV');
  $('party').textContent = s.settings.party;
  $('tv').textContent = !s.linked ? ''
    : s.connected ? t('Connected to {}', tv) : t('Not connected');
  // The TV comes first: until it's connected, the panel opens with how to connect it.
  const linking = !s.linked || relinking;
  $('connect').hidden = s.connected && !relinking;
  $('connect-title').textContent = linking ? t('Link your TV') : t('Looking for {}', tv);
  $('searching').hidden = $('screen').hidden = linking;
  $('steps').hidden = $('link').hidden = !linking;
  $('tv-actions').hidden = !s.linked;
  $('another').textContent = relinking ? t('Cancel') : t('Link another TV');
  $('change').hidden = !s.connected || relinking;
  $('now').hidden = !s.playing && (!s.connected || s.waiting.length > 0 || relinking);
  $('up-next').hidden = !s.playing && !s.waiting.length;
  if (s.skipped) say(skippedNotice(s.skipped));

  const song = s.playing;
  if (song) {
    const card = el('div', 'now' + (s.paused ? ' paused' : ''));
    const sleeve = el('div', 'sleeve');
    sleeve.append(el('div', 'disc'), cover(song, 'hq'));
    const by = el('p', '', song.channel);
    by.append(el('span', 'who', t('Picked by {}', song.name)));
    card.append(sleeve, el('strong', '', song.title), by);
    $('playing').replaceChildren(card);
  } else {
    const pick = Object.assign(el('a', 'primary button', t('Pick a song from here')), { href: '/', target: '_blank' });
    $('playing').replaceChildren(firstSong(pick));
  }
  $('controls').hidden = !song;
  $('pause').replaceChildren(icon(s.paused ? 'play' : 'pause'), s.paused ? t('Resume') : t('Pause'));
  $('waiting').replaceChildren(...s.waiting.map((song, i) => queueRow({ ...song, mine: false }, i, remove)));
  if (!s.waiting.length) $('waiting').append(el('li', 'empty', t('Songs people pick with the QR code show up here.')));
}

async function refresh() {
  try {
    const { progress, ...s } = await api('state?progress');
    if (!current) fillSettings(s.settings);
    current = s;
    const text = JSON.stringify(s);
    if (text !== last) { last = text; render(s); }
    const [position, duration] = progress || [0, 0];
    $('progress').hidden = !duration;
    if (duration) {
      $('bar').value = position / duration;
      $('time').textContent = `${clock(position)} / ${clock(duration)}`;
    }
  } catch {
    last = '';
    $('tv').textContent = t("The program isn't running. Open it again.");
  }
}

function fillSettings(settings) {
  for (const field of $('settings').querySelectorAll('[name]')) field.value = settings[field.name];
}
$('settings').onsubmit = async e => {
  e.preventDefault();
  const button = e.target.querySelector('button');
  button.disabled = true;
  const { party, tv, language, per_person, minutes } = e.target.elements;
  try {
    fillSettings(await api('settings', {
      party: party.value, tv: tv.value, language: language.value,
      per_person: Number(per_person.value), minutes: Number(minutes.value),
    }));
    if (language.value !== current?.settings.language) location.reload();
    $('saved').textContent = t('Saved. Phones update in a few seconds.');
  } catch (err) { $('saved').textContent = err.message; }
  button.disabled = false;
  refresh();
};
$('language').textContent = spanish ? 'English' : 'Español';
$('language').onclick = async e => {
  if (current && await run(e.target, 'settings', { ...current.settings, language: spanish ? 'en' : 'es' })) location.reload();
};
$('settings').oninput = () => { $('saved').textContent = ''; };

$('skip').append(icon('skip'), t('Skip to the next song'));
$('skip').onclick = e => run(e.currentTarget, 'control', { action: 'skip', n: current?.playing?.n });
$('pause').onclick = e => run(e.currentTarget, 'control', { action: current?.paused ? 'resume' : 'pause' });
$('link').onsubmit = async e => {
  e.preventDefault();
  if (await run(e.target.querySelector('button'), 'link', { code: $('code').value })) {
    relinking = false;
    $('code').value = '';
    last = '';
    refresh();
  }
};
$('change').onclick = $('another').onclick = async () => {
  relinking = !relinking;
  last = '';
  say('');
  await refresh();
  if (relinking) $('code').focus();
};
$('unlink').onclick = async e => {
  if (await run(e.target, 'unlink', {})) {
    relinking = false;
    last = '';
    await refresh();
    say(t('TV removed. The queue is still here.'));
  }
};
$('quit').onclick = async e => {
  if (await run(e.target, 'quit', {})) say(t('Turned off. The queue is saved for next time.'));
};
$('my-phone').ontoggle = () => { $('my-qr').src = '/host-qr.svg'; };

api('address').then(a => { $('url').textContent = a.url; }).catch(() => {});
refresh();
setInterval(refresh, 1000);
