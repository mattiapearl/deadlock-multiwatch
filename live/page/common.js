'use strict';
const video = document.querySelector('video'), text = document.querySelector('p'), button = document.querySelector('button');
const sleep = ms => new Promise(done => setTimeout(done, ms));

async function ask(what, data = {}) {
  const reply = await fetch(what, { method: 'POST', body: JSON.stringify(data) });
  if (!reply.ok) throw new Error(`${what}: ${reply.status}`);
  return reply.json();
}

/* all addresses of this PC are in the description at once, so that one question and one answer are enough */
async function described(line) {
  await line.setLocalDescription();
  if (line.iceGatheringState !== 'complete') {
    await Promise.race([sleep(1500), new Promise(done => line.addEventListener('icegatheringstatechange', () => line.iceGatheringState === 'complete' && done()))]);
  }
  return line.localDescription.sdp;
}
