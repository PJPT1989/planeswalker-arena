// Draws an arena built by tools/blender/arenas.py: the structure with its light map, the props with
// light in their corners, water, lava, portals, the painted sky, the sun and its shadows.
import * as THREE from 'three';
import { shared, setProbes, PROBE, BUMP, BAKED } from './light.js';
import { LOOK } from './look.js';

export const loadTexture = (() => {
  const cache = new Map(), loader = new THREE.TextureLoader();
  return (url, srgb, repeat = true) => {
    if (!cache.has(url)) cache.set(url, loader.loadAsync(url).then(t => {
      if (srgb) t.colorSpace = THREE.SRGBColorSpace;
      if (repeat) t.wrapS = t.wrapT = THREE.RepeatWrapping;
      t.anisotropy = 8;
      return t;
    }));
    return cache.get(url);
  };
})();

export async function fetchBin(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  let buf = await r.arrayBuffer();
  const b = new Uint8Array(buf, 0, 2);
  if (b[0] === 0x1f && b[1] === 0x8b) buf = await new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  const n = new DataView(buf).getUint32(0, true);
  return { head: JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, n))), buf, base: 4 + n };
}

const MASKED = new Set(['brassplate', 'inlayfloor', 'planks', 'phymetal', 'nightmarble', 'steelplate', 'lava']);

function geometry({ buf, base, head }, g) {
  const geo = new THREE.BufferGeometry(), at = base + g.at, S = 24;
  const ib = c => new THREE.InterleavedBuffer(c, S / c.BYTES_PER_ELEMENT);
  const n = g.verts, u16 = ib(new Uint16Array(buf.slice(at, at + n * S))), raw = u16.array.buffer;
  const i8 = ib(new Int8Array(raw)), i16 = ib(new Int16Array(raw)), u8 = ib(new Uint8Array(raw)), I = (b, k, o, z) => new THREE.InterleavedBufferAttribute(b, k, o, z);
  geo.setAttribute('position', I(u16, 3, 0, true));
  geo.setAttribute('normal', I(i8, 3, 8, true));
  geo.setAttribute('aUv', I(i16, 2, 6, false));
  geo.setAttribute('aCol', I(u8, 4, 16, true));
  geo.setAttribute('aLight', I(u8, 4, 20, true));
  geo.setAttribute('aLm', I(u16, 2, 10, true));
  const W = g.wide ? Uint32Array : Uint16Array;
  geo.setIndex(new THREE.BufferAttribute(new W(buf.slice(base + g.index, base + g.index + g.count * W.BYTES_PER_ELEMENT)), 1));
  return geo;
}

function material(kind, tex, maps, masks, lm, leaf) {
  const m = new THREE.MeshStandardMaterial({ side: leaf ? THREE.DoubleSide : THREE.FrontSide });
  const uniforms = { tA: { value: maps[0] }, tN: { value: maps[1] }, tM: { value: masks }, tL: { value: lm } };
  const def = { [kind === 'struct' ? 'STRUCT' : 'PROP']: 1, ...(masks && { MASKS: 1 }), ...(leaf && { LEAF: 1 }), ...(tex === 'plain' && { PLAIN: 1 }) };
  m.defines = { ...m.defines, ...def };
  m.onBeforeCompile = s => {
    Object.assign(s.uniforms, shared, uniforms);
    s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>
      attribute vec2 aUv, aLm; attribute vec4 aCol, aLight; varying vec2 vUvT, vLm; varying vec4 vCol, vLight; varying vec3 vW, vN;`)
      .replace('#include <begin_vertex>', `#include <begin_vertex>
      vUvT = aUv / 1024.; vLm = aLm; vCol = vec4(pow(aCol.rgb, vec3(2.2)), aCol.a); vLight = vec4(aLight.rgb * aLight.rgb * 4., aLight.a); vW = (modelMatrix * vec4(position, 1.)).xyz; vN = normal;`);
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
      uniform sampler2D tA, tN, tM, tL; varying vec2 vUvT, vLm; varying vec4 vCol, vLight; varying vec3 vW, vN;${PROBE}${BUMP}`)
      .replace('#include <map_fragment>', /* glsl */`
        vec4 ta = texture2D(tA, vUvT);
        #ifdef LEAF
          if (ta.a < .45) discard;
        #endif
        vec3 tn = texture2D(tN, vUvT).rgb; float metal = vCol.a, glowing = 0.;
        diffuseColor.rgb = ta.rgb * vCol.rgb;
        #ifdef STRUCT
          { float big = vnoise(vW.xz * .13 + vW.y * .21) * .6 + vnoise(vW.zx * .41 + vW.y * .5) * .4; diffuseColor.rgb *= mix(.84, 1.13, big); }
        #endif
        #ifdef PLAIN
          diffuseColor.rgb *= 1.55;
        #endif
        #ifdef MASKS
          vec3 mk = texture2D(tM, vUvT).rgb; metal = max(metal, mk.r); glowing = mk.g;
        #endif`)
      .replace('#include <normal_fragment_maps>', /* glsl */`
        vec3 flatN = normalize(vN) * (gl_FrontFacing ? 1. : -1.);
        vec3 worldN = bump(flatN, vUvT, (tn.xy * 2. - 1.), vW);
        normal = normalize((viewMatrix * vec4(worldN, 0.)).xyz);`)
      .replace('#include <roughnessmap_fragment>', /* glsl */`float roughnessFactor = tn.b;
        #ifdef PROP
          if (vLight.a > .01) roughnessFactor = clamp(vLight.a + (tn.b - .6) * .5, .05, 1.);
        #endif`)
      .replace('#include <metalnessmap_fragment>', 'float metalnessFactor = metal;')
      .replace('#include <emissivemap_fragment>', '#ifdef MASKS\n totalEmissiveRadiance = ta.rgb * glowing * 2.2;\n#endif')
      .replace('#include <lights_fragment_maps>', /* glsl */`
        #ifdef STRUCT
          vec3 baked = texture2D(tL, vLm).rgb; baked *= baked * 4.;
        #else
          vec3 baked = vLight.rgb;
        #endif
        vec3 bakedDir = probeDir(vW + flatN * .5);
        baked *= max(.2, 1. + 1.1 * (dot(bakedDir, worldN) - dot(bakedDir, flatN))) * uLit;
        ${BAKED}`)
      .replace('#include <opaque_fragment>', '#include <opaque_fragment>\ngl_FragColor.rgb = airFog(gl_FragColor.rgb, vW);');
  };
  m.customProgramCacheKey = () => 'arena' + Object.keys(def);
  return m;
}

/** Things that shine by themselves: lamps, windows, pipes, neon. */
function glowMaterial() {
  return new THREE.ShaderMaterial({
    uniforms: shared,
    vertexShader: `attribute vec4 aCol; varying vec4 vCol; varying vec3 vW; varying float vF; void main(){ vec4 w = modelMatrix * vec4(position, 1.); vW = w.xyz; vCol = vec4(pow(aCol.rgb, vec3(2.2)), aCol.a * 255. / 8.); vF = dot(normalize(cameraPosition - w.xyz), normal); gl_Position = projectionMatrix * viewMatrix * w; }`,
    fragmentShader: `${PROBE} varying vec4 vCol; varying vec3 vW; varying float vF;
      void main(){ float p = .92 + .08 * sin(uTime * 2.1 + vW.x * .7 + vW.z * .5); float core = pow(clamp(abs(vF), 0., 1.), 1.5);
        vec3 c = vCol.rgb * vCol.a * p; c = mix(c * .75, c + vec3(dot(c, vec3(.33))) * .35, core); gl_FragColor = vec4(airFog(c, vW), 1.); }`,
  });
}

/** Water, lava and other pools: a moving surface over the arena's `pools`. */
function poolMaterial(kind, col, noise) {
  return new THREE.ShaderMaterial({
    uniforms: { ...shared, uCol: { value: new THREE.Color(col) }, tA: { value: noise } }, transparent: kind === 'water',
    vertexShader: 'varying vec3 vW; void main(){ vec4 w = modelMatrix * vec4(position, 1.); vW = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }',
    fragmentShader: `${PROBE} varying vec3 vW; uniform vec3 uCol; uniform sampler2D tA;
      float wave(vec2 p){ return vnoise(p + uTime * vec2(.5, .3)) * .6 + vnoise(p * 2.3 - uTime * vec2(.6, .8)) * .4; }
      void main(){ vec3 V = normalize(cameraPosition - vW);
      ${kind === 'lava' ? `
        vec2 u = vW.xz / 7., d = vec2(vnoise(vW.xz * .4 + uTime * .1), vnoise(vW.zx * .4 - uTime * .12)) * .12;
        vec3 a = texture2D(tA, u + d + vec2(uTime * .008, 0.)).rgb, b = texture2D(tA, u * .6 - d + vec2(0., uTime * .011) + .4).rgb;
        vec3 c = max(a, b * .8); c = pow(c, vec3(1.25)) * uCol * 5.5; gl_FragColor = vec4(airFog(c, vW), 1.);` : `
        vec2 q = vW.xz * 1.1; float e = .08, h = wave(q); vec3 n = normalize(vec3(h - wave(q + vec2(e, 0.)), e * 5., h - wave(q + vec2(0., e))));
        float f = pow(1. - max(dot(n, V), 0.), 4.); vec3 l = probeAvg(vW + vec3(0., .6, 0.));
        vec3 c = uCol * l * 1.6 + (l * 1.4 + uFogCol * .5) * f * .8 + pow(max(n.x * .6 + h - .62, 0.), 2.) * l * 6.;
        gl_FragColor = vec4(airFog(c, vW), mix(.72, .96, f));`} }`,
  });
}

function skyDome(tex, look) {
  const m = new THREE.Mesh(new THREE.SphereGeometry(500, 48, 32), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, uniforms: { tSky: { value: tex }, uK: { value: look.sky ?? 1 } },
    vertexShader: 'varying vec3 vD; void main(){ vD = position; vec4 p = projectionMatrix * mat4(mat3(viewMatrix)) * vec4(position, 1.); gl_Position = p.xyww; }',
    fragmentShader: `varying vec3 vD; uniform sampler2D tSky; uniform float uK;
      void main(){ vec3 d = normalize(vD); vec2 u = vec2(atan(d.x, -d.z) / 6.2831853 + .5, asin(clamp(d.y, -1., 1.)) / 3.14159265 + .5);
        vec3 c = textureLod(tSky, u, 0.).rgb; gl_FragColor = vec4(c * c * 4. * uK, 1.); }`,
  }));
  m.frustumCulled = false; m.renderOrder = -10;
  return m;
}

export async function buildArena(id, renderer, onStep = () => {}) {
  const look = { ...LOOK.all, ...LOOK[id] }, A = 'assets/', root = new THREE.Group();
  const bin = await fetchBin(`${A}arenas/${id}.bin`);
  const { head } = bin;
  onStep(.2);
  const [lm, skyTex] = await Promise.all([loadTexture(`${A}arenas/${id}.webp`, false, false), loadTexture(`${A}sky/${id}.webp`, false, false)]);
  lm.generateMipmaps = false; lm.minFilter = THREE.LinearFilter; lm.flipY = true;
  skyTex.wrapS = THREE.RepeatWrapping; skyTex.generateMipmaps = false; skyTex.minFilter = THREE.LinearFilter;
  onStep(.4);
  setProbes(head.probe, new Uint8Array(bin.buf, bin.base + head.probe.at, head.probe.n.reduce((a, b) => a * b) * 8));
  const [lo, hi] = head.box, groups = [...head.struct.map(g => [g, 'struct']), ...head.props.map(g => [g, 'prop'])];
  let done = 0;
  await Promise.all(groups.map(async ([g, kind]) => {
    let mat;
    if (g.tex === 'glow') mat = glowMaterial();
    else {
      const t = `${A}textures/${g.tex}`, leaf = g.tex === 'leaf';
      const [a, n, k] = await Promise.all([loadTexture(t + (leaf ? '.webp' : '_a.webp'), true), loadTexture(leaf ? `${A}textures/plain_n.webp` : t + '_n.webp', false), MASKED.has(g.tex) ? loadTexture(t + '_m.webp', false) : null]);
      mat = material(kind, g.tex, [a, n], k, lm, leaf);
    }
    const mesh = new THREE.Mesh(geometry(bin, g), mat);
    mesh.position.set(...lo); mesh.scale.set(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]);
    mesh.frustumCulled = false; mesh.updateMatrixWorld(); mesh.matrixAutoUpdate = false;
    mesh.castShadow = g.tex !== 'glow'; mesh.receiveShadow = true;
    if (g.tex === 'leaf') mesh.customDepthMaterial = leafDepth(mat, await loadTexture(`${A}textures/leaf.webp`, true));
    root.add(mesh);
    onStep(.4 + .5 * ++done / groups.length);
  }));
  for (const p of head.points.pool || []) {
    const kind = p[5] ? 'lava' : 'water', mesh = new THREE.Mesh(new THREE.PlaneGeometry(p[2] - p[0], p[3] - p[1]), poolMaterial(kind, look.pool || '#ff7a30', kind === 'lava' ? await loadTexture(`${A}textures/lava_a.webp`, true) : null));
    mesh.rotation.x = -Math.PI / 2; mesh.position.set((p[0] + p[2]) / 2, p[4], (p[1] + p[3]) / 2);
    root.add(mesh);
  }
  const sky = skyDome(skyTex, look);
  root.add(sky);
  // the sun: its light is live, so whatever moves throws a shadow
  const sun = new THREE.DirectionalLight(look.sunCol, look.sun), size = look.shadow ?? 46;
  sun.castShadow = true; sun.shadow.mapSize.set(4096, 4096);
  Object.assign(sun.shadow.camera, { left: -size, right: size, top: size, bottom: -size, near: 10, far: 260 });
  sun.shadow.bias = -.0004; sun.shadow.normalBias = .05; sun.shadow.radius = 2.2;
  root.add(sun, sun.target);
  shared.uFogCol.value.set(look.fogCol).multiplyScalar(look.fogPower ?? 1); shared.uFogK.value = look.fog; shared.uSpec.value = look.spec ?? 1; shared.uLit.value = look.lit ?? 1; shared.uLift.value = new THREE.Color(look.lift || '#000');
  return { id, root, sky, sun, look, head, points: head.points };
}

function leafDepth(mat, tex) {
  const m = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, side: THREE.DoubleSide });
  m.onBeforeCompile = s => {
    s.uniforms.tA = { value: tex };
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec2 aUv; varying vec2 vUvT;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvUvT = aUv / 1024.;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nuniform sampler2D tA; varying vec2 vUvT;').replace('#include <map_fragment>', 'if (texture2D(tA, vUvT).a < .45) discard;');
  };
  return m;
}

/** Reflections: the arena itself, seen once from its middle. */
export function reflect(renderer, scene, at) {
  const rt = new THREE.WebGLCubeRenderTarget(256, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter });
  const cam = new THREE.CubeCamera(.1, 600, rt), gen = new THREE.PMREMGenerator(renderer);
  cam.position.set(...at);
  scene.add(cam);
  scene.environment = null;
  cam.update(renderer, scene);
  scene.remove(cam);
  const env = gen.fromCubemap(rt.texture).texture;
  rt.dispose(); gen.dispose();
  scene.environment = env;
  return env;
}
