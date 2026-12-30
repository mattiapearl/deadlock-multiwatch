/* on the main PC: shows the pictures of all seats side by side; Windows copies each into its frame in the main game */
const cells = [], pixels = n => Math.round(n * devicePixelRatio);
const STILL = 1000;                                                             // milliseconds without a new picture until it counts as frozen

function tell() {
  const places = cells.map(cell => {
    const at = cell.video.getBoundingClientRect();
    return { x: pixels(at.x), y: pixels(at.y), w: pixels(at.width), h: pixels(at.height), live: cell.live, number: cell.number };
  });
  return ask('state', { at: performance.timeOrigin + performance.now(), w: pixels(innerWidth), h: pixels(innerHeight), cells: places }).catch(() => {});
}
addEventListener('resize', tell);

async function watch(cell, seat) {
  const offer = await ask('offer', { seat });
  if (!offer.sdp) return sleep(500);
  const line = new RTCPeerConnection({ iceServers: [] });
  let over = false, last = 0, patience = 5 * STILL;
  const still = () => performance.now() - last;
  const frame = () => {
    if (over) return;
    last = performance.now();
    patience = 3 * STILL;                                                       // a short gap in the network is no reason to start again
    if (!cell.live) {
      cell.live = true;
      tell();
    }
    cell.video.requestVideoFrameCallback(frame);
  };
  line.ontrack = ({ receiver, streams }) => {
    receiver.jitterBufferTarget = 0;                                            // show every picture at once, nothing is kept in reserve
    receiver.playoutDelayHint = 0;
    cell.video.srcObject = streams[0];
    cell.video.requestVideoFrameCallback(frame);
  };
  try {
    cell.number = offer.number;
    await line.setRemoteDescription({ type: 'offer', sdp: offer.sdp });
    await ask('answer', { seat, number: offer.number, sdp: await described(line) });
    last = performance.now();
    while (still() < patience) {
      await sleep(100);
      if (cell.live && still() > STILL) {
        cell.live = false;
        tell();
      }
    }
  } finally {
    over = true;
    line.close();
    cell.live = false;
    cell.video.srcObject = null;
    tell();
  }
}

function add() {
  const cell = { video: cells.length ? document.body.appendChild(video.cloneNode()) : video, live: false }, seat = cells.push(cell) - 1;
  document.body.style.gridTemplateColumns = `repeat(${Math.ceil(Math.sqrt(cells.length))}, 1fr)`;
  text.textContent = '';
  (async () => {
    for (;;) await watch(cell, seat).catch(() => sleep(1000));
  })();
}

(async () => {
  for (;;) {
    const { seats } = await ask('seats').catch(() => ({ seats: 0 }));
    while (cells.length < seats) add();
    await tell();
    await sleep(500);
  }
})();
