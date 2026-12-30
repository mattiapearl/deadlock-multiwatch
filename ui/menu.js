// menu.js: the main menu and the page after a match are a window of their own, which the script of the views (multiwatch.js) does not
// reach. This one lives there and puts the names and logos of the teams on the pages after a match, where the game shows its own two.
// They come from the settings, and from the views as soon as somebody changes them there: the views say it with a line for the console.
//   teams   {way: 'below' | 'instead' | 'off', logos: true | false, name: [team 1, team 2], logo: [a picture in the package or '', the same for team 2]}
(function (teams) {
    'use strict';
    const menu = $.GetContextPanel(), LINE = /^echo mw_teams (below|instead|off) ([01]) (-|(?:[0-9a-f]{2})+) (-|(?:[0-9a-f]{2})+) (-|[0-9a-f]+) (-|[0-9a-f]+)$/;

    const read = (hex) => hex === '-' ? '' : decodeURIComponent(hex.replace(/../g, '%$&'));     // only hex goes through the console: a name is no command

    function hear(line) {
        const said = LINE.exec(String(line));
        if (!said) return;
        teams = { way: said[1], logos: said[2] === '1', name: [read(said[3]), read(said[4])], logo: [said[5], said[6]].map((id) => id === '-' ? '' : id) };
        [0, 1].forEach(show);
    }

    function make(k, place, picture) {
        const own = $.CreatePanel('Panel', place, 'MwTeam', { hittest: 'false' });
        place.MoveChildAfter(own, picture);                                     // "Victory" stays on top
        own.style.flowChildren = 'right';
        const logo = $.CreatePanel('Image', own, 'MwTeamLogo', { hittest: 'false', scaling: 'stretch-to-fit-preserve-aspect' });
        logo.style.verticalAlign = 'center';
        const name = $.CreatePanel('Label', own, 'MwTeamName', { hittest: 'false' });
        Object.assign(name.style, { verticalAlign: 'center', whiteSpace: 'nowrap', textOverflow: 'shrink', maxWidth: '700px', color: ['#D4870C', '#4E76C4'][k],
            fontFamily: 'VALVEOracle, Reaver, sans-serif', fontWeight: 'bold', textShadow: '0px 2px 10px #000000' });
        return own;
    }

    // The values for `false` are the game's own. A heading: the cards of the players begin right below "Victory", so a line between the two takes a
    // smaller name of the game, and all of it moves up.
    function heading(k, { place, picture, own, ends, size }, below) {
        place.style.transform = `translateY( ${below ? 4 : 40}px )`;
        picture.style.preTransformScale2d = below ? '0.6' : '0.8';
        picture.style.marginTop = below ? '-24px' : ['-16px', '-8px'][k];
        for (const end of ends) end.style.marginTop = below ? '80px' : '44px';
        own.style.horizontalAlign = 'center';
        own.style.marginTop = below ? '58px' : '0px';
        size(below ? 40 : 64, below ? 48 : 80, 16);
    }
    // Above the table there is one line for all of it, up to "Souls": the game's name, ours, "Victory". A long name of ours gets smaller letters.
    function row(k, { page, place, picture, own, label, ends, size }, below, any, logo) {
        const wide = any ? 356 : 320, taken = 8 + (below ? 120 : 0) + (logo ? 44 : 0) + (page.BHasClass('IsWinningTeam') ? 108 : 0);
        place.style.width = wide + 'px';
        place.style.marginRight = 328 - wide + 'px';                            // the columns stay where they are
        picture.style.width = below ? '112px' : '160px';
        picture.style.height = below ? '34px' : '48px';
        label.style.maxWidth = wide - taken + 'px';
        place.style.flowChildren = any ? 'right' : 'none';
        for (const end of ends) end.style.marginLeft = any ? '8px' : ['166px', '156px'][k];
        own.style.verticalAlign = 'bottom';
        own.style.marginLeft = '8px';
        size(26, 36, 8);
    }

    function show(k) {
        const on = teams.way !== 'off', name = on ? teams.name[k] : '', logo = on && teams.logos ? teams.logo[k] : '';
        const any = !!(name || logo), instead = !!name && teams.way === 'instead';
        for (const [path, arrange] of [[[`Team${k + 1}Screen`], heading], [['ScoreboardScreen', `Team${k + 1}`], row]]) {
            const page = path.reduce((p, id) => p && p.FindChildTraverse(id), menu), [place] = page ? page.FindChildrenWithClassTraverse('TeamNameContainer') : [];
            const picture = place && place.GetChild(0), found = place && place.FindChildTraverse('MwTeam');           // the game's own name is a picture
            if (!picture || !any && !found) continue;
            const own = found || make(k, place, picture), image = own.FindChildTraverse('MwTeamLogo'), label = own.FindChildTraverse('MwTeamName');
            own.visible = any;
            picture.visible = !instead;
            image.visible = !!logo;
            if (logo) image.SetImage(`s2r://panorama/images/multiwatch/${logo}_png.vtex`);
            label.visible = !!name;
            label.text = name;
            const size = (text, edge, gap) => {
                label.style.fontSize = text + 'px';
                image.style.width = image.style.height = edge + 'px';
                image.style.marginRight = gap + 'px';
            };
            const ends = ['VictoryLabel', 'DefeatLabel'].flatMap((word) => place.FindChildrenWithClassTraverse(word));
            arrange(k, { page, place, picture, own, label, ends, size }, any && !instead, any, !!logo);
        }
    }

    (function look() {                                                          // the pages are made anew for every match
        if (menu.BHasClass('isShowingPostGamePage')) [0, 1].forEach(show);
        $.Schedule(0.25, look);
    })();
    $.RegisterForUnhandledEvent('CitadelConCommand', hear);
})(MW_TEAMS);
