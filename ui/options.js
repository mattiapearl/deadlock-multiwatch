// options.js: the choices people can make, without any panels, so that the tests can run it outside the game. build.py puts it in front
// of multiwatch.js.
//   rules      default and possible values of every choice, in groups like settings.json (CHOICES in build.py)
//   settings   settings.json, checked and completed by build.py
//   about      default and possible values of a setup and of its views, and how many setups there can be (SETUPS in build.py)
function mwOptions(rules, settings, about) {
    'use strict';
    const SIGNS = { comma: ',', period: '.', slash: '/', backslash: '\\', semicolon: ';', apostrophe: '\'', backquote: '`', lbracket: '[',
        rbracket: ']', minus: '-', equal: '=', pageup: 'PAGE UP', pagedown: 'PAGE DOWN', capslock: 'CAPS LOCK', pad_multiply: 'NUM *',
        pad_divide: 'NUM /', pad_plus: 'NUM +', pad_minus: 'NUM -', pad_decimal: 'NUM .' };
    const chosen = {}, copy = (setups) => JSON.parse(JSON.stringify(setups));
    for (const group in rules) chosen[group] = Object.assign({}, settings[group]);
    chosen.setups = copy(settings.setups);

    function each(fn) {
        for (const group in rules) for (const name in rules[group]) fn(group, name, rules[group][name]);
    }
    function fits(rule, value) {                // the same check as fits() in build.py
        if (typeof value !== typeof rule.default) return false;
        if (rule.values) return rule.values.includes(value);
        if (rule.pattern) return new RegExp(rule.pattern).test(value);
        return typeof value !== 'number' || Number.isInteger(value) && value >= rule.min && value <= rule.max;
    }
    function load(line) {                       // what line() made, or the line from before there were options: "1 x y width hud open"
        const old = /^1 (-?\d+) (-?\d+) (\d+) ([01]) ([01])$/.exec(line);
        const data = old ? { window: { x: +old[1], y: +old[2], width: +old[3], hud: old[4] === '1', open: old[5] === '1' } } : JSON.parse(line);
        each((group, name, rule) => {           // anything unknown or impossible is left out
            const value = Object(Object(data)[group])[name];
            if (fits(rule, value)) set(group, name, value);
        });
        if (Array.isArray(Object(data).setups)) {
            chosen.setups = [];
            for (const given of data.setups) add(given);
        }
        if (typeof Object(data).own === 'object' && data.own) own = special((group, name) => Object(Object(data.own)[group])[name]);
    }
    function complete(rules, given) {           // the same in small, for a setup or one of its views
        const out = {};
        for (const name in rules) out[name] = fits(rules[name], Object(given)[name]) ? given[name] : rules[name].default;
        return out;
    }
    function make(given) {                      // a complete setup from what is known about it, or null
        const views = Object(given).views;
        if (!Array.isArray(views) || views.length < 1 || views.length > rules.window.views.max + 1) return null;
        return Object.assign(complete(about.setup, given), { views: views.map((view) => complete(about.view, view)) });
    }
    function add(given) {                       // one more setup; its number, or 0
        const setup = make(given), all = chosen.setups;
        if (!setup || all.length >= about.most) return 0;
        for (let n = all.length + 1; !setup.name || all.some((s) => s.name === setup.name); n++) setup.name = 'Setup ' + n;
        const { key } = setup;
        setup.key = '';
        all.push(setup);
        if (key) setKey(all.length, key);
        return all.length;
    }
    function rename(n, name) {
        name = String(name).trim();
        if (name && fits(about.setup.name, name)) chosen.setups[n - 1].name = name;
    }
    function shorten(setup) {                   // without what is not special about it
        const part = (rules, all) => Object.keys(rules).reduce((out, name) => (all[name] === rules[name].default || (out[name] = all[name]), out), {});
        return Object.assign(part(about.setup, setup), { views: setup.views.map((view) => part(about.view, view)) });
    }
    function line() {                           // only what differs, so that a change in settings.json still counts for the rest
        const out = {};
        each((group, name) => {
            if (chosen[group][name] !== settings[group][name]) (out[group] = out[group] || {})[name] = chosen[group][name];
        });
        if (JSON.stringify(chosen.setups) !== JSON.stringify(settings.setups)) out.setups = chosen.setups.map(shorten);
        if (own) out.own = own;
        return JSON.stringify(out);
    }
    function setKey(what, key) {                // what: an action, or the number of a setup. A key does one thing
        if (key) {
            for (const other in chosen.keys) if (chosen.keys[other] === key) chosen.keys[other] = '';
            for (const setup of chosen.setups) if (setup.key === key) setup.key = '';
        }
        if (typeof what === 'number') chosen.setups[what - 1].key = key; else chosen.keys[what] = key;
    }
    function set(group, name, value) { if (group === 'keys') setKey(name, value); else chosen[group][name] = value; }
    function reset(names) { for (const [group, name] of names) set(group, name, settings[group][name]); }
    function resetSetups() {
        chosen.setups = copy(settings.setups);
        for (const setup of chosen.setups) if (Object.values(chosen.keys).includes(setup.key)) setup.key = '';      // chosen for something else in the meantime
    }
    // What an order from outside may set: everything that is seen in and around the views. The rest has orders of its own.
    const OWN = ['open', 'views', 'split', 'tiles', 'x', 'y', 'width', 'sound'], looks = Object.create(null), before = {};
    const plain = (value) => value === true ? 'on' : value === false ? 'off' : String(value).toLowerCase().replace(/[^a-z0-9]/g, '');
    each((group, name) => { if (group === 'show' || group === 'window' && !OWN.includes(name)) looks[plain(name)] = [group, name]; });
    function meant(what, word) {                // the value that such an order means, or undefined. Without a word: on or off, or the next one
        const [group, name] = looks[what], rule = rules[group][name], now = chosen[group][name], values = typeof now === 'boolean' ? [true, false] : rule.values;
        if (values) return word ? values.find((value) => plain(value) === word) : values[(values.indexOf(now) + 1) % values.length];
        if (typeof now === 'number' && !word) {
            if (now) before[name] = now;
            return now ? 0 : before[name] || rule.default || Math.round(rule.max / 4);
        }
        const value = typeof now !== 'number' ? word === 'team' ? word : '#' + word.toUpperCase() : /^\d{1,3}$/.test(word) ? Number(word) : NaN;
        return fits(rule, value) ? value : undefined;
    }
    // Styles: ready-made looks. A style sets everything that is seen in and around the views at once; what it does not mention is as in
    // settings.json. A look made by hand is kept when a style takes its place: that is style 0.
    const NOT_STYLED = ['hud', 'clean', 'sound_follows', 'guide'], styled = Object.values(looks).filter(([, name]) => !NOT_STYLED.includes(name));
    let own = null;
    function special(value) {                   // what differs from settings.json, in groups like a style
        const out = {};
        for (const [group, name] of styled) {
            const now = value(group, name);
            if (fits(rules[group][name], now) && now !== settings[group][name]) (out[group] = out[group] || {})[name] = now;
        }
        return out;
    }
    const alike = (a, b) => styled.every(([group, name]) => a(group, name) === b(group, name));
    const of = (style) => (group, name) => { const value = Object(style[group])[name]; return value === undefined ? settings[group][name] : value; };
    const present = (group, name) => chosen[group][name];
    const style = () => settings.styles.findIndex((given) => alike(of(given), present)) + 1;           // the one that is on; 0: a look made by hand
    const hasOwn = () => !!own || !style();
    function useStyle(n) {
        const given = n ? settings.styles[n - 1] : style() && own, value = given && of(given);
        if (value) {
            if (!style()) own = special(present);
            for (const [group, name] of styled) chosen[group][name] = value(group, name);
        }
        Object.assign(chosen.window, { hud: true, clean: false });
    }
    function styleOf(word) {                    // the style that an order means, by number or name; "own" is the look made by hand
        if (word === 'own' || word === '0') return hasOwn() ? 0 : undefined;
        return word && settings.styles.findIndex((given, i) => word === String(i + 1) || word === plain(given.name)) + 1 || undefined;
    }
    const keyName = (key) => SIGNS[key] || key.replace('pad_', 'num ').toUpperCase();
    return { rules, about, chosen, looks, load, line, set, setKey, reset, resetSetups, make, add, rename, meant, style, styleOf, useStyle, hasOwn, styles: settings.styles, keyName };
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
