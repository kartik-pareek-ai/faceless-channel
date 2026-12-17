// A shiba inu sitting on the mat, listening. Drawn facing +x in its own space
// (origin on the ground under the haunch, figure units); the scene mirrors it to face the kid.
// Open strokes over a flat tan fill: back line, chest line, haunch arc, separate legs.
import { el, pen, blot, paint, limb, f, pt, type Vec } from '../lib/ink.ts';
import { spring, pendulum, clamp } from '../lib/motion.ts';
import { oval } from './bg.ts';
import { KPEN } from './kid.ts';

const TAN = '#c98a4b', CREAM = '#f4e8d2';

export interface DogCue {
  tilt: number;    // head roll, degrees (the quizzical tilt)
  lean: number;    // 0..1 leans in toward the book
  down: number;    // 0..1 looks down at the ground in front
  wag: number;     // 0..1 how happy the tail is
  tongue: number;  // 0..1
  ears: number;    // 0..1 ears pricked forward
}

export function createDog(parent: Element) {
  const g = el('g', {}, parent);
  const tailG = el('g', {}, g);
  const tail = paint(tailG, TAN, KPEN);
  const tailIn = el('path', { fill: 'none', stroke: CREAM, 'stroke-width': 1.3, 'stroke-linecap': 'round' }, tailG);
  const farLeg = limb(g, 3, KPEN);
  const body = el('path', { fill: TAN }, g);
  const chest = el('path', { fill: CREAM }, g);
  const neckFill = el('path', { fill: TAN }, g);
  const lines = pen(g, KPEN);
  const fine = pen(g, KPEN * 0.5);
  const nearLeg = limb(g, 3.2, KPEN);
  const paws = paint(g, CREAM, KPEN * 0.8);
  const headG = el('g', {}, g);
  const farEar = paint(headG, TAN, KPEN * 0.8);
  const head = paint(headG, TAN, KPEN);
  const cheek = el('path', { fill: CREAM }, headG);
  const brow = el('path', { fill: CREAM }, headG);
  const nearEarG = el('g', {}, headG);
  const nearEar = paint(nearEarG, TAN, KPEN * 0.8);
  const earIn = pen(nearEarG, KPEN * 0.45);
  const eye = blot(headG);
  const nose = blot(headG);
  const mouth = pen(headG, KPEN * 0.55);
  const tongue = paint(headG, '#d9736f', KPEN * 0.4);

  const tailSwing = pendulum(30, 3.2);
  const headS = { tilt: spring(26, 7), lean: spring(20, 6.5), down: spring(18, 6), ears: spring(40, 7) };
  let blinkT = 2.6, blink = 0, twitchT = 3.4, twitch = 0, wagPh = 0;

  return {
    g,
    draw(t: number, dt: number, c: DogCue) {
      const br = Math.sin(t * 2.1) * 0.3;
      // ---- tail: a shiba curl over the back, wagging from its base
      wagPh += dt * (3 + c.wag * 9);
      const tw = tailSwing.step(Math.sin(wagPh) * (2 + c.wag * 26), dt);
      tailG.setAttribute('transform', `rotate(${f(tw * 9 - 4)} -7.6 -12)`);
      tail.setAttribute('d', 'M-7.2 -11.6 Q-12.6 -14 -13.2 -19.4 Q-13 -25 -7.8 -25.6 Q-2.8 -25.4 -2.6 -21 Q-2.8 -18 -5.6 -17.8 Q-8 -18 -8 -20.4 Q-7.6 -22 -6.2 -22 Q-7 -23.2 -8.6 -22.6 Q-10.4 -21.4 -9.6 -18.6 Q-8.6 -15.6 -4.6 -14.6Z');
      tailIn.setAttribute('d', 'M-11.2 -18.6 Q-11.4 -23.4 -7.6 -24');

      // ---- body (fill first, then the open strokes on top)
      const W: Vec = [0.2, -20.6 - br], TH: Vec = [6.4, -22.2 - br * 0.6];
      body.setAttribute('d', `M-9.8 0 Q-11.4 -6.2 -8.4 -11.6 Q-4.6 -17.6 ${pt(W)} L${pt(TH)} Q8.4 -17 7.4 -11 L7 0Z`);
      chest.setAttribute('d', `M${f(TH[0] - 2)} ${f(TH[1] + 0.6)} L${pt(TH)} Q8.4 -17 7.4 -11 L6.8 -8.6 Q4.6 -10.6 4.2 -15 Q3.8 -19 ${f(TH[0] - 2)} ${f(TH[1] + 0.6)}Z`);
      const strokes = [
        `M-8.6 -10.8 Q-4.8 -17 ${f(W[0] - 0.4)} ${f(W[1] + 0.3)}`,                 // back line, stops short of the neck
        `M${f(TH[0] + 0.3)} ${f(TH[1] + 1.4)} Q8.5 -17 7.5 -11.6`,                  // chest
        'M-9.4 -1.2 Q-11 -6 -8.8 -9.6',                                              // rump
        'M-7.2 -1.6 Q-6.6 -9.4 -1.4 -9 Q2.6 -8.4 2.4 -2.6',                          // haunch
        'M4.4 -9.8 Q2.6 -7.6 0.8 -7.4',                                              // belly
        'M-9.8 0.1 L-3.6 0.2',                                                        // where the rump meets the mat
      ];
      lines.setAttribute('d', strokes.join(' '));
      fine.setAttribute('d', 'M-4.8 -12.6 q1.2 1.4 0.6 3 M-2 -15.6 q1 1 0.6 2.2');
      farLeg.draw([[3.6, -10.6], [3.9, -5], [4.2, -0.9]], [0.3, 0.6]);
      nearLeg.draw([[6, -10.8], [6.4, -5], [6.8, -0.9]], [0.3, 0.6]);
      paws.setAttribute('d', `${oval(7.6, -0.9, 2.2, 1.1)} ${oval(5, -0.9, 2.1, 1.05)} ${oval(1.4, -0.9, 2.6, 1.1)}`);

      // ---- head: tilt, lean in, look down — all through springs so it settles
      const tilt = headS.tilt.step(c.tilt, dt), lean = headS.lean.step(c.lean, dt), down = headS.down.step(c.down, dt), ears = headS.ears.step(c.ears, dt);
      const N: Vec = [2.6 + lean * 2.4 + down * 2.2, -23.4 - br * 0.6 - lean * 0.4 + down * 2.8];
      const rot = tilt + down * 24 + lean * 6;
      headG.setAttribute('transform', `translate(${pt(N)}) rotate(${f(rot)})`);
      // neck joins the head to the body whatever the head does
      const back: Vec = [N[0] - 1.8, N[1] - 1.2], front: Vec = [N[0] + 3.4, N[1] + 2.4];
      neckFill.setAttribute('d', `M${f(W[0] - 1.2)} ${f(W[1] + 1.4)} L${pt(back)} L${pt(front)} L${f(TH[0] + 0.3)} ${f(TH[1] + 1.4)}Z`);
      lines.setAttribute('d', lines.getAttribute('d') + ` M${f(W[0] + 0.2)} ${f(W[1] - 0.2)} Q${f((W[0] + back[0]) / 2 - 0.6)} ${f((W[1] + back[1]) / 2)} ${pt(back)}`);

      head.setAttribute('d', 'M-2.2 -2 Q-3.6 -8.6 1.6 -10.4 Q5.6 -11 6.8 -7.6 Q8 -6.6 11.4 -4.8 Q12.8 -4 12.4 -3 Q11.6 -1.6 9.6 -1.4 Q7 -0.4 5 0.6 Q1.4 1.8 -0.6 0.8 Q-1.8 0 -2.2 -2Z');
      cheek.setAttribute('d', 'M3.4 -2.6 Q7 -3.4 11.2 -2.6 Q11.4 -1.8 9.6 -1.6 Q7 -0.6 5 0.4 Q2.6 1.2 1.6 0 Q2 -1.8 3.4 -2.6Z');
      brow.setAttribute('d', oval(4.4, -7.6, 0.9, 0.55));
      // ears, pricked forward when interested, with an occasional twitch
      twitchT -= dt; if (twitchT < 0) { twitchT = 2.4 + ((t * 7.31) % 3); twitch = 1; }
      twitch = Math.max(0, twitch - dt * 4);
      const ea = -6 + ears * 10 + Math.sin(twitch * 18) * 8 * twitch;
      nearEarG.setAttribute('transform', `rotate(${f(ea)} 2.6 -9.6)`);
      nearEar.setAttribute('d', 'M0.4 -9.4 Q0.8 -14 2.2 -16.2 Q4.6 -13.4 5 -9.8 Q2.6 -10.6 0.4 -9.4Z');
      earIn.setAttribute('d', 'M1.6 -10.4 Q2 -13 2.4 -14.2 Q3.4 -12.4 3.6 -10.6');
      farEar.setAttribute('d', `M-2 -8.6 Q${f(-2.2 + ears)} -12.8 ${f(-1 + ears * 1.2)} -15 Q1.2 -12.6 1.2 -9.4Z`);
      // eye: a dark almond that blinks
      blinkT -= dt; if (blinkT < 0) { blinkT = 2.2 + ((t * 3.7) % 2.6); blink = 1; }
      blink = Math.max(0, blink - dt * 7);
      const open = 1 - Math.sin(Math.PI * clamp(1 - blink, 0, 1)) * (blink > 0 ? 1 : 0);
      eye.setAttribute('d', `M4.4 -5.9 Q5.4 ${f(-5.9 - 1.1 * open)} 6.6 -6 Q5.4 ${f(-5.9 + 0.7 * open)} 4.4 -5.9Z`);
      nose.setAttribute('d', 'M11.4 -4.4 Q12.9 -4.6 12.8 -3.2 Q12.2 -2.6 11.4 -3.2Z');
      mouth.setAttribute('d', `M11.2 -2.2 Q9.6 ${f(-1.4 - c.tongue * 0.4)} 8 -1.9`);
      tongue.setAttribute('d', c.tongue > 0.05 ? `M9.2 -1.7 Q9.6 ${f(-1.7 + 2.6 * c.tongue)} 10.6 ${f(-1.6 + 2.2 * c.tongue)} Q11 -1.6 10.6 -1.9Z` : '');
    },
  };
}
