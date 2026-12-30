// options.js: the choices people can make, without any panels, so that the tests can run it outside the game. build.py puts it in front
// of multiwatch.js.
//   rules      default and possible values of every choice, in groups like settings.json (CHOICES in build.py)
//   settings   settings.json, checked and completed by build.py
//   about      default and possible values of a setup, of its views, of a look and of a saved camera, and how many there can be (SETUPS in build.py)
// chosen is what counts right now. The names in about.look are the look of the views: `common` is the one that all setups share, and
// every setup, and every view in it, keeps only what is different there. A key or an order changes the look only until the next setup.
function mwOptions(rules, settings, about) {
    'use strict';
    const SIGNS = { comma: ',', period: '.', slash: '/', backslash: '\\', semicolon: ';', apostrophe: '\'', backquote: '`', lbracket: '[',
        rbracket: ']', minus: '-', equal: '=', pageup: 'PAGE UP', pagedown: 'PAGE DOWN', capslock: 'CAPS LOCK', pad_multiply: 'NUM *',
        pad_divide: 'NUM /', pad_plus: 'NUM +', pad_minus: 'NUM -', pad_decimal: 'NUM .' };
    const chosen = {}, common = {}, copy = (value) => JSON.parse(JSON.stringify(value)), has = (all, name) => Object.prototype.hasOwnProperty.call(Object(all), name);
    const groupOf = (name) => has(rules.show, name) ? 'show' : 'window', ofLook = (group, name) => has(about.look, name) && group === groupOf(name);
    for (const group in rules) chosen[group] = Object.assign({}, settings[group]);
    chosen.setups = copy(settings.setups);
    chosen.cameras = copy(settings.cameras);
    for (const name in about.look) common[name] = settings[groupOf(name)][name];

    function each(fn) {
        for (const group in rules) for (const name in rules[group]) fn(group, name, rules[group][name]);
    }
    function fits(rule, value) {                // the same check as fits() in build.py
        if (typeof value !== typeof rule.default) return false;
        if (rule.values) return rule.values.includes(value);
        if (rule.pattern) return new RegExp(rule.pattern, 'u').test(value);
        return typeof value !== 'number' || Number.isInteger(value) && value >= rule.min && value <= rule.max;
    }
    function load(line) {                       // what line() made, or the line from before there were options: "1 x y width hud open"
        const old = /^1 (-?\d+) (-?\d+) (\d+) ([01]) ([01])$/.exec(line);
        const data = Object(old ? { window: { x: +old[1], y: +old[2], width: +old[3], hud: old[4] === '1', open: old[5] === '1' } } : JSON.parse(line));
        const w = Object(data.window);          // saved before 30 Dec 2026: these had other values
        if (typeof w.buttons === 'string') w.buttons = w.buttons !== 'never';
        if (typeof w.shadow === 'number') w.shadow = w.shadow > 0;
        if (w.sound_follows === true) w.sound = -1;
        each((group, name, rule) => {           // anything unknown or impossible is left out
            const value = Object(data[group])[name];
            if (!fits(rule, value)) return;
            if (ofLook(group, name)) common[name] = value; else set(group, name, value);
        });
        if (Array.isArray(data.cameras)) {      // first the cameras: the setups name them
            chosen.cameras = [];
            for (const given of data.cameras) addCamera(given);
        }
        if (Array.isArray(data.setups)) {
            chosen.setups = [];
            for (const given of data.setups) add(given);
        }
        wear();
    }
    function complete(rules, given) {           // the same in small, for a setup or one of its views
        const out = {};
        for (const name in rules) out[name] = fits(rules[name], Object(given)[name]) ? given[name] : rules[name].default;
        return out;
    }
    function some(given) {                      // of a look only what is possible
        const out = {};
        for (const name in about.look) if (has(given, name) && fits(about.look[name], given[name])) out[name] = given[name];
        return out;
    }
    function make(given) {                      // a complete setup from what is known about it, or null
        const views = Object(given).views;
        if (!Array.isArray(views) || views.length < 1 || views.length > rules.window.views.max + 1) return null;
        const setup = Object.assign(complete(about.setup, given), { look: some(given.look),
            views: views.map((view) => Object.assign(complete(about.view, view), { look: some(Object(view).look) })) });
        if (given.hud === false) setup.look.hud = false;                        // saved before there were looks
        for (const view of setup.views) if (view.camera[0] === '#' && !where(view.camera)) view.camera = '';
        return setup;
    }
    function add(given) {                       // one more setup; its number, or 0
        const setup = make(given), all = chosen.setups;
        if (!setup || all.length >= about.most) return 0;
        for (let n = all.length + 1; !setup.name || all.some((s) => s.name === setup.name); n++) setup.name = 'Scene ' + n;
        push(all, setup);
        return all.length;
    }
    function push(all, thing) {                 // with its key, which nothing else has then
        const { key } = thing;
        thing.key = '';
        all.push(thing);
        if (key) setKey(thing, key);
    }
    function drop(n) {                          // a setup less. The look of the one in use stays on
        chosen.setups.splice(n - 1, 1);
        const now = chosen.window.scene;
        if (now >= n) chosen.window.scene = now === n ? 0 : now - 1;
    }
    function rename(thing, name) {              // a setup or a camera. Without a name it has the one with its number
        name = String(name).trim() || (has(thing, 'number') ? 'Camera ' + thing.number : 'Scene ' + (chosen.setups.indexOf(thing) + 1));
        if (fits(about.setup.name, name)) thing.name = name;
    }
    function shorten(setup) {                   // without what is not special about it
        const part = (rules, all) => Object.keys(rules).reduce((out, name) => (all[name] === rules[name].default || (out[name] = all[name]), out), {});
        const lean = (rules, all) => Object.assign(part(rules, all), Object.keys(all.look).length ? { look: all.look } : {});
        return Object.assign(lean(about.setup, setup), { views: setup.views.map((view) => lean(about.view, view)) });
    }
    // Saved cameras: places on the map that a view can show instead of a player. Their numbers stay when others are deleted, so that keys
    // and buttons outside the game keep their meaning. A path could be one more value beside `at` some day.
    const camera = (number) => chosen.cameras.find((c) => c.number === number);
    const where = (at) => at[0] === '#' ? Object(camera(Number(at.slice(1)))).at || '' : at;             // the place that a view of a setup means
    function addCamera(given) {                 // one more; its number, or 0
        const all = chosen.cameras, c = complete(about.camera, given);
        if (!c.at || all.length >= about.cameras) return 0;
        for (let n = 1; !c.number || camera(c.number) && camera(c.number) !== c; n++) if (!camera(n)) c.number = n;
        c.name = c.name || 'Camera ' + c.number;
        push(all, c);
        all.sort((a, b) => a.number - b.number);
        return c.number;
    }
    function dropCamera(number) {               // the setups that show it keep the place
        for (const setup of chosen.setups) for (const view of setup.views) if (view.camera === '#' + number) view.camera = where(view.camera);
        chosen.cameras = chosen.cameras.filter((c) => c.number !== number);
    }
    function line() {                           // only what differs, so that a change in settings.json still counts for the rest
        const out = {};
        each((group, name) => {
            const value = ofLook(group, name) ? common[name] : chosen[group][name];
            if (value !== settings[group][name]) (out[group] = out[group] || {})[name] = value;
        });
        if (JSON.stringify(chosen.setups) !== JSON.stringify(settings.setups)) out.setups = chosen.setups.map(shorten);
        if (JSON.stringify(chosen.cameras) !== JSON.stringify(settings.cameras)) out.cameras = chosen.cameras;
        return JSON.stringify(out);
    }
    function setKey(what, key) {                // what: an action, or a setup or a camera. A key does one thing
        if (key) {
            for (const other in chosen.keys) if (chosen.keys[other] === key) chosen.keys[other] = '';
            for (const thing of [...chosen.setups, ...chosen.cameras]) if (thing.key === key) thing.key = '';
        }
        if (typeof what === 'object') what.key = key; else chosen.keys[what] = key;
    }
    function set(group, name, value) {          // now; a look that a setup has is worn again with the next setup
        if (group === 'keys') setKey(name, value); else chosen[group][name] = value;
        if (ofLook(group, name)) apart[name] = [];
    }
    function reset(names) {                     // as in settings.json; a look: for all setups
        for (const [group, name] of names) if (ofLook(group, name)) decide('all', name, settings[group][name]); else set(group, name, settings[group][name]);
    }
    function resetSetups() {
        const taken = [...Object.values(chosen.keys), ...chosen.cameras.map((c) => c.key)];
        chosen.setups = copy(settings.setups);
        for (const setup of chosen.setups) {
            if (taken.includes(setup.key)) setup.key = '';                      // chosen for something else in the meantime
            for (const view of setup.views) if (view.camera[0] === '#' && !where(view.camera)) view.camera = '';
        }
        chosen.window.scene = Math.min(chosen.window.scene, chosen.setups.length);
        wear();
    }
    // The look, on three levels: for all setups (common), for a setup, for one of its views. What has a value of its own keeps it, whatever is
    // chosen for a wider level; choosing the value of the wider level gives it up.
    // apart: the own values of single views right now, by name; view 0 is the main one.
    const apart = {}, scene = () => chosen.setups[chosen.window.scene - 1], inUse = () => scene() || { look: {}, views: [] };
    function put(name, more = []) {             // as it is kept for the setup in use. more: of views that are not kept in it yet
        const { look, views } = inUse();
        chosen[groupOf(name)][name] = has(look, name) ? look[name] : common[name];
        apart[name] = [...views.map((view) => view.look[name]), ...more];
    }
    const wider = (scope, name) => typeof scope === 'number' && has(inUse().look, name) ? inUse().look[name] : common[name];        // what it is without a value of its own
    // Whether it has a value of its own there; for 'all': whether the setup in use, or one of its views, does, so that a change is not seen right now.
    const owns = (scope, name) => typeof scope === 'number' ? apart[name][scope] !== undefined
        : has(inUse().look, name) || chosen[groupOf(name)][name] !== common[name] || scope === 'all' && apart[name].some((value) => value !== undefined);
    function wear() { for (const name in about.look) put(name); }
    const seen = (i, name) => Object(apart[name])[i] === undefined ? chosen[groupOf(name)][name] : apart[name][i];           // what view i has now
    const valueAt = (scope, name) => scope === 'all' ? common[name] : typeof scope === 'number' ? seen(scope, name) : chosen[groupOf(name)][name];
    function decide(scope, name, value, own = value !== wider(scope, name)) {       // kept, for all setups, for the setup in use ('scene') or for one of its views (a number)
        const { look, views } = inUse(), more = apart[name].slice(views.length), keep = (look) => { if (own) look[name] = value; else delete look[name]; };
        if (views[scope]) keep(views[scope].look);
        else if (typeof scope === 'number') more[scope - views.length] = own ? value : undefined;       // not a view of the setup yet
        else if (scene() && scope !== 'all') keep(look);
        else common[name] = value;
        put(name, more);
    }
    function worn(count) {                      // the look that is on right now, as a setup with so many views keeps it
        const own = (scope) => Object.keys(about.look).reduce((look, name) => (owns(scope, name) && (look[name] = valueAt(scope, name)), look), {});
        return { look: own('scene'), views: Array.from({ length: count }, (_, i) => own(i)) };
    }
    // What an order from outside may set: everything that is seen in and around the views. The rest has orders of its own.
    const OWN = ['open', 'views', 'split', 'tiles', 'x', 'y', 'width', 'sound', 'scene'], looks = Object.create(null), before = {};
    const plain = (value) => value === true ? 'on' : value === false ? 'off' : String(value).toLowerCase().replace(/[^a-z0-9]/g, '');
    each((group, name, rule) => {
        if (group === 'show' || group === 'window' && !OWN.includes(name)) looks[plain(name)] = [group, name];
        if (group === 'teams' && !rule.pattern) looks['team' + plain(name)] = [group, name];
    });
    function meant(what, word, scope) {         // the value that such an order means, or undefined. Without a word: on or off, or the next one
        const [group, name] = looks[what], rule = rules[group][name], now = scope === undefined ? chosen[group][name] : valueAt(scope, name);
        const values = typeof now === 'boolean' ? [true, false] : rule.values;
        if (values) return word ? values.find((value) => plain(value) === word) : values[(values.indexOf(now) + 1) % values.length];
        if (typeof now === 'number' && !word) {
            if (now) before[name] = now;
            return now ? 0 : before[name] || rule.default || Math.round(rule.max / 4);
        }
        const value = typeof now !== 'number' ? word === 'team' ? word : '#' + (word || '').toUpperCase() : /^\d{1,3}$/.test(word) ? Number(word) : NaN;
        return fits(rule, value) ? value : undefined;
    }
    // Styles: ready-made looks. A style sets the whole look at once; what it does not mention is as in settings.json.
    const whole = (name) => name === 'box' || name === 'objectives';                         // belongs to the whole picture, not to a view
    const names = (scope) => Object.keys(about.look).filter((name) => typeof scope !== 'number' || !whole(name));
    const inStyle = (style, name) => has(style.look, name) ? style.look[name] : settings[groupOf(name)][name];
    const styleAt = (scope) => settings.styles.findIndex((style) => names(scope).every((name) => inStyle(style, name) === valueAt(scope, name))) + 1;     // 0: none of them
    function useStyle(scope, n) {               // as a whole: with a value of its own for everything, or for nothing if the wider level looks like that
        const style = settings.styles[n - 1], own = names(scope).some((name) => inStyle(style, name) !== wider(scope, name));
        for (const name of names(scope)) decide(scope, name, inStyle(style, name), own);
    }
    function resetLook(scope) {                 // nothing of its own any more; for all setups: as in settings.json
        for (const name of names(scope)) decide(scope, name, scope === 'all' ? settings[groupOf(name)][name] : wider(scope, name));
    }
    const styleOf = (word) => settings.styles[word - 1] ? Number(word) : settings.styles.findIndex((style) => word === plain(style.name)) + 1;       // by number or name
    function swapTeams() {                      // the teams change sides
        for (const what of ['name_', 'logo_']) [chosen.teams[what + 1], chosen.teams[what + 2]] = [chosen.teams[what + 2], chosen.teams[what + 1]];
    }
    const keyName = (key) => SIGNS[key] || key.replace('pad_', 'num ').toUpperCase();
    wear();
    return { rules, about, chosen, looks, fits, whole, swapTeams, load, line, set, setKey, reset, resetSetups, make, add, drop, rename, camera, where, addCamera, dropCamera,
        scene, wear, worn, seen, valueAt, owns, decide, resetLook, meant, styleAt, styleOf, useStyle, styles: settings.styles, keyName };
}

// The parts of a split screen with `count` pictures, in 1/240 of the screen: [x, y, width, height]. The first one is the main picture, which can
// only be in the top left corner.
//   larger     the main picture is two thirds of the screen wide, otherwise all are about the same size
function mwTiles(count, larger) {
    'use strict';
    const row = (n, y, h, w = 240) => Array.from({ length: n }, (_, i) => [i * w / n, y, w / n, h]);
    const column = (n, x, w, h = 240) => Array.from({ length: n }, (_, i) => [x, i * h / n, w, h / n]);
    if (count < 2) return row(1, 0, 240);
    if (larger && count < 5) return [[0, 0, 160, 240], ...column(count - 1, 160, 80)];
    if (larger) return [[0, 0, 160, 160], ...column(count - 4, 160, 80, 160), ...row(3, 160, 80)];      // 5: one beside and three below, 6: two and three
    if (count < 4) return [[0, 0, 120, 240], ...column(count - 1, 120, 120)];
    const top = Math.floor(count / 2);
    return [...row(top, 0, 120), ...row(count - top, 120, 120)];        // 4: 2 + 2, 5: 2 + 3, 6: 3 + 3
}
