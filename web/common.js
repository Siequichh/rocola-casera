const $ = id => document.getElementById(id);
function el(tag, className, text) {
  const e = document.createElement(tag);
  if (className) e.className = className;
  if (text !== undefined) e.textContent = text;
  return e;
}
const clock = s => Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');

// Text is written in English and looked up in es.js when the server sends the page as Spanish.
const spanish = document.documentElement.lang === 'es';
const t = (text, value) => ((spanish && ES[text]) || text).replace('{}', () => value);

if (spanish) {
  const nodes = document.createTreeWalker(document.documentElement, NodeFilter.SHOW_TEXT);
  while (nodes.nextNode()) {
    const text = nodes.currentNode.data.trim();
    if (ES[text]) nodes.currentNode.data = nodes.currentNode.data.replace(text, () => ES[text]);
  }
  for (const name of ['placeholder', 'alt', 'aria-label']) {
    for (const e of document.querySelectorAll(`[${name}]`)) e.setAttribute(name, t(e.getAttribute(name)));
  }
  document.documentElement.classList.add('translated');
}

async function api(path, data) {
  let r;
  try {
    r = await fetch('/api/' + path, data && {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
    });
  } catch { throw new Error(t("Can't reach the laptop. Check that you're on the home WiFi.")); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(t(j.error || 'Something went wrong. Try again.'));
  return j;
}

const PATHS = {
  play: 'M7 4v16l13-8z',
  pause: 'M6 4h4v16H6zM14 4h4v16h-4z',
  skip: 'M4 4v16l11-8zM17 4h3v16h-3z',
  close: 'M5 6.4 6.4 5 12 10.6 17.6 5 19 6.4 13.4 12l5.6 5.6-1.4 1.4-5.6-5.6L6.4 19 5 17.6l5.6-5.6z',
};
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  path.setAttribute('d', PATHS[name]);
  svg.append(path);
  return svg;
}
function iconOnly(button, name, label) {
  button.replaceChildren(icon(name));
  button.setAttribute('aria-label', label);
  button.title = label;
}

const cover = (song, size = 'mq') => Object.assign(el('img'), { src: `https://i.ytimg.com/vi/${song.id}/${size}default.jpg`, alt: '' });
const skippedNotice = title => title && t("“{}” wouldn't play on the TV, so it was skipped.", title);
function firstSong(action) {
  const div = el('div', 'first');
  const text = el('div');
  text.append(el('strong', '', t('Who goes first?')), el('p', '', t('The first song starts right away.')));
  if (action) text.append(action);
  div.append(text, el('div', 'disc'));
  return div;
}
function songInfo(song) {
  const info = el('div', 'info');
  info.append(el('b', '', song.title), el('small', '', `${song.channel}, ${clock(song.duration)}`));
  return info;
}
function queueRow(song, i, onRemove) {
  const li = el('li', song.mine ? 'mine' : '');
  li.append(el('span', 'order', i + 1), cover(song), songInfo(song),
    el('span', 'who', song.mine ? t('{} (you)', song.name) : song.name));
  if (onRemove) {
    const button = el('button', 'remove');
    iconOnly(button, 'close', t('Remove {}', song.title));
    button.onclick = () => onRemove(button, song);
    li.append(button);
  }
  return li;
}
