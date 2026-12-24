// options.js: the choices people can make, without any panels, so that the tests can run it outside the game. build.py puts it in front
// of multiwatch.js.
//   rules      default and possible values of every choice, in groups like settings.json (CHOICES in build.py)
//   settings   settings.json, checked and completed by build.py
function mwOptions(rules, settings) {
    'use strict';
    const SIGNS = { comma: ',', period: '.', slash: '/', backslash: '\\', semicolon: ';', apostrophe: '\'', backquote: '`', lbracket: '[',
        rbracket: ']', minus: '-', equal: '=', pageup: 'PAGE UP', pagedown: 'PAGE DOWN', capslock: 'CAPS LOCK', pad_multiply: 'NUM *',
        pad_divide: 'NUM /', pad_plus: 'NUM +', pad_minus: 'NUM -', pad_decimal: 'NUM .' };
    const chosen = {};
    for (const group in rules) chosen[group] = Object.assign({}, settings[group]);

    function each(fn) {
        for (const group in rules) for (const name in rules[group]) fn(group, name, rules[group][name]);
    }
    function fits(rule, value) {                // the same check as fits() in build.py
        if (typeof value !== typeof rule.default) return false;
        if (rule.values) return rule.values.includes(value);
        if (rule.pattern) return new RegExp(rule.pattern).test(value);
        return typeof value !== 'number' || value >= rule.min && value <= rule.max;
    }
    function load(line) {                       // what line() made, or the line from before there were options: "1 x y width hud open"
        const old = /^1 (-?\d+) (-?\d+) (\d+) ([01]) ([01])$/.exec(line);
        const data = old ? { window: { x: +old[1], y: +old[2], width: +old[3], hud: old[4] === '1', open: old[5] === '1' } } : JSON.parse(line);
        each((group, name, rule) => {           // anything unknown or impossible is left out
            const value = Object(Object(data)[group])[name];
            if (fits(rule, value)) set(group, name, value);
        });
    }
    function line() {                           // only what differs, so that a change in settings.json still counts for the rest
        const out = {};
        each((group, name) => {
            if (chosen[group][name] !== settings[group][name]) (out[group] = out[group] || {})[name] = chosen[group][name];
        });
        return JSON.stringify(out);
    }
    function set(group, name, value) {
        if (group === 'keys' && value) for (const other in chosen.keys) if (chosen.keys[other] === value) chosen.keys[other] = '';    // a key does one thing
        chosen[group][name] = value;
    }
    function reset(names) { for (const [group, name] of names) set(group, name, settings[group][name]); }
    const keyName = (key) => SIGNS[key] || key.replace('pad_', 'num ').toUpperCase();
    return { rules, chosen, load, line, set, reset, keyName };
}
