// What the page plays and hears: Rookie's voice, the phone, and the microphone.
import {$, all, app, close, icon, open, remember, remembered, toast} from "./core.js";
import {Rookie} from "./rookie.js";

export const sound = {
  line: null,                                        // what is being said right now, or null
  recorder: null,                                    // the microphone, while someone is speaking
  on: remembered("sound") !== "off",
  speed: 1,
  held: false,                                       // the tour is paused
  skipping: false,                                   // the tour jumps to another chapter, without a sound
};

/* ---------- voices ---------- */

// With no speech keys the browser speaks and listens itself, if it can: Chrome, Edge and Safari do.
// Computers carry joke voices too, and Safari lists those first.
const BEST = [/natural/i, /premium|enhanced/i, /google/i, /^(alex|aaron|daniel|samantha|carmit)/i];
const JOKES = /albert|bad news|bahh|bells|boing|bubbles|cellos|eddy|flo|fred|good news|grand|jester|junior|kathy|organ|ralph|reed|rocko|sandy|shelley|superstar|trinoids|whisper|wobble|zarvox/i;
window.speechSynthesis?.getVoices();                 // some browsers load their voices only when asked
export function browserVoice(text) {
  if (!text || !window.speechSynthesis) return null;
  const language = /[\u0590-\u05ff]/.test(text) ? /^(he|iw)/i : /^en/i;
  const rank = (v) => { const at = BEST.findIndex((good) => good.test(v.name)); return at < 0 ? BEST.length : at; };
  const voices = speechSynthesis.getVoices().filter((v) => language.test(v.lang));
  const serious = voices.filter((v) => !JOKES.test(v.name || ""));
  return (serious.length ? serious : voices).sort((a, b) => rank(a) - rank(b))[0] || null;
}

const waiting = [], atRest = [];
// One player for every line: a phone, and Safari, only play sound from an element that a person has started once.
const player = new Audio();
export function unlock() {
  if (!sound.line) { player.src = SILENCE; player.play().catch(() => {}); }
  if (window.AudioContext) wake();
}
// The shortest sound file there is: 44 bytes that say what it is, and then nothing.
const SILENCE = URL.createObjectURL(new Blob([new Uint8Array([82, 73, 70, 70, 36, 1, 0, 0, 87, 65, 86, 69, 102, 109, 116, 32, 16, 0, 0, 0, 1, 0, 1, 0,
  64, 31, 0, 0, 64, 31, 0, 0, 1, 0, 8, 0, 100, 97, 116, 97, 0, 1, 0, 0]), new Uint8Array(256).fill(128)], {type: "audio/wav"}));

// Safari plays a file only if its server can send it in pieces. So a line is loaded first, and played from memory.
const loaded = new Map();
export function load(url) {
  if (!loaded.has(url)) {
    const file = fetch(url).then((response) => { if (!response.ok) throw Error(response.status); return response.blob(); })
      .then((blob) => ({blob, src: URL.createObjectURL(blob)}));
    file.catch(() => loaded.delete(url));
    loaded.set(url, file);
    if (!app.touring && loaded.size > 30) forget(loaded.keys().next().value);
  }
  return loaded.get(url);
}
// On a live call every line is new and is heard once. The recorded day plays its lines again.
function forget(url) {
  loaded.get(url).then(({src}) => URL.revokeObjectURL(src), () => {});
  loaded.delete(url);
}

// How loud a sound is, as 15 digits for every second. Rookie's mouth moves with it.
async function measure(file) {
  const sound = await new OfflineAudioContext(1, 1, 24000).decodeAudioData(await file.arrayBuffer());
  const samples = sound.getChannelData(0), step = Math.round(sound.sampleRate / 15), levels = [];
  for (let from = 0; from < samples.length; from += step) {
    let sum = 0;
    for (const sample of samples.subarray(from, from + step)) sum += sample * sample;
    levels.push(Math.sqrt(sum / step));
  }
  const loud = [...levels].sort((a, b) => a - b)[Math.floor(0.92 * levels.length)] || 1;
  return levels.map((level) => Math.min(9, Math.floor(9 * (level / loud) ** 0.8))).join("");
}

// line: {url, text, who, seconds, shape}. With no url, the browser's own voice reads the text.
// A recorded line knows its `seconds` and its `shape`, see above.
export function play(line) {
  const voice = line.url || !sound.on ? null : browserVoice(line.text);
  if (sound.recorder || !(line.url || voice || line.seconds)) return;     // never talk over the person speaking
  waiting.push({...line, voice});
  if (!sound.line) next();
}
function next() {
  const line = sound.line = waiting.shift() || null;
  if (!line) { rest(); return; }
  line.held = sound.held;
  const ended = () => { if (sound.line === line && !line.held) next(); };
  // The same time without the sound, so the page keeps its rhythm. A line of unknown length is over at once.
  const quietly = () => {
    let left = 1000 * (line.seconds || 0), since = 0;
    clearInterval(line.watch);
    if (sound.line !== line) return;
    line.go = () => { since = performance.now(); line.timer = setTimeout(ended, left / sound.speed); };
    line.stop = () => { clearTimeout(line.timer); left -= (performance.now() - since) * sound.speed; };
    if (!line.held) line.go();
  };
  line.began = performance.now();
  line.stop = line.go = () => {};
  if (line.url) {
    load(line.url).then(({blob, src}) => {
      if (sound.line !== line) return;
      if (!line.shape) measure(blob).then((shape) => { line.shape = shape; }).catch(() => {});
      Object.assign(player, {src, muted: !sound.on, onended: ended, onerror: quietly});
      player.playbackRate = sound.speed;
      line.stop = () => player.pause();
      line.go = () => player.play().catch((error) => { if (error.name !== "AbortError") quietly(); });
      if (!line.held) line.go();
      watch(line);
    }).catch(quietly);
  } else if (line.voice) {
    const words = new SpeechSynthesisUtterance(line.text);
    Object.assign(words, {voice: line.voice, lang: line.voice.lang, pitch: line.who === "caller" ? 0.8 : 1.05,
                          rate: sound.speed, onend: ended, onerror: ended});
    speechSynthesis.speak(words);
    line.stop = () => speechSynthesis.cancel();
    line.go = ended;                                 // a browser's voice can't be trusted to go on where it stopped
  } else quietly();
}
// Once in a while a browser does not say that a voice has ended, and everything would wait for it. So one that stands still for
// three seconds is over.
function watch(line) {
  let at = -1, stood = 0;
  line.watch = setInterval(() => {
    if (sound.line !== line) { clearInterval(line.watch); return; }
    const now = player.currentTime;
    stood = line.held || now !== at ? 0 : stood + 1;
    at = now;
    if (stood === 12) { line.stop(); next(); }
  }, 250);
}
const rest = () => { for (const resolve of atRest.splice(0)) resolve(); };
export function hush() {
  waiting.length = 0;
  const last = sound.line;
  sound.line = null;
  if (last) last.stop();
  rest();
}
// How long everything that waits to be said still takes, in seconds.
export const left = () => [sound.line, ...waiting].reduce((sum, line) => sum + (line?.seconds || 0), 0)
  - (sound.line ? position() : 0);
export const position = () => (sound.line?.url ? player.currentTime : (performance.now() - (sound.line?.began || 0)) / 1000 * sound.speed);
export function setSpeed(speed) { player.playbackRate = sound.speed = speed; }
// The pause button of the tour. It also holds what begins during the pause: a line, or the ringing of the phone.
export function hold(on) {
  sound.held = on;
  if (!sound.line || sound.line.held === on) return;
  sound.line.held = on;
  if (on) sound.line.stop(); else sound.line.go();
}
export const spoken = () => (sound.line ? new Promise((resolve) => { atRest.push(resolve); }) : Promise.resolve());

Rookie.loud = () => {
  const line = sound.line;
  if (!line || line.who === "caller") return 0;
  const at = line.url ? player.currentTime : (performance.now() - line.began) / 1000;
  if (!line.shape) return 0.55 * Math.abs(Math.sin(at * 8.5) * Math.sin(at * 3.1 + 1));      // nobody measured this one
  const level = (n) => Number(line.shape[n] || 0) / 9, i = Math.floor(at * 15);
  return level(i) + (level(i + 1) - level(i)) * (at * 15 - i);
};

/* ---------- the phone, and small signs that something happened ---------- */

let tones = null, ringer = null;
function wake() { tones ||= new AudioContext(); tones.resume().catch(() => {}); }      // it stays silent if the page is left first
function note([hz, after, length], volume = 0.05) {
  wake();
  const start = tones.currentTime + after, tone = tones.createOscillator(), level = tones.createGain();
  tone.type = "triangle";
  tone.frequency.value = hz;
  level.gain.setValueAtTime(0, start);
  level.gain.linearRampToValueAtTime(volume, start + 0.01);
  level.gain.exponentialRampToValueAtTime(0.0001, start + length);
  tone.connect(level).connect(tones.destination);
  tone.start(start);
  tone.stop(start + length);
}
// Each note: how high, when it starts and how long it lasts, in hertz and seconds.
const SIGNS = {
  ring: [[880, 0, 0.18], [1109, 0.12, 0.18], [1319, 0.24, 0.32], [880, 0.6, 0.18], [1109, 0.72, 0.18], [1319, 0.84, 0.5]],
  connect: [[587, 0, 0.14], [880, 0.1, 0.24]],
  hangup: [[494, 0, 0.14], [330, 0.12, 0.26]],
  ask: [[784, 0, 0.18], [1047, 0.14, 0.34]],
  good: [[523, 0, 0.2], [659, 0.1, 0.2], [784, 0.2, 0.42]],
  bad: [[311, 0, 0.22], [233, 0.16, 0.42]],
  tick: [[1175, 0, 0.05]],
};
export function sign(name) {
  if (sound.on && !sound.skipping && !sound.held && window.AudioContext) for (const one of SIGNS[name]) note(one, name === "ring" ? 0.12 : name === "tick" ? 0.025 : 0.05);
}
export function ring() {
  clearInterval(ringer);
  sign("ring");
  let times = 12;                                    // half a minute, then it gives up
  ringer = setInterval(() => {
    if (sound.held) return;
    if (--times) sign("ring"); else stopRinging();
  }, 2600);
  open("ringing", $("pick-up"));
}
export function stopRinging() {
  clearInterval(ringer);
  close("ringing");
}

/* ---------- the microphone ---------- */

export const Ears = window.SpeechRecognition || window.webkitSpeechRecognition;
let opening = false;
function show(button, live) {
  button.classList.toggle("live", live);
  button.setAttribute("aria-label", live ? "Stop" : "Speak");
  button.replaceChildren(icon(live ? "stop" : "mic"));
}
async function send(path, words, type) {
  app.hearing(true);
  await app.link.post(path, words, type);
  app.hearing(false);
}
// Press once to speak, press again to send. `answering` is a question in the interview, not a call.
export async function toggleMic(button, answering, language) {
  if (opening) return;
  if (sound.recorder) { sound.recorder.stop(); return; }
  if (!app.state.ears.length) { listen(button, answering, language); return; }
  let stream;
  opening = true;
  try { stream = await navigator.mediaDevices.getUserMedia({audio: true}); }
  catch (error) { toast("No microphone: " + error.message); return; }
  finally { opening = false; }
  hush();
  const chunks = [], recorder = sound.recorder = new MediaRecorder(stream);
  recorder.ondataavailable = (e) => chunks.push(e.data);
  recorder.onstop = () => {
    const type = (chunks[0]?.type || "audio/webm").split(";")[0];        // Firefox no longer knows its own by now
    sound.recorder = null;
    stream.getTracks().forEach((track) => track.stop());
    show(button, false);
    send("/audio" + (answering ? "?for=question" : ""), new Blob(chunks, {type}), type);
  };
  recorder.start();
  show(button, true);
}
// No speech key: the browser writes down what it hears.
function listen(button, answering, language) {
  if (!Ears) { toast("This browser cannot listen. Type, or use Chrome, Edge or Safari."); return; }
  hush();
  const words = [], recorder = sound.recorder = new Ears();
  recorder.lang = language === "he" ? "he-IL" : "en-US";
  recorder.continuous = true;
  recorder.onresult = (e) => {
    for (const heard of [...e.results].slice(e.resultIndex)) if (heard.isFinal) words.push(heard[0].transcript.trim());
  };
  recorder.onerror = (e) => { if (e.error !== "no-speech") toast("The browser could not listen: " + e.error); };
  recorder.onend = () => {
    sound.recorder = null;
    show(button, false);
    const text = words.join(" ");
    if (text) send(answering ? "/answer" : "/say", answering ? {choice: "own", text} : {text});
  };
  recorder.start();
  show(button, true);
}

/* ---------- on and off ---------- */

export function setSound(on) {
  sound.on = on;
  remember("sound", on ? "on" : "off");
  player.muted = !on;
  if (!on && sound.line?.voice) hush();
  $("sound").replaceChildren(icon(on ? "loud" : "quiet"));
  $("sound").setAttribute("aria-pressed", on);
}
for (const mic of all("button.mic")) show(mic, false);
