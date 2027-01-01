let name = localStorage.getItem('name') || '';
let last = '';
let seen = null;

const say = text => { $('message').textContent = text; };

function showName(editing) {
  document.body.classList.toggle('signing', !name);
  $('sign-in').hidden = !editing;
  $('search').hidden = editing;
  $('rename').hidden = editing;
  $('rename').textContent = name;
  $('rename').setAttribute('aria-label', t('Change name: {}', name));
  if (editing) $('name').value = name;
}
$('sign-in').onsubmit = e => {
  e.preventDefault();
  const typed = $('name').value.trim();
  if (!typed) return;
  name = typed;
  localStorage.setItem('name', name);
  showName(false);
  $('query').focus();
};
$('rename').onclick = () => { showName(true); $('name').focus(); };

$('search').onsubmit = async e => {
  e.preventDefault();
  const button = e.target.querySelector('button');
  $('query').blur();
  button.disabled = true;
  $('results').replaceChildren();
  say(t('Searching…'));
  try {
    const songs = await api('search?q=' + encodeURIComponent($('query').value));
    say(songs.length ? '' : t("Nothing found. Try the artist's name."));
    $('results').replaceChildren(...songs.map(result));
  } catch (err) { say(err.message); }
  button.disabled = false;
};

function result(song) {
  const li = el('li');
  const add = el('button', 'primary', t('Add'));
  add.setAttribute('aria-label', t('Add {}', song.title));
  add.onclick = async () => {
    add.disabled = true;
    try {
      await api('add', { id: song.id, name });
      $('results').replaceChildren();
      $('query').value = '';
      await refresh();
      say(t("Done, it's in the queue."));
    } catch (err) {
      say(err.message);
      add.disabled = false;
    }
    $('message').scrollIntoView({ block: 'center' });
  };
  li.append(cover(song), songInfo(song), add);
  return li;
}

function turnText(ahead) {
  if (ahead < 0) return '';
  if (ahead === 0) return t('Yours is next.');
  return ahead === 1 ? t('1 song before yours.') : t('{} songs before yours.', ahead);
}

async function remove(button, song) {
  button.disabled = true;
  try { await api('remove', { n: song.n }); say(''); } catch (err) { say(err.message); }
  refresh();
}

function nowPlaying(song) {
  const div = el('div', 'song');
  const text = el('div');
  text.append(el('b', '', song.title), el('span', '', t('Picked by {}', song.name)));
  div.append(cover(song), text);
  return div;
}

function render(s) {
  const tv = s.settings.tv || t('the TV');
  $('party').textContent = s.settings.party;
  $('to-panel').hidden = !s.host;
  $('playing-title').textContent = t('Playing on {}', tv);
  const alert = s.connected ? skippedNotice(s.skipped)
    : t('Not connected to {} yet. Go ahead and pick: your song will be saved.', tv);
  $('alert').textContent = alert;
  $('alert').hidden = !alert;

  $('now-bar').hidden = !s.playing;
  if (s.playing) $('playing').replaceChildren(nowPlaying(s.playing));
  $('controls').hidden = !(s.host && s.playing);
  $('skip').dataset.n = s.playing ? s.playing.n : '';
  iconOnly($('pause'), s.paused ? 'play' : 'pause', s.paused ? t('Resume') : t('Pause'));
  $('pause').dataset.action = s.paused ? 'resume' : 'pause';

  $('turn').textContent = turnText(s.waiting.findIndex(song => song.mine));
  $('waiting').replaceChildren(...s.waiting.map((song, i) => {
    const li = queueRow(song, i, (song.mine || s.host) && remove);
    if (seen && !seen.has(song.n)) li.classList.add('new');
    return li;
  }));
  const quiet = !s.playing && !s.waiting.length;
  $('waiting-title').hidden = quiet;
  $('turns').hidden = !s.waiting.length;
  $('first').replaceChildren(...(quiet ? [firstSong()] : []));
  if (s.playing && !s.waiting.length) $('waiting').append(el('li', 'empty', t('Pick a song and it shows up here with your name.')));
  seen = new Set(s.waiting.map(song => song.n));
}

async function refresh() {
  try {
    const s = await api('state');
    const text = JSON.stringify(s);
    if (text !== last) { last = text; render(s); }
  } catch (err) {
    last = '';
    $('alert').textContent = err.message;
    $('alert').hidden = false;
  }
}

async function control(button, action) {
  const n = Number(button.dataset.n);
  button.disabled = true;
  try { await api('control', { action, n }); say(''); } catch (err) { say(err.message); }
  await refresh();
  button.disabled = false;
}
$('pause').onclick = e => control(e.currentTarget, e.currentTarget.dataset.action);
$('skip').onclick = e => control(e.currentTarget, 'skip');

iconOnly($('skip'), 'skip', t('Skip song'));
showName(!name);
refresh();
setInterval(() => { if (!document.hidden) refresh(); }, 3000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
