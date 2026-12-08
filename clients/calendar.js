// Calendar view: the week, by person, with add, edit, cancel and delete by hand. No model in any
// of it: reads are GET /api/calendar, writes are guarded POSTs to /api/calendar, and every write
// lands in the calendar's history with "app" as who, so the last one can be undone from here.
'use strict';

(() => {
  const body = () => document.getElementById('calBody');
  const HEADERS = { 'Content-Type': 'application/json', 'X-Hestia-Calendar': '1' };
  const REPEATS = ['every week', 'every other week', 'weekdays', 'every day', 'monthly',
    'the first Monday of the month', 'yearly', '2 on 2 off'];
  let data = { occurrences: [], roster: [], history: [] };
  let start = mondayOf(new Date());
  let person = '';
  try { person = localStorage.getItem('hestia.cal.person') || ''; } catch (e) { /* private mode */ }

  function mondayOf(d) {
    const x = new Date(d.getFullYear(), d.getMonth(), d.getDate());
    x.setDate(x.getDate() - ((x.getDay() + 6) % 7));
    return x;
  }
  const iso = (d) => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
  const dayLabel = (d) => d.toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' });
  const clock = (s) => {
    const [h, m] = s.slice(11, 16).split(':').map(Number);
    return ((h % 12) || 12) + (m ? ':' + String(m).padStart(2, '0') : '') + (h < 12 ? 'am' : 'pm');
  };
  const name = (key) => (data.roster.find(r => r.person === key) || {}).display || key;
  const names = (keys) => keys.map(name).join(', ');

  async function post(path, payload) {
    const r = await fetch(path, { method: 'POST', headers: HEADERS, body: JSON.stringify(payload || {}) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok || !j.ok) throw new Error(j.error || ('HTTP ' + r.status));
    return j;
  }

  function chips() {
    const all = [{ person: '', display: 'Everyone' }, ...data.roster];
    return '<div class="chips" role="radiogroup" aria-label="Whose calendar">' + all.map(r =>
      '<button type="button" class="chip" role="radio" data-person="' + esc(r.person) + '" aria-checked="' +
      (r.person === person) + '">' + esc(r.display) + '</button>').join('') + '</div>';
  }

  function row(o) {
    const when = o.all_day ? 'all day' : clock(o.start) + '-' + clock(o.end);
    const tags = (o.repeats ? ' <span class="when">repeats</span>' : '') + (o.moved ? ' <span class="when">moved</span>' : '') +
      (o.kind === 'schedule' ? ' <span class="when">schedule</span>' : '');
    const meta = [o.people.length ? names(o.people) : '', o.location].filter(Boolean).join(' · ');
    return '<li><button type="button" class="cal-occ" data-event="' + o.event_id + '" data-orig="' + esc(o.original_start) +
      '"><span class="cal-when">' + esc(when) + '</span><span class="cal-what"><span>' + esc(o.title) + tags + '</span>' +
      (meta ? '<small class="meta">' + esc(meta) + '</small>' : '') + '</span></button></li>';
  }

  function render() {
    const days = [...Array(7)].map((_, i) => addDays(start, i));
    let h = '<div class="view-head" style="margin-top:8px"><button class="pill-btn" data-nav="-7" aria-label="Previous week">‹</button>' +
      '<strong style="margin:0 8px">' + esc(dayLabel(days[0])) + ' – ' + esc(dayLabel(days[6])) + '</strong>' +
      '<button class="pill-btn" data-nav="7" aria-label="Next week">›</button><span class="spacer"></span>' +
      '<button class="pill-btn" data-nav="0">This week</button></div>';
    h += chips();
    const last = data.history.find(x => !x.undone_at && x.action !== 'undo');
    if (last) {
      h += '<div class="card cal-undo"><span class="meta">Last change, by ' + esc(last.who) + ': ' + esc(last.summary) +
        '</span><button class="pill-btn" data-undo="' + last.id + '">Undo</button></div>';
    }
    for (const d of days) {
      const key = iso(d);
      const occ = data.occurrences.filter(o => o.start.slice(0, 10) <= key && (o.end.slice(0, 10) > key ||
        (o.start.slice(0, 10) === key)));
      h += '<div class="card"><h2>' + esc(dayLabel(d)) + '</h2>' + (occ.length
        ? '<ul class="t-list cal-day">' + occ.map(row).join('') + '</ul>'
        : '<p class="t-none">Nothing on.</p>') + '</div>';
    }
    h += '<div class="card"><h2>People</h2><ul class="t-list">' + data.roster.map(r =>
      '<li><span>' + esc(r.display) + (r.aliases.length ? ' <small class="meta">also ' + esc(r.aliases.join(', ')) + '</small>' : '') +
      '</span><span class="when">' + (r.phone ? 'phone' : 'no phone') + (r.follows.length ? ' · hears about ' + esc(names(r.follows)) : '') +
      '</span></li>').join('') + '</ul>' +
      '<form class="cal-person"><input class="g-input" name="name" placeholder="Add a person" aria-label="Name" required>' +
      '<input class="g-input" name="aliases" placeholder="Nicknames, comma separated" aria-label="Nicknames">' +
      '<button class="pill-btn">Add</button></form>' +
      '<p class="meta">Events with no people are the whole house\'s. Phones subscribe to ' +
      esc(location.origin) + '/calendar/house.ics, or /calendar/&lt;name&gt;.ics for one person (read-only, on the tailnet).</p></div>';
    body().innerHTML = h;
  }

  // ---------- the add / edit sheet ----------

  function sheet() {
    let dlg = document.getElementById('calSheet');
    if (!dlg) {
      dlg = document.createElement('dialog');
      dlg.id = 'calSheet';
      dlg.setAttribute('aria-labelledby', 'calSheetTitle');
      document.body.appendChild(dlg);
      dlg.addEventListener('click', onSheet);
    }
    return dlg;
  }

  function field(label, inner) { return '<label class="g-label">' + label + inner + '</label>'; }

  function openSheet(ev, occ) {
    const editing = Boolean(ev);
    const s = occ ? occ.start : iso(new Date()) + 'T';
    const allDay = occ ? occ.all_day : true;
    // All-day: the last day shown is the day before the exclusive end. Timed: the end's own day,
    // only when it is a later day (10pm to 1am), so an overnight edit keeps its end.
    const endDay = !occ ? '' : occ.all_day ? iso(addDays(new Date(occ.end.slice(0, 10) + 'T12:00'), -1))
      : occ.end.slice(0, 10) > occ.start.slice(0, 10) ? occ.end.slice(0, 10) : '';
    const people = new Set(ev ? ev.people : (person ? [person] : []));
    const dlg = sheet();
    dlg.dataset.event = ev ? ev.id : '';
    dlg.dataset.orig = occ ? occ.original_start : '';
    dlg.calEvent = ev || null;
    dlg.innerHTML = '<form method="dialog" class="cal-form">' +
      '<h2 id="calSheetTitle">' + (editing ? 'Edit' : 'Add to the calendar') + '</h2>' +
      (editing && ev.rrule ? '<p class="meta">' + esc(ev.repeat_words) + '</p>' +
        '<div class="chips" role="radiogroup" aria-label="Change which">' +
        [['this', 'This date'], ['this_and_later', 'This and later'], ['series', 'Every time']].map(([v, t], i) =>
          '<label class="chip"><input type="radio" name="scope" value="' + v + '"' + (i === 0 ? ' checked' : '') + '> ' + t + '</label>').join('') +
        '</div>' : '') +
      field('What', '<input class="g-input" name="title" required value="' + esc(ev ? ev.title : '') + '">') +
      field('Day', '<input class="g-input" type="date" name="date" required value="' + esc(s.slice(0, 10)) + '">') +
      field('Time <small class="meta">(blank for all day)</small>', '<input class="g-input" type="time" name="time" value="' +
        esc(allDay ? '' : s.slice(11, 16)) + '">') +
      field('Ends', '<input class="g-input" type="time" name="end_time" value="' + esc(occ && !allDay ? occ.end.slice(11, 16) : '') + '">') +
      field('Last day <small class="meta">(several days, or an end after midnight)</small>', '<input class="g-input" type="date" name="end_date" value="' + esc(endDay) + '">') +
      field('Repeats', '<input class="g-input" name="repeat" list="calRepeats" placeholder="' + (ev && ev.rrule ? 'leave blank to keep' : 'does not repeat') + '">' +
        '<datalist id="calRepeats">' + REPEATS.map(r => '<option value="' + esc(r) + '">').join('') + '</datalist>') +
      '<div class="g-label">Who</div><div class="chips">' + data.roster.map(r =>
        '<label class="chip"><input type="checkbox" name="people" value="' + esc(r.person) + '"' + (people.has(r.person) ? ' checked' : '') +
        '> ' + esc(r.display) + '</label>').join('') + '</div>' +
      field('Where', '<input class="g-input" name="location" value="' + esc(ev ? ev.location : '') + '">') +
      field('Notes', '<input class="g-input" name="notes" value="' + esc(ev ? ev.notes : '') + '">') +
      (editing ? '' : field('Kind', '<select class="g-input" name="kind"><option value="event">Event</option>' +
        '<option value="schedule">Schedule (a rotation, like work shifts)</option></select>')) +
      '<p class="t-err" data-err hidden></p>' +
      '<div class="sheet-actions">' +
      (editing ? '<button type="button" class="btn" data-act="cancel">Cancel ' + (ev.rrule ? 'it' : 'event') + '</button>' +
        '<button type="button" class="btn" data-act="delete">Delete</button>' : '') +
      '<button type="button" class="btn" data-act="close">Close</button>' +
      '<button type="button" class="btn primary" data-act="save">Save</button></div></form>';
    dlg.showModal();
  }

  function form(dlg) {
    const f = dlg.querySelector('form');
    const v = (n) => (f.elements[n] ? f.elements[n].value.trim() : '');
    const scope = f.querySelector('input[name="scope"]:checked');
    return {
      scope: scope ? scope.value : null,
      title: v('title'), date: v('date'), time: v('time'), end_time: v('end_time'), end_date: v('end_date'),
      repeat: v('repeat'), location: v('location'), notes: v('notes'), kind: v('kind') || undefined,
      people: [...f.querySelectorAll('input[name="people"]:checked')].map(x => x.value),
    };
  }

  async function onSheet(e) {
    const btn = e.target.closest('button[data-act]');
    if (!btn) return;
    const dlg = sheet();
    const eid = dlg.dataset.event;
    const orig = dlg.dataset.orig;
    const err = dlg.querySelector('[data-err]');
    const act = btn.dataset.act;
    if (act === 'close') { dlg.close(); return; }
    const f = form(dlg);
    try {
      btn.disabled = true;
      if (act === 'save' && !eid) {
        await post('/api/calendar/events', f);
      } else if (act === 'save') {
        const payload = { ...f, original_start: orig };
        if (!payload.repeat) delete payload.repeat;
        if (payload.scope === 'this') {   // one date only moves: say so rather than drop an edit
          const ev = dlg.calEvent;
          const same = (a, b) => [...a].sort().join(',') === [...b].sort().join(',');
          if (ev && (f.title !== ev.title || f.location !== (ev.location || '') || f.notes !== (ev.notes || '') ||
                     !same(f.people, ev.people) || f.repeat)) {
            throw new Error('One date can only change its time. Pick This and later or Every time to change the rest.');
          }
          for (const k of ['title', 'location', 'notes', 'people']) delete payload[k];
        }
        delete payload.kind;
        await post('/api/calendar/events/' + eid + '/change', payload);
      } else if (act === 'cancel') {
        const scope = f.scope || 'series';
        const what = scope === 'this' ? 'this date' : scope === 'this_and_later' ? 'this date and every later one' : 'every time';
        if (!confirm('Cancel ' + what + '? You can undo it.')) { btn.disabled = false; return; }
        await post('/api/calendar/events/' + eid + '/cancel', { scope, original_start: orig });
      } else if (act === 'delete') {
        if (!confirm('Delete this event and all its dates? Cancel keeps it in the history; delete removes it (Undo still can bring it back).')) {
          btn.disabled = false; return;
        }
        await post('/api/calendar/events/' + eid + '/delete', {});
      }
      dlg.close();
      await refresh();
    } catch (x) {
      btn.disabled = false;
      err.textContent = x.message; err.hidden = false;
    }
  }

  // ---------- the page ----------

  async function onClick(e) {
    const t = e.target.closest('button');
    if (!t) return;
    try {
      if (t.dataset.nav !== undefined) {
        const n = Number(t.dataset.nav);
        start = n ? addDays(start, n) : mondayOf(new Date());
        await refresh();
      } else if (t.dataset.person !== undefined) {
        person = t.dataset.person;
        try { localStorage.setItem('hestia.cal.person', person); } catch (x) { /* private mode */ }
        await refresh();
      } else if (t.dataset.undo) {
        t.disabled = true;
        await post('/api/calendar/undo/' + t.dataset.undo, {});
        await refresh();
      } else if (t.dataset.event) {
        const r = await fetch('/api/calendar/events/' + t.dataset.event);
        const j = await r.json();
        if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status));
        const occ = data.occurrences.find(o => String(o.event_id) === t.dataset.event && o.original_start === t.dataset.orig);
        openSheet(j.event, occ);
      }
    } catch (x) {
      t.disabled = false;
      alert(x.message);
    }
  }

  async function onSubmit(e) {
    const f = e.target.closest('form.cal-person');
    if (!f) return;
    e.preventDefault();
    try {
      await post('/api/calendar/people', {
        name: f.elements.name.value.trim(),
        aliases: f.elements.aliases.value.split(',').map(x => x.trim()).filter(Boolean),
      });
      await refresh();
    } catch (x) { alert(x.message); }
  }

  async function refresh() {
    try {
      const q = new URLSearchParams({ start: iso(start), days: '7' });
      if (person) q.set('person', person);
      const r = await fetch('/api/calendar?' + q);
      if (!r.ok) throw new Error('calendar ' + r.status);
      data = await r.json();
      if (person && !data.roster.some(x => x.person === person)) person = '';
      render();
    } catch (x) {
      body().innerHTML = '<div class="empty">Couldn’t load the calendar: ' + esc(x.message) +
        '. Is the brain up and are you on the tailnet?</div>';
    }
  }

  Hestia.views.calendar = { title: 'Calendar', enter: refresh, resume: refresh };
  document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('calAdd').addEventListener('click', () => openSheet(null, null));
    body().addEventListener('click', onClick);
    body().addEventListener('submit', onSubmit);
  });
})();
