// The stored deadline is authoritative. A scheduled tick belongs to one running
// instance, even if the browser delivers it after a pause, restart or account switch.
export function cookingTimers({read, save, changed, finished, now = Date.now,
  schedule = setInterval, unschedule = clearInterval, newId = () => crypto.randomUUID()}) {
  const intervals = new Map();

  function detach(id) {
    const entry = intervals.get(id);
    if (entry) unschedule(entry.handle);
    intervals.delete(id);
  }

  function tick(id, entry) {
    if (intervals.get(id) !== entry) return;
    const rows = read();
    const timer = rows.find(row => row.id === id);
    if (!timer || timer.state !== 'running' || timer.deadline !== entry.deadline) {
      detach(id);
      return;
    }
    if (now() >= timer.deadline) {
      timer.state = 'finished';
      save(rows);
      detach(id);
      finished(timer);
    }
    changed();
  }

  function attach(timer) {
    detach(timer.id);
    const entry = {deadline: timer.deadline};
    entry.handle = schedule(() => tick(timer.id, entry), 1000);
    intervals.set(timer.id, entry);
    tick(timer.id, entry);
  }

  function start(name, minutes, replaceId) {
    if (!name.trim() || !Number.isFinite(minutes) || minutes < 1 || minutes > 240) return false;
    const rows = read();
    const timer = {id: newId(), name: name.trim(), state: 'running', deadline: now() + minutes * 60000};
    if (replaceId) {
      const index = rows.findIndex(row => row.id === replaceId);
      if (index < 0) return false;
      rows.splice(index, 1, timer);
    } else rows.push(timer);
    save(rows);
    detach(replaceId);
    attach(timer);
    return true;
  }

  function change(id, action) {
    const rows = read();
    const index = rows.findIndex(row => row.id === id);
    if (index < 0) return;
    const timer = rows[index];
    if (action === 'pause' && timer.state === 'running') {
      if (timer.deadline <= now()) {
        const entry = intervals.get(id);
        if (entry) tick(id, entry);
        return;
      }
      timer.remaining = timer.deadline - now();
      timer.state = 'paused';
      delete timer.deadline;
    } else if (action === 'resume' && timer.state === 'paused') {
      timer.deadline = now() + timer.remaining;
      timer.state = 'running';
      delete timer.remaining;
    } else if (action === 'stop') rows.splice(index, 1);
    else return;
    save(rows);
    detach(id);
    if (action === 'resume') attach(timer);
    else changed();
  }

  function restore() {
    for (const id of intervals.keys()) detach(id);
    for (const timer of read()) if (timer.state === 'running') attach(timer);
    changed();
  }
  return {start, change, restore};
}
