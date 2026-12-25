// A bench for looking at arenas and models from chosen places (tools/lab.mjs takes the pictures).
import * as THREE from 'three';
import { buildArena, reflect } from './arena.js';
import { shared } from './light.js';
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
  shot(p, t, fov = 75) {
    cam.fov = fov; cam.updateProjectionMatrix(); cam.position.set(...p); cam.lookAt(...t); shared.uTime.value = 3;
    renderer.info.reset(); post.render();
    return renderer.info.render;
  },
};
window.ready = true;
