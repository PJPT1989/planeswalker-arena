// Everything that moves: loads the Blender models of public/assets/actors (tools/blender/actor_kit.py)
// and draws them with one kind of material, lit by the arena's baked light probes and its live sun.
import * as THREE from 'three';
import { fetchBin } from './arena.js';
import { shared, PROBE, BAKED } from './light.js';

const detail = { tDA: { value: null }, tDN: { value: null } };

async function stack(url) {
  const im = new Image(); im.src = url; await im.decode();
  const w = im.width, layers = im.height / w, c = document.createElement('canvas');
  c.width = w; c.height = im.height;
  const x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(im, 0, 0);
  const t = new THREE.DataArrayTexture(new Uint8Array(x.getImageData(0, 0, w, im.height).data.buffer), w, w, layers);
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.generateMipmaps = true; t.anisotropy = 4; t.needsUpdate = true;
  return t;
}
export async function loadDetail() {
  [detail.tDA.value, detail.tDN.value] = await Promise.all([stack('assets/textures/detail_a.webp'), stack('assets/textures/detail_n.webp')]);
}

const cache = {};
export const loadActor = name => cache[name] ||= (async () => {
  const { head, buf, base } = await fetchBin(`assets/actors/${name}.bin`);
  const lods = head.lods.map(l => {
    const n = l.verts, at = base + l.at, S = 32, g = new THREE.BufferGeometry(), raw = buf.slice(at, at + n * S), u16 = new Uint16Array(raw), i16 = new Int16Array(raw), pos = new Float32Array(n * 3), uv = new Float32Array(n * 2);
    for (let i = 0; i < n; i++) {
      for (let k = 0; k < 3; k++) pos[i * 3 + k] = l.lo[k] + u16[i * 16 + k] * l.step;
      uv[i * 2] = i16[i * 16 + 6] / 2048; uv[i * 2 + 1] = i16[i * 16 + 7] / 2048;
    }
    const i8 = new THREE.InterleavedBuffer(new Int8Array(raw), S), u8 = new THREE.InterleavedBuffer(new Uint8Array(raw), S), I = (b, k, o, z) => new THREE.InterleavedBufferAttribute(b, k, o, z);
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('normal', I(i8, 3, 8, true)); g.setAttribute('aUv', new THREE.BufferAttribute(uv, 2));
    g.setAttribute('aLayer', I(u8, 1, 11, false)); g.setAttribute('aCol', I(u8, 4, 16, true)); g.setAttribute('aMat', I(u8, 4, 20, false));
    g.setAttribute('skinIndex', I(u8, 4, 24, false)); g.setAttribute('skinWeight', I(u8, 4, 28, true));
    const W = l.wide ? Uint32Array : Uint16Array;
    g.setIndex(new THREE.BufferAttribute(new W(buf.slice(at + n * S, at + n * S + l.tris * 3 * W.BYTES_PER_ELEMENT)), 1));
    return g;
  });
  const inverse = head.bones.map(b => new THREE.Matrix4().makeTranslation(-b[2], -b[3], -b[4]));
  return { name, lods, bones: head.bones, inverse, points: head.points, scale: head.scale };
})();

/** One material per thing drawn, because each has its own team colour, flash and fade; they share a program. */
export function actorMaterial({ view = false } = {}) {
  const m = new THREE.MeshStandardMaterial();
  m.u = { uTeam: { value: new THREE.Color('#f2d98c') }, uFlash: { value: new THREE.Vector4(1, 1, 1, 0) }, uGone: { value: 0 }, uHeat: { value: 0 }, uAt: { value: new THREE.Vector3() }, };
  if (view) m.defines = { ...m.defines, VIEW: 1 };
  m.onBeforeCompile = s => {
    Object.assign(s.uniforms, shared, detail, m.u);
    s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>
      attribute vec2 aUv; attribute float aLayer; attribute vec4 aCol, aMat; varying vec2 vUvT; varying vec4 vCol, vMat; varying vec3 vW, vN, vRest; flat varying float vLay;`)
      .replace('#include <skinning_vertex>', `#include <skinning_vertex>
      vUvT = aUv; vLay = aLayer; vCol = vec4(pow(aCol.rgb, vec3(2.2)), aCol.a); vMat = vec4(aMat.xy / 255., aMat.zw); vRest = position; vW = (modelMatrix * vec4(transformed, 1.)).xyz; vN = normalize(mat3(modelMatrix) * objectNormal);`);
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
      precision highp sampler2DArray;
      uniform sampler2DArray tDA, tDN; uniform vec3 uTeam, uAt; uniform vec4 uFlash; uniform float uGone, uHeat;
      varying vec2 vUvT; varying vec4 vCol, vMat; varying vec3 vW, vN, vRest; flat varying float vLay;${PROBE}`)
      .replace('#include <map_fragment>', /* glsl */`
        float flag = floor(vMat.z + .5), ao = vCol.a, edge = 0.;
        if (uGone > 0.) { float n = vnoise(vRest.xy * 14. + vRest.z * 9.) * .65 + vnoise(vRest.zy * 34.) * .35; if (n < uGone * 1.08) discard; edge = smoothstep(.14, 0., n - uGone * 1.08); }
        // how often each surface repeats, and how deep it looks: plain, stone.., cloth, .., leather
        float tile = vLay < .5 ? 2.5 : abs(vLay - 11.) < .5 ? 9. : abs(vLay - 13.) < .5 ? 6. : abs(vLay - 10.) < .5 ? 5. : 3., deep = abs(vLay - 11.) < .5 ? .45 : vLay < .5 ? .5 : .7;
        vec2 q = vUvT * tile; vec3 da = texture(tDA, vec3(q, vLay)).rgb, dn = texture(tDN, vec3(q, vLay)).xyz;
        vec3 base = vCol.rgb * da * 2., glow = vec3(0.); float skinny = 0.;
        if (flag == 1.) base *= uTeam;
        else if (flag == 2.) { glow = vCol.rgb * (3.2 + .6 * sin(uTime * 3. + vRest.y * 9.)) * (1. + uHeat * 2.); base *= .3; }
        else if (flag == 3.) { glow = uTeam * 2.6; base = uTeam * .3; }
        else if (flag == 5.) { skinny = 1.; base = vCol.rgb; }
        else if (flag == 6.) base = vCol.rgb;
        base *= mix(vec3(.45, .4, .42), vec3(1.), ao); glow *= mix(.7, 1., ao);
        #ifdef VIEW
          { float nv = abs(normalize(vNormal).z); glow = pow(max(glow, vec3(0.)) / 3.2, vec3(1.7)) * (.35 + 1.5 * pow(1. - nv, 1.5) + .55 * pow(nv, 8.)) * (1. + uHeat * 1.5); }
        #endif
        diffuseColor.rgb = mix(base, uFlash.rgb, uFlash.a * .6); glow += uFlash.rgb * uFlash.a * .5 + edge * edge * vec3(3.2, 1.6, .5);`)
      .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = clamp(vMat.x + (flag == 5. || flag == 6. ? 0. : dn.z - .5), .06, 1.);')
      .replace('#include <metalnessmap_fragment>', 'float metalnessFactor = vMat.y;')
      .replace('#include <normal_fragment_maps>', /* glsl */`{
        vec3 dp1 = dFdx(vViewPosition), dp2 = dFdy(vViewPosition); vec2 d1 = dFdx(vUvT), d2 = dFdy(vUvT);
        vec3 a1 = cross(dp2, normal), a2 = cross(normal, dp1), tt = a1 * d1.x + a2 * d2.x, bb = a1 * d1.y + a2 * d2.y;
        float inv = inversesqrt(max(max(dot(tt, tt), dot(bb, bb)), 1e-12)); vec2 nn = (dn.xy * 2. - 1.) * (flag == 5. ? .2 : deep);
        normal = normalize(normal * sqrt(max(1. - dot(nn, nn), .1)) - (tt * nn.x + bb * nn.y) * inv); }
        vec3 worldN = normalize((vec4(normal, 0.) * viewMatrix).xyz);`)
      .replace('#include <emissivemap_fragment>', 'totalEmissiveRadiance = glow;')
      .replace('#include <lights_fragment_maps>', /* glsl */`
        #ifdef VIEW
          vec3 pw = uAt;
        #else
          vec3 pw = vW + vec3(0., .15, 0.);
        #endif
        vec3 bakedDir = probeDir(pw), avg = probeAvg(pw);
        vec3 baked = avg * max(1. + 1.15 * dot(bakedDir, worldN), .08) + avg * .3 + .035;
        // light bleeds round soft skin, and a rim keeps fighters readable against the arena
        if (skinny > 0.) baked += avg * vec3(.35, .12, .08) * smoothstep(-.7, .3, dot(bakedDir, worldN));
        float rim = pow(1. - clamp(dot(geometryNormal, geometryViewDir), 0., 1.), 3.); baked += (avg + .05) * rim * .7;
        baked *= mix(.5, 1., ao) * uLit;
        if (flag == 4.) { // hair: two soft bands of light across the strands
          vec3 T = normalize((viewMatrix * vec4(0., 1., 0., 0.)).xyz), Hh = normalize(geometryViewDir + (viewMatrix * vec4(normalize(bakedDir + vec3(0., .6, 0.)), 0.)).xyz); float th = dot(T - geometryNormal * dot(T, geometryNormal), Hh) + (dn.x - .5) * .5;
          baked += avg * (pow(max(1. - abs(th - .12) * 2.6, 0.), 5.) * .8); }
        ${BAKED.replace('* uSpec, 0., 1.)', '* uSpec, .4, 1.)')}`)
      .replace('#include <opaque_fragment>', '#include <opaque_fragment>\ngl_FragColor.rgb = airFog(gl_FragColor.rgb, vW);');
  };
  m.customProgramCacheKey = () => 'actor' + view;
  return m;
}

/** A model standing in the scene: `b.<bone>` are its bones, `mat.u` its colours. */
export class Actor extends THREE.Group {
  constructor(model, opt = {}) {
    super();
    this.model = model; this.mat = opt.mat || actorMaterial(opt);
    this.list = model.bones.map(b => { const o = new THREE.Bone(); o.name = b[0]; return o; });
    this.b = {};
    model.bones.forEach((b, i) => {
      const p = model.bones[b[1]], o = this.list[i];
      o.rest = new THREE.Vector3(b[2] - (p?.[2] || 0), b[3] - (p?.[3] || 0), b[4] - (p?.[4] || 0));
      o.position.copy(o.rest);
      (p ? this.list[b[1]] : this).add(o);
      this.b[b[0]] = o;
    });
    this.skeleton = new THREE.Skeleton(this.list, model.inverse);
    this.meshes = model.lods.map((g, i) => {
      const s = new THREE.SkinnedMesh(g, this.mat);
      s.bindMode = 'attached'; s.bind(this.skeleton, new THREE.Matrix4()); s.frustumCulled = false; s.castShadow = !opt.view; s.receiveShadow = true; s.visible = i === 0;
      this.add(s);
      return s;
    });
    this.scale.setScalar(model.scale);
  }

  lod(i) { this.meshes.forEach((m, k) => { m.visible = k === i; }); }
  /** A named place on the model in world space; it moves with `bone`. */
  point(name, o = new THREE.Vector3(), bone = 'root') { const p = this.model.points[name] || [0, 0, 0], b = this.model.bones.find(x => x[0] === bone); return o.set(p[0] - b[2], p[1] - b[3], p[2] - b[4]).applyMatrix4(this.b[bone].matrixWorld); }
}
