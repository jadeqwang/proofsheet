/* claude-db-shim.js: a local stand-in for the Claude artifact runtime's data API.
 *
 * Inert when the real runtime exists (window.claude.use already defined) or when the page is not
 * local (only file:, localhost, 127.0.0.1, [::1], *.localhost activate it), so a page that keeps
 * this tag still behaves exactly as before when published as an artifact.
 *
 * Supported surface (everything the review pages call):
 *   await claude.use('db')   -> db        await claude.use('user') -> user
 *   db.collection(name)      -> col       db.doc('name/id')        -> ref
 *   col.doc(id) -> ref;  col.add(data) -> Promise<ref>;  col.get() -> Promise<snap>
 *   col.onSnapshot(next, err) -> unsubscribe   (snap.docs[], snap.size, snap.empty)
 *   ref.set(data) / ref.update(patch) / ref.delete() / ref.get() -> Promise;  ref.onSnapshot(next, err)
 *   doc snapshot: {id, exists, data()}       user.id() -> 'local', user.isOwner() -> true
 * Errors reject with an Error carrying .code ('not-found', 'invalid-argument', 'unavailable').
 *
 * Storage: served by _shared/serve.py -> REST under /_db/<ns>/<collection>[/<docId>], one JSON file
 * per collection. Opened as file:// (or on a server without /_db/) -> localStorage, this browser only.
 * <ns> is the page's folder + file name (e.g. "timestamp-notes-player--hold_fire_review"), so pages that
 * reuse a collection name ("decisions") do not collide. Override: window.CLAUDE_DB_NS = '...' before this.
 */
(function () {
  'use strict';
  if (window.claude && typeof window.claude.use === 'function') return;
  var local = location.protocol === 'file:' || /^(localhost|127\.0\.0\.1|\[::1\]|.+\.localhost)$/.test(location.hostname);
  if (!local) return;

  var POLL_MS = 2000;
  var NS = window.CLAUDE_DB_NS || (function () {
    var parts = decodeURIComponent(location.pathname).split('/').filter(Boolean);
    var file = (parts.pop() || 'index.html').replace(/\.[^.]*$/, '');
    var dir = parts.pop() || 'root';
    return (dir + '--' + file);
  })();
  NS = String(NS).replace(/[^A-Za-z0-9_.-]/g, '_').replace(/^\.+/, '_').slice(0, 120) || 'default';

  function fail(code, msg) { var e = new Error(msg || code); e.code = code; return e; }
  function clone(v) { return v == null ? v : JSON.parse(JSON.stringify(v)); }
  function checkName(s, what) {
    if (typeof s !== 'string' || !s || s.length > 200 || s.indexOf('/') >= 0) throw fail('invalid-argument', 'bad ' + what + ': ' + s);
    return s;
  }
  function newId() {
    var a = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789', s = '';
    var r = new Uint8Array(20); (window.crypto || {}).getRandomValues ? crypto.getRandomValues(r) : r.forEach(function (_, i) { r[i] = Math.random() * 256; });
    for (var i = 0; i < 20; i++) s += a[r[i] % a.length];
    return s;
  }

  // ---------------------------------------------------------------- backends: {all(col), put(col,id,data), patch(col,id,p), del(col,id)}
  function httpBackend() {
    var base = '/_db/' + encodeURIComponent(NS) + '/';
    function req(method, path, body) {
      return fetch(base + path, { method: method, cache: 'no-store', headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined })
        .then(function (r) {
          return r.json().catch(function () { return {}; }).then(function (j) {
            if (!r.ok) throw fail(j.code || (r.status === 404 ? 'not-found' : 'unavailable'), j.error || ('HTTP ' + r.status));
            return j;
          });
        }, function () { throw fail('unavailable', 'save server not reachable'); });
    }
    return {
      kind: 'server',
      all: function (c) { return req('GET', encodeURIComponent(c)).then(function (j) { return j.docs || {}; }); },
      put: function (c, id, d) { return req('PUT', encodeURIComponent(c) + '/' + encodeURIComponent(id), d); },
      patch: function (c, id, p) { return req('PATCH', encodeURIComponent(c) + '/' + encodeURIComponent(id), p); },
      del: function (c, id) { return req('DELETE', encodeURIComponent(c) + '/' + encodeURIComponent(id)); }
    };
  }
  function lsBackend() {
    function key(c) { return 'claude-db-shim:' + NS + ':' + c; }
    function read(c) { try { return JSON.parse(localStorage.getItem(key(c)) || '{}'); } catch (e) { return {}; } }
    function write(c, o) {
      try { localStorage.setItem(key(c), JSON.stringify(o)); return Promise.resolve({ ok: true }); }
      catch (e) { return Promise.reject(fail('unavailable', 'localStorage unavailable')); }
    }
    return {
      kind: 'localStorage',
      all: function (c) { return Promise.resolve(read(c)); },
      put: function (c, id, d) { var o = read(c); o[id] = d; return write(c, o); },
      patch: function (c, id, p) {
        var o = read(c); if (!o[id]) return Promise.reject(fail('not-found', 'no document ' + c + '/' + id));
        Object.keys(p).forEach(function (k) { o[id][k] = p[k]; }); return write(c, o);
      },
      del: function (c, id) { var o = read(c); delete o[id]; return write(c, o); }
    };
  }

  // file:// -> localStorage; http(s) -> probe /_db/ once, use it if it answers like serve.py does
  var backendP = location.protocol === 'file:' ? Promise.resolve(lsBackend()) :
    fetch('/_db/', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; })
      .then(function (j) { return j && j.claudeDbShimServer ? httpBackend() : lsBackend(); });
  backendP.then(function (b) { try { console.info('[claude-db-shim] namespace "' + NS + '", storing in ' + b.kind); } catch (e) {} });

  // ---------------------------------------------------------------- listeners: poll each watched collection, fire only on change
  var watched = {};   // col -> {last: json string|null, subs: [{next, err, docId}], timer}
  function docSnap(id, data) { return { id: id, exists: data !== undefined, data: function () { return clone(data); }, get: function (f) { return data ? clone(data[f]) : undefined; } }; }
  function colSnap(all) {
    var docs = Object.keys(all).sort().map(function (id) { return docSnap(id, all[id]); });
    return { docs: docs, size: docs.length, empty: docs.length === 0, forEach: function (f) { docs.forEach(f); } };
  }
  function deliver(sub, all) {
    try { if (sub.docId != null) sub.next(docSnap(sub.docId, all[sub.docId])); else sub.next(colSnap(all)); } catch (e) { setTimeout(function () { throw e; }); }
  }
  function refresh(c, force) {
    var w = watched[c]; if (!w) return Promise.resolve();
    return backendP.then(function (b) { return b.all(c); }).then(function (all) {
      var s = JSON.stringify(all);
      if (!force && s === w.last) return;
      w.last = s; w.failed = false;
      w.subs.slice().forEach(function (sub) { deliver(sub, all); });
    }, function (e) {
      if (w.failed) return; w.failed = true;   // report once per outage; keep polling so it recovers
      w.subs.slice().forEach(function (sub) { if (sub.err) try { sub.err(e); } catch (x) {} });
    });
  }
  function listen(c, docId, next, err) {
    if (typeof next === 'object' && next) { err = next.error; next = next.next; }
    var w = watched[c] || (watched[c] = { last: null, subs: [] });
    var sub = { next: next, err: err, docId: docId };
    w.subs.push(sub);
    if (!w.timer) w.timer = setInterval(function () { if (!document.hidden) refresh(c); }, POLL_MS);
    if (w.last != null) deliver(sub, JSON.parse(w.last)); else refresh(c);
    return function unsubscribe() {
      var i = w.subs.indexOf(sub); if (i >= 0) w.subs.splice(i, 1);
      if (!w.subs.length) { clearInterval(w.timer); delete watched[c]; }
    };
  }
  window.addEventListener('storage', function (e) {   // other tabs, localStorage mode
    var pre = 'claude-db-shim:' + NS + ':';
    if (e.key && e.key.indexOf(pre) === 0) refresh(e.key.slice(pre.length));
  });

  // ---------------------------------------------------------------- refs
  function write(c, fn) { return backendP.then(fn).then(function () { refresh(c); }); }
  function docRef(c, id) {
    checkName(c, 'collection'); checkName(id, 'document id');
    return {
      id: id, path: c + '/' + id,
      set: function (data) { return write(c, function (b) { return b.put(c, id, clone(data || {})); }); },
      update: function (patch) { return write(c, function (b) { return b.patch(c, id, clone(patch || {})); }); },
      delete: function () { return write(c, function (b) { return b.del(c, id); }); },
      get: function () { return backendP.then(function (b) { return b.all(c); }).then(function (all) { return docSnap(id, all[id]); }); },
      onSnapshot: function (next, err) { return listen(c, id, next, err); }
    };
  }
  function colRef(c) {
    checkName(c, 'collection');
    return {
      id: c, path: c,
      doc: function (id) { return docRef(c, id == null ? newId() : id); },
      add: function (data) { var r = docRef(c, newId()); return r.set(data).then(function () { return r; }); },
      get: function () { return backendP.then(function (b) { return b.all(c); }).then(colSnap); },
      onSnapshot: function (next, err) { return listen(c, null, next, err); }
    };
  }
  var db = {
    collection: colRef,
    doc: function (path) {
      var p = String(path).split('/');
      if (p.length !== 2) throw fail('invalid-argument', 'db.doc() wants "collection/id", got ' + path);
      return docRef(p[0], p[1]);
    }
  };
  var user = {
    id: function () { return Promise.resolve('local'); },
    isOwner: function () { return Promise.resolve(true); }
  };

  window.claude = {
    __shim: true,
    use: function (name) {
      if (name === 'db') return backendP.then(function () { return db; });
      if (name === 'user') return Promise.resolve(user);
      return Promise.reject(fail('unimplemented', 'claude-db-shim has no "' + name + '" capability'));
    }
  };
})();
