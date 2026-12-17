const scenarios = window.examples;
const el = id => document.getElementById(id);
const date = (day) => current.month + ' ' + day;
const labels = {conflict: 'Conflict', unknown: 'Unknown', revoked: 'Revoked'};
const reasons = {
  support: 'Selected source', superseded: 'Earlier rule',
  observation: 'Observation', proposal: 'Approved proposal',
  pending: 'Takes effect later', conflict: 'Disputed', revocation: 'Route withdrawn'
};
let current;

function evidence(m, reason) {
  const row = el('row').content.cloneNode(true);
  row.querySelector('article').classList.add(reason);
  row.querySelector('.ref').textContent = m.id;
  row.querySelector('time').textContent = date(m.received);
  row.querySelector('q').textContent = m.text;
  row.querySelector('.why').textContent = reasons[reason];
  return row;
}

function update() {
  const on = Number(el('on').value), known = Number(el('known').value);
  const [status, value, sources, trace] = current.states[current.grid[known - 1][on - 1]];
  for (const [id, n] of [['on', on], ['known', known]]) {
    el(id + 'Day').textContent = date(n);
    el(id).setAttribute('aria-valuetext', date(n));
    el(id).style.setProperty('--fill', ((n - 1) * 100 / 9) + '%');
  }
  el('value').textContent = value ?? labels[status];
  el('answer').className = status;
  el('basis').textContent = status === 'unknown' ? 'No applicable evidence yet' :
    (status === 'conflict' ? 'Conflicting sources  ' : 'Based on  ') + sources.join(' + ');
  if (status === 'answered' || status === 'revoked') {
    const source = current.messages.find(m => m.id === sources[0]);
    const prefix = status === 'revoked' ? 'No active route since ' : 'Effective ';
    el('detail').textContent = prefix + date(source.effective);
  } else {
    el('detail').textContent = status === 'conflict' ?
      'Two rules share an effective date. Ask for clarification.' : 'Try a later date or knowledge cutoff.';
  }
  el('ledger').replaceChildren(...trace.map(([i, r]) => evidence(current.messages[i], r)));
  if (!trace.length) el('ledger').textContent = 'No messages received by ' + date(known) + '.';
  el('count').textContent = trace.length + (trace.length === 1 ? ' message' : ' messages');
  el('before').setAttribute('aria-pressed', on === current.on && known === current.before);
  el('after').setAttribute('aria-pressed', on === current.on && known === current.after);
}

function jump(when) {
  el('on').value = current.on;
  el('known').value = current[when];
  update();
}

function choose(id) {
  current = scenarios[id];
  el('question').textContent = current.question;
  el('hint').textContent = current.hint;
  document.querySelectorAll('[data-demo]').forEach(b =>
    b.setAttribute('aria-pressed', b.dataset.demo === id));
  document.querySelectorAll('.ticks').forEach(t => {
    t.replaceChildren(...Array.from({length: 10}, (_, i) => {
      const mark = document.createElement('span');
      mark.textContent = i + 1;
      return mark;
    }));
  });
  jump('after');
}

document.querySelectorAll('[data-demo]').forEach(b => b.onclick = () => choose(b.dataset.demo));
for (const id of ['before', 'after']) el(id).onclick = () => jump(id);
for (const id of ['on', 'known']) el(id).oninput = update;
choose('build');
