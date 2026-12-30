/* on a seat: sends the picture of the game's window to the main PC */
const MEGABITS = 40;
let stream = null, line = null, number = 0;

const alive = () => stream && stream.getVideoTracks()[0].readyState === 'live';

async function capture() {
  while (!alive()) {
    try {
      if (!(await ask('ready')).ready) {                                        // the game has no window yet
        await sleep(500);
        continue;
      }
      stream = await navigator.mediaDevices.getDisplayMedia({ audio: false, selfBrowserSurface: 'exclude', surfaceSwitching: 'exclude',
        video: { frameRate: { ideal: 60, max: 60 }, width: { max: 1920 }, height: { max: 1080 } } });
      stream.getVideoTracks()[0].contentHint = 'motion';
      video.srcObject = stream;
      button.hidden = true;
      text.textContent = '';
    } catch (e) {                                                               // the browser wants a click first
      text.textContent = e.name === 'InvalidStateError' ? 'Click the button to send the picture of the game.' : 'Waiting for the game ...';
      button.hidden = e.name !== 'InvalidStateError';
      await Promise.race([sleep(2000), new Promise(done => { button.onclick = done; })]);
    }
  }
}

/* without these the picture starts blurred and takes several seconds to become sharp */
const quick = sdp => sdp.replace(/a=fmtp:(\d+) (.*)/g, (all, id, rest) => /apt=/.test(rest) ? all : `a=fmtp:${id} ${rest};x-google-start-bitrate=20000;x-google-max-bitrate=${MEGABITS * 1000}`);

async function send() {
  if (line) line.close();
  line = new RTCPeerConnection({ iceServers: [] });
  const way = line.addTransceiver(stream.getVideoTracks()[0], { direction: 'sendonly', streams: [stream], sendEncodings: [{ maxBitrate: MEGABITS * 1e6, maxFramerate: 60 }] });
  const codecs = RTCRtpSender.getCapabilities('video').codecs, first = c => /h264/i.test(c.mimeType) ? 0 : 1;
  way.setCodecPreferences([...codecs].sort((a, b) => first(a) - first(b)));    // the graphics card can encode H264 on every PC
  const { answer } = await ask('offer', { number, sdp: await described(line) });
  if (!answer) return;
  await line.setRemoteDescription({ type: 'answer', sdp: quick(answer) });
  const how = way.sender.getParameters();
  how.degradationPreference = 'maintain-framerate';
  await way.sender.setParameters(how);
}

(async () => {
  for (;;) {
    await capture();
    try {
      const { need, wrong } = await ask('need', { number, source: stream.getVideoTracks()[0].label });
      if (wrong) {                                                              // another window with this title
        stream.getVideoTracks()[0].stop();
        text.textContent = wrong;
        await sleep(2000);
      }
      if (wrong || !need || need === number || !alive()) continue;
      number = need;
      await send();
    } catch (e) {
      text.textContent = String(e);
      await sleep(1000);
    }
  }
})();
