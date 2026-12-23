// Rookie itself, drawn in SVG. It blinks, looks at the pointer, changes its mood and moves its mouth.
const NAME_TAG = "M-90.1 41.5 -91 40.2 -90.5 40.2 -89.9 32.6 -85.8 16.7 -83.2 17.6 -75.6 8.7 -70.7 6.4 -63.7 12 -59.9 20.4 -59.9 24 -61.5 27.2 -64.3 29.4 -75 33.6 -69.3 37.1 -58.2 39.3 -56.8 42.3 -57.1 44.9 -56.3 45.1 -58.5 47.4 -63.8 47.6 -75.1 43.6 -81.6 39 -83.9 44.9 -86.7 46.4 -89.9 44.3ZM-72.5 17.4 -76.8 22.3 -78 25.2 -68.8 22.1 -69.7 19.6ZM-25.9 30.2 -24.6 35.6 -25.7 39.6 -30.8 43.5 -36.2 45.4 -43.2 46.8 -49.5 46.3 -53.5 44 -56 40 -55.8 34.6 -52.7 28 -48.3 22.7 -35.8 12.7 -33.3 13.6 -30.6 16.3 -29.8 18.2 -30.8 20.1 -30.5 21.5ZM-32.5 35.2 -31.6 33.5 -31.9 31.7 -35.8 24.7 -37.4 25.8 -39 25.3 -45.4 30.5 -48.4 35.3 -49.1 38 -45.7 39 -39.6 38.4ZM8 30.2 9.4 35.6 8.3 39.6 3.2 43.5 -2.2 45.4 -9.3 46.8 -15.5 46.3 -19.5 44 -22 40 -21.8 34.6 -18.7 28 -14.3 22.7 -1.8 12.7 0.6 13.6 3.4 16.3 4.2 18.2 3.1 20.1 3.5 21.5ZM1.5 35.2 2.4 33.5 2 31.7 -1.9 24.7 -3.5 25.8 -5 25.3 -11.4 30.5 -14.4 35.3 -15.1 38 -11.8 39 -5.7 38.4ZM43.1 44.1 37.6 43.9 32.9 42.2 25.8 36.8 18 46.1 16.2 46.9 13.6 45.6 12.8 41.6 11.8 40.9 12.1 37.5 18.1 19.4 21.6 13.9 26.2 15.3 27.9 17.9 24.7 26.5 33.2 19.9 40.9 15.5 45 19.1 45.3 20.3 44.4 22.1 31 32 34.4 35.4 38.5 36.3 43.6 36 47.2 38.7 46 42ZM57.3 42.3 57.3 44.3 56.2 45.9 52 46.5 49.1 38 51.8 21.4 53.6 16 57.7 13.6 60.7 22.2 57.4 33.4ZM92.8 16.3 92.9 18.1 90.3 20.6 75.6 24.4 76 26.2 84.5 25.9 86 28.1 87.5 28.7 87.8 30.4 82.3 33.7 74 33.7 71.3 38.7 81.4 38.4 86.6 37 90.4 40.8 89.1 42.9 86.2 44.8 79.5 46.2 71 46.6 66 44.8 64.7 43.2 63.9 37.2 68.8 26.3 67.3 23.6 66.6 19.7 67.2 19 76.6 15.8 88 13.9 89.7 13.8Z";
const INK = "#12141c", YELLOW = "#ffd93b";
const EYE = `<rect x="-27" y="-48" width="54" height="96" rx="27" fill="${INK}"/><circle cx="9" cy="-24" r="10" fill="#fff"/>`;
const drawing = (clip) => `
<g class="body">
  <path d="M96 910C96 742 214 664 400 664s304 78 304 246z" class="suit"/>
  <path d="M318 672c18 44 46 66 82 66s64-22 82-66l-38-20h-88z" fill="#fff"/>
  <path d="M400 738l-34 40 34 132 34-132z" fill="${YELLOW}"/>
  <g transform="translate(566 800) rotate(-5)">
    <rect x="-108" y="-62" width="216" height="140" rx="16" fill="#fff"/>
    <path d="M-108-46a16 16 0 0 1 16-16H92a16 16 0 0 1 16 16v32h-216z" fill="#e5342b"/>
    <text x="0" y="-36" text-anchor="middle" font-weight="800" font-size="22" letter-spacing="3" fill="#fff">HELLO</text>
    <text x="0" y="-19" text-anchor="middle" font-weight="600" font-size="14" fill="#fff">my name is</text>
    <path d="${NAME_TAG}" fill="${INK}"/>
  </g>
</g>
<g class="head">
  <path d="M150 372C140 92 660 92 650 372" fill="none" class="band" stroke-width="36" stroke-linecap="round"/>
  <rect x="172" y="168" width="456" height="452" rx="196" fill="#fff"/>
  <path d="M172 420c0 130 88 200 228 200s228-70 228-200c-24 104-110 152-228 152s-204-48-228-152z" fill="#dde5fb"/>
  <g class="cheeks" fill="#ffb9b0"><ellipse cx="262" cy="468" rx="34" ry="20"/><ellipse cx="538" cy="468" rx="34" ry="20"/></g>
  <g class="eye left">${EYE}</g><g class="eye right">${EYE}</g>
  <g fill="none" stroke="${INK}" stroke-linecap="round">
    <path class="arc left" d="M-38 16Q0-34 38 16" stroke-width="20"/><path class="arc right" d="M-38 16Q0-34 38 16" stroke-width="20"/>
    <path class="brow left" d="M-36 0H36" stroke-width="18"/><path class="brow right" d="M-36 0H36" stroke-width="18"/>
  </g>
  <clipPath id="${clip}"><path/></clipPath>
  <path class="mouth" fill="${INK}" stroke="${INK}" stroke-width="13" stroke-linejoin="round" stroke-linecap="round"/>
  <ellipse class="tongue" rx="40" ry="26" fill="#ff7a6b" clip-path="url(#${clip})"/>
  <rect x="112" y="312" width="92" height="184" rx="44" fill="${YELLOW}"/><rect x="596" y="312" width="92" height="184" rx="44" fill="${YELLOW}"/>
  <path d="M160 492c6 92 74 132 142 122" fill="none" class="band" stroke-width="16" stroke-linecap="round"/>
  <rect x="286" y="592" width="70" height="38" rx="19" class="mic"/>
</g>`;

// A face in numbers: how open the eyes are, whether they are happy arcs, the angle of each brow, how high
// the brows sit and whether they show, the smile, where it looks, and how the head tilts.
const CALM = {open: 1, arcs: 0, left: -3, right: 3, height: 0, brows: 0, smile: 0.55, x: 0, y: 0, tilt: 0};
const MOODS = {
  calm: {},
  happy: {arcs: 1, left: -6, right: 6, height: -8, smile: 1, tilt: -2},
  proud: {open: 0.72, left: -8, right: 8, height: -16, brows: 1, smile: 1, y: -6, tilt: -4},
  talk: {smile: 0.8, left: -6, right: 6, height: -6},
  listen: {open: 1.05, left: -5, right: 5, height: -14, brows: 1, smile: 0.35, tilt: 4},
  read: {open: 0.8, left: -4, right: 4, height: -6, brows: 1, smile: 0.2, x: 22, y: 12, tilt: 2},
  think: {open: 0.92, left: -12, right: 3, height: -16, brows: 1, smile: 0.1, x: 20, y: -20, tilt: 5},
  ask: {open: 1.05, left: -15, right: 9, height: -14, brows: 1, smile: 0.5, tilt: -5},
  worry: {open: 1.05, left: -16, right: 16, height: -8, brows: 1, smile: -0.35, y: 4, tilt: 3},
  sad: {open: 0.66, left: -20, right: 20, brows: 1, smile: -0.6, x: -8, y: 22, tilt: 6},
};
const STILL = matchMedia("(prefers-reduced-motion: reduce)");
const FOLLOWS = ["calm", "happy", "listen", "talk"]; // the moods in which it has time to look at the pointer

export class Rookie {
  static loud = () => 0;                             // how loud it is talking right now, 0 to 1: see sound.js
  static all = new Set();

  constructor(holder, headOnly = false) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", headOnly ? "88 92 624 560" : "0 60 800 850");
    svg.setAttribute("class", "rookie");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "Rookie, a small robot with yellow headphones");
    svg.innerHTML = drawing(`mouth-${Rookie.all.size}`);
    holder.replaceChildren(svg);
    this.svg = svg;
    this.part = (name) => svg.querySelector("." + name);
    this.now = {...CALM};
    this.mood = "calm";
    this.gaze = [0, 0];
    this.blink = 2;
    Rookie.all.add(this);
    if (Rookie.all.size === 1) Rookie.start();
  }

  static start() {
    let last = 0;
    const tick = (ms) => {
      const time = ms / 1000, passed = Math.min(0.1, time - last);
      last = time;
      for (const one of Rookie.all) if (one.svg.isConnected && one.svg.checkVisibility?.() !== false) one.draw(time, passed);
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
    addEventListener("pointermove", (e) => { for (const one of Rookie.all) one.look(e.clientX, e.clientY); }, {passive: true});
  }

  look(x, y) {
    const box = this.svg.getBoundingClientRect(), near = (d) => Math.max(-1, Math.min(1, d / 500));
    this.gaze = [near(x - box.left - box.width / 2), near(y - box.top - box.height * 0.4)];
  }

  draw(time, passed) {
    const still = STILL.matches, target = {...CALM, ...MOODS[this.mood]}, now = this.now;
    if (FOLLOWS.includes(this.mood) && !still) { target.x += 18 * this.gaze[0]; target.y += 14 * this.gaze[1]; }
    const step = still ? 1 : 1 - Math.exp(-11 * passed);
    for (const key in target) now[key] += (target[key] - now[key]) * step;

    const loud = Rookie.loud();
    if (time > this.blink + 0.15) this.blink = time + 1.8 + 3 * Math.random();
    const shut = !still && time > this.blink ? 1 - 0.94 * Math.sin(Math.PI * (time - this.blink) / 0.15) : 1;
    const sway = still ? 0 : 1.1 * Math.sin(time * 1.9), bob = still ? 0 : 3 * Math.sin(time * 2.4) - 12 * loud;
    this.part("body").setAttribute("transform", `translate(0 ${still ? 0 : (2.5 * Math.sin(time * 2.4 - 0.5)).toFixed(1)})`);
    this.part("head").setAttribute("transform",
      `translate(${(now.x * 0.35).toFixed(1)} ${(bob + now.y * 0.4).toFixed(1)}) rotate(${(now.tilt + sway).toFixed(2)} 400 620)`);

    const flat = Math.max(0.08, Math.abs(2 * now.arcs - 1)), happy = now.arcs > 0.5;     // round eyes fold into arcs
    for (const [side, cx] of [["left", 318], ["right", 482]]) {
      const at = `translate(${(cx + now.x).toFixed(1)} ${(372 + now.y).toFixed(1)})`;
      const eye = this.svg.querySelector(`.eye.${side}`), arc = this.svg.querySelector(`.arc.${side}`);
      const brow = this.svg.querySelector(`.brow.${side}`);
      eye.setAttribute("transform", `${at} scale(1 ${(now.open * shut * flat).toFixed(3)})`);
      arc.setAttribute("transform", `${at} scale(1 ${flat.toFixed(3)})`);
      eye.style.opacity = happy ? 0 : 1;
      arc.style.opacity = happy ? 1 : 0;
      brow.setAttribute("transform", `translate(${(cx + now.x).toFixed(1)} ${(288 + now.y + now.height).toFixed(1)}) rotate(${now[side].toFixed(1)})`);
      brow.style.opacity = now.brows.toFixed(2);
    }
    this.part("cheeks").style.opacity = (0.35 + 0.5 * Math.max(0, now.smile)).toFixed(2);

    const wide = 52 - 12 * loud, x = 400 + now.x * 0.9, y = 498 + now.y * 0.8;
    const curve = 20 * now.smile * (1 - 0.6 * loud), low = y + 1.4 * curve + 72 * loud, p = (v) => v.toFixed(1);
    const mouth = `M${p(x - wide)} ${p(y)}Q${p(x)} ${p(y + 1.5 * curve)} ${p(x + wide)} ${p(y)}`
      + `Q${p(x + wide * 0.7)} ${p(low)} ${p(x)} ${p(low)}Q${p(x - wide * 0.7)} ${p(low)} ${p(x - wide)} ${p(y)}Z`;
    this.part("mouth").setAttribute("d", mouth);
    this.svg.querySelector("clipPath path").setAttribute("d", mouth);
    this.part("tongue").setAttribute("cx", p(x));
    this.part("tongue").setAttribute("cy", p(y + curve + 72 * loud + 6));
    this.part("tongue").style.opacity = loud > 0.25 ? 1 : 0;
  }
}
