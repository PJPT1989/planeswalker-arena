// A bench for looking at arenas and models from chosen places (tools/lab.mjs takes the pictures).
import * as THREE from 'three';
import { buildArena, reflect } from './arena.js';
import { shared } from './light.js';
import { Actor, loadActor, loadDetail } from './actors.js';
import { Body, Arms, loadGear } from './pose.js';
import { WEAPON_ORDER } from './data.js';
import { Post } from './post.js';
import D from './data.js';

const c = document.querySelector('canvas'), renderer = new THREE.WebGLRenderer({ canvas: c, preserveDrawingBuffer: true });
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap;
renderer.setSize(innerWidth, innerHeight, false);
const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(60, innerWidth / innerHeight, .05, 1200), post = new Post(renderer, scene, cam);
post.setup({ msaa: 4, bloom: true, sharp: .25 }, innerWidth, innerHeight, 1);
let A;
export function sunAt(sun, id) {
  const t = D.MAPS.find(m => m.id === id).theme, e = t.sun_elev * Math.PI / 180, a = t.sun_az * Math.PI / 180;
  sun.position.set(Math.sin(a) * Math.cos(e), Math.sin(e), Math.cos(a) * Math.cos(e)).multiplyScalar(120);
}
window.lab = {
  D,
  async arena(id) {
    if (A) scene.remove(A.root);
    A = await buildArena(id, renderer);
    scene.add(A.root); sunAt(A.sun, id); post.mood(A.look);
    reflect(renderer, scene, A.look.eye);
    renderer.info.autoReset = false;
    return A.head.points;
  },
  /** names: walkers or gear; `walker/weapon/what` strikes a pose (run, back, left, air, up, down, stand, dead). */
  async actors(names, at, gap = 1) {
    lab.detail ||= await Promise.all([loadDetail(), loadGear()]);
    lab.cast?.forEach(a => scene.remove(a));
    lab.cast = [];
    for (const [i, n] of names.entries()) {
      const [name, weapon, how] = n.split('/'), m = await loadActor(name), a = weapon ? new Body(m) : new Actor(m);
      a.position.set(at[0] + (i - (names.length - 1) / 2) * gap, at[1], at[2]); scene.add(a); lab.cast.push(a);
      if (weapon) {
        const v = { run: [0, 8], back: [0, -8], left: [8, 0], diag: [6, 6], air: [0, 7], cut: [0, 0] }[how] || [0, 0], s = { vel: new THREE.Vector3(v[0], how === 'air' ? 3 : 0, v[1]), yaw: Math.PI, pitch: { up: .8, down: -.8 }[how] || 0, floor: how !== 'air', weapon, firing: false, dead: 0, t: 1 };
        for (let k = 0; k < 47 + i * 5; k++) { if (how === 'cut') a.heat = .5; if (how === 'dead') s.dead = k / 60; a.update(s, 1 / 60); }
      }
    }
  },
  /** The player's view with each weapon. */
  async arms(walker, w, p, t, fire = 0) {
    lab.detail ||= await Promise.all([loadDetail(), loadGear()]);
    lab.arms && lab.vs?.remove(lab.va);
    lab.vs ||= new THREE.Scene(); lab.va = new Arms(await loadActor(walker)); lab.vs.add(lab.va);
    if (!lab.vl) { lab.vl = new THREE.DirectionalLight(A.look.sunCol, A.look.sun); lab.vl.position.copy(A.sun.position); lab.vs.add(lab.vl, lab.vl.target); lab.vc = new THREE.PerspectiveCamera(58, innerWidth / innerHeight, .01, 20); post.addView(lab.vs, lab.vc); }
    lab.vs.environment = scene.environment;
    cam.position.set(...p); cam.lookAt(...t); cam.updateMatrixWorld(); lab.vc.position.copy(cam.position); lab.vc.quaternion.copy(cam.quaternion);
    const s = { weapon: w, lift: 1, speed: 0, floor: true, stride: 0, firing: false, dyaw: 0, dpitch: 0, zoom: false, t: 1 };
    for (let k = 0; k < 5; k++) { if (fire) { lab.va.heat = fire; lab.va.swing = fire; } lab.va.update(s, 1 / 600, cam); }
  },
  shot(p, t, fov = 75) {
    cam.fov = fov; cam.updateProjectionMatrix(); cam.position.set(...p); cam.lookAt(...t); shared.uTime.value = 3;
    renderer.info.reset(); post.render();
    return renderer.info.render;
  },
};
window.ready = true;
