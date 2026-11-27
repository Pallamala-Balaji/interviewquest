// The game screen: the guide's story, the console that keeps every attempt, Submit, and hints.
(function (IQ) {
  var dataTag = document.getElementById('gameData');
  var root = document.getElementById('game');
  if (!dataTag || !root) { return; }

  var data = JSON.parse(dataTag.textContent);
  var KEY = 'iq.game.' + data.stage_id;
  var MAX_ENTRIES = 40;
  var KEYWORDS = ('SELECT FROM WHERE AND OR NOT IN BETWEEN LIKE IS NULL AS ORDER BY GROUP HAVING LIMIT OFFSET DISTINCT ' +
    'COUNT SUM AVG MIN MAX INSERT INTO VALUES UPDATE SET DELETE JOIN INNER LEFT ON DESC ASC CASE WHEN THEN ELSE END ' +
    'UNION WITH OVER PARTITION').split(' ');

  function $(id) { return document.getElementById(id); }
  var el = {
    name: $('bubbleName'), text: $('bubbleText'), next: $('continue'), skip: $('skip'),
    task: $('task'), taskText: $('taskText'), console: $('console'), empty: $('consoleEmpty'),
    answer: $('answer'), submit: $('submit'), hint: $('hint'), leave: $('leave')
  };
  var state = { entries: [], hints: 0, line: 0, storyDone: false, draft: '' };

  // ---- saving (kept for this browser tab only, and cleared when the player leaves the stage)
  function load() {
    try { var saved = JSON.parse(sessionStorage.getItem(KEY) || 'null'); if (saved && saved.entries) { state = saved; } }
    catch (e) { /* start fresh */ }
  }
  function save() {
    try { sessionStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* storage full or blocked */ }
  }
  function clear() { try { sessionStorage.removeItem(KEY); } catch (e) { /* ignore */ } }

  // ---- small drawing helpers (text is always set with textContent, never as HTML)
  function make(tag, className, text) {
    var node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined) { node.textContent = text; }
    return node;
  }

  function highlight(sql) {
    var box = make('pre', 'q');
    sql.split(/([A-Za-z_]+)/).forEach(function (piece) {
      if (KEYWORDS.indexOf(piece.toUpperCase()) !== -1) { box.appendChild(make('span', 'kw', piece)); }
      else { box.appendChild(document.createTextNode(piece)); }
    });
    return box;
  }

  function table(columns, rows, truncated) {
    var wrap = make('div', 'table-wrap');
    var grid = make('table', 'result');
    var head = make('tr');
    columns.forEach(function (name) { head.appendChild(make('th', '', name)); });
    grid.appendChild(head);
    rows.slice(0, 100).forEach(function (row) {
      var line = make('tr');
      row.forEach(function (value) { line.appendChild(make('td', '', value === null ? 'NULL' : String(value))); });
      grid.appendChild(line);
    });
    wrap.appendChild(grid);
    if (!rows.length) { wrap.appendChild(make('p', 'dim', 'No rows.')); }
    if (truncated || rows.length > 100) { wrap.appendChild(make('p', 'dim', 'Only the first rows are shown.')); }
    return wrap;
  }

  function reply(text) {
    var line = make('p', 'reply');
    line.appendChild(make('strong', '', data.guide + ': '));
    line.appendChild(document.createTextNode(text));
    return line;
  }

  function render(entry) {
    var box = make('div', 'entry ' + entry.type);
    if (entry.type === 'query') { box.appendChild(highlight(entry.sql)); }
    else if (entry.type === 'result') { box.appendChild(table(entry.columns, entry.rows, entry.truncated)); }
    else if (entry.type === 'error') {
      box.appendChild(make('p', 'banner', 'Error: ' + entry.message));
      box.appendChild(reply(entry.reaction));
    } else if (entry.type === 'wrong') {
      box.appendChild(make('p', 'banner', entry.message));
      if (entry.reply) { box.appendChild(reply(entry.reply)); }
    } else if (entry.type === 'correct') {
      box.appendChild(make('p', 'banner', 'Stage cleared!'));
      if (entry.reply) { box.appendChild(reply(entry.reply)); }
      if (entry.next_url) {
        var go = make('a', 'btn btn-gold btn-sm', 'Next');
        go.href = entry.next_url;
        go.setAttribute('data-leave', '1');
        box.appendChild(go);
      }
    } else if (entry.type === 'hint') {
      box.appendChild(make('p', 'banner', 'Hint ' + entry.n + ': ' + entry.text));
    }
    return box;
  }

  function addEntry(entry) {
    state.entries.push(entry);
    if (state.entries.length > MAX_ENTRIES) { state.entries.shift(); }
    if (el.empty) { el.empty.hidden = true; }
    el.console.appendChild(render(entry));
    el.console.scrollTop = el.console.scrollHeight;
    save();
  }

  // ---- the story
  function showLine() {
    var lines = data.dialogue;
    if (!lines.length) { finishStory(); return; }
    el.text.textContent = lines[state.line];
    el.next.textContent = state.line === lines.length - 1 ? 'Start the task' : 'Continue';
  }

  function stopReading() {
    var stop = root.querySelector('.listen-stop');
    if (stop && !stop.hidden) { stop.click(); }
  }

  function finishStory() {
    state.storyDone = true;
    stopReading();
    el.next.hidden = true;
    el.skip.hidden = true;
    el.task.hidden = false;
    el.taskText.textContent = data.task;
    el.answer.disabled = false;
    el.submit.disabled = false;
    el.hint.disabled = state.hints >= data.hint_count;
    save();
  }

  el.next.addEventListener('click', function () {
    stopReading();
    if (state.line >= data.dialogue.length - 1) { finishStory(); return; }
    state.line += 1;
    showLine();
    save();
  });
  el.skip.addEventListener('click', function () {
    state.line = Math.max(data.dialogue.length - 1, 0);
    showLine();
    finishStory();
  });

  // ---- what the guide says when the query fails
  function reaction(message) {
    var text = message.toLowerCase();
    if (text.indexOf('syntax error') !== -1) { return 'Something is wrong with how that sentence is written. Check the spelling and the punctuation.'; }
    if (text.indexOf('no such table') !== -1) { return 'I cannot find that shelf. Look at the table names in the bar at the bottom.'; }
    if (text.indexOf('no such column') !== -1) { return 'That column is not on this shelf. Check the column names in the bar at the bottom.'; }
    if (text.indexOf('not allowed') !== -1) { return 'We cannot do that here. This stage only needs you to read the tables.'; }
    return 'That did not work. Read the message above, then try again.';
  }

  // ---- Submit
  function busy(on) { el.submit.disabled = on; el.answer.readOnly = on; }

  function submit() {
    var sql = el.answer.value.trim();
    if (!sql) { el.answer.focus(); return; }
    busy(true);
    addEntry({ type: 'query', sql: sql });
    IQ.postJSON('/api/stage/' + data.stage_id + '/submit', { sql: sql }).then(function (res) {
      busy(false);
      var body = res.json || {};
      if (res.status === 401) { addEntry({ type: 'error', message: 'Please log in to play.', reaction: reaction('') }); return; }
      if (res.status === 403) { addEntry({ type: 'error', message: 'This stage is still locked.', reaction: reaction('') }); return; }
      if (!res.ok || !body.status) { addEntry({ type: 'error', message: 'Could not reach the game server. Try again.', reaction: reaction('') }); IQ.sound.play('wrong'); return; }
      if (body.status === 'error') {
        addEntry({ type: 'error', message: body.error, reaction: reaction(body.error) });
        IQ.sound.play('wrong');
        return;
      }
      addEntry({ type: 'result', columns: body.columns, rows: body.rows, truncated: body.truncated });
      if (body.status === 'wrong') {
        addEntry({ type: 'wrong', message: body.message, reply: body.reply });
        IQ.sound.play('wrong');
      } else {
        addEntry({ type: 'correct', reply: body.reply, next_url: body.next_url });
        IQ.sound.play('correct');
      }
    });
  }
  el.submit.addEventListener('click', submit);
  el.answer.addEventListener('keydown', function (event) {
    if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') { event.preventDefault(); if (!el.submit.disabled) { submit(); } }
  });
  el.answer.addEventListener('input', function () { state.draft = el.answer.value; save(); });

  // ---- Hints (they cost points in Phase 5; for now they are free)
  function hintLabel() { el.hint.textContent = 'Hint (' + state.hints + ' of ' + data.hint_count + ')'; }
  el.hint.addEventListener('click', function () {
    if (state.hints >= data.hint_count) { return; }
    var wanted = state.hints + 1;
    el.hint.disabled = true;
    IQ.postJSON('/api/stage/' + data.stage_id + '/hint', { n: wanted }).then(function (res) {
      if (res.ok && res.json.hint) {
        state.hints = wanted;
        hintLabel();
        addEntry({ type: 'hint', n: wanted, text: res.json.hint });
      }
      el.hint.disabled = state.hints >= data.hint_count;
    });
  });

  // ---- leaving the stage clears the saved attempts
  document.addEventListener('click', function (event) {
    if (event.target.closest && event.target.closest('#leave, [data-leave]')) { clear(); }
  });

  // ---- start
  load();
  state.entries.forEach(function (entry) { el.console.appendChild(render(entry)); });
  if (state.entries.length && el.empty) { el.empty.hidden = true; }
  el.console.scrollTop = el.console.scrollHeight;
  hintLabel();
  el.answer.value = state.draft || '';
  if (state.storyDone || data.completed) {
    el.text.textContent = data.dialogue.length ? data.dialogue[data.dialogue.length - 1] : data.task;
    finishStory();
  } else {
    showLine();
  }
})(window.IQ);