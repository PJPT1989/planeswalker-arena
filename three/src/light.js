// The light that was baked in Blender, for everything that moves: a grid of probes over the arena,
// each with an average colour and the direction most of it comes from. Also the bits of shader that
// arenas, fighters and pickups share.
import * as THREE from 'three';

const blank = () => { const t = new THREE.Data3DTexture(new Uint8Array(4).fill(128), 1, 1, 1); t.needsUpdate = true; return t; };
export const shared = {
  uPA: { value: blank() }, uPB: { value: blank() }, uPLo: { value: new THREE.Vector3() }, uPSize: { value: new THREE.Vector3(1, 1, 1) }, uPN: { value: new THREE.Vector3(1, 1, 1) },
  uTime: { value: 0 }, uFogCol: { value: new THREE.Color() }, uFogK: { value: 0 }, uSunVis: { value: 1 }, uSpec: { value: 1 }, uLit: { value: 1 }, uLift: { value: new THREE.Color(0, 0, 0) },
};

export function setProbes({ lo, hi, n }, bytes) {
  shared.uPA.value.dispose(); shared.uPB.value.dispose();
  const count = n[0] * n[1] * n[2], a = new Uint8Array(count * 4), b = new Uint8Array(count * 4);
  for (let i = 0; i < count; i++) for (let k = 0; k < 4; k++) { a[i * 4 + k] = bytes[i * 8 + k]; b[i * 4 + k] = bytes[i * 8 + 4 + k]; }
  for (const [u, d] of [['uPA', a], ['uPB', b]]) {
    const t = new THREE.Data3DTexture(d, n[0], n[1], n[2]);
    t.minFilter = t.magFilter = THREE.LinearFilter; t.unpackAlignment = 1; t.needsUpdate = true;
    shared[u].value = t;
  }
  shared.uPLo.value.set(...lo); shared.uPSize.value.set(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]); shared.uPN.value.set(...n);
}

export const PROBE = /* glsl */`
precision highp sampler3D;
uniform sampler3D uPA, uPB; uniform vec3 uPLo, uPSize, uPN, uFogCol; uniform float uFogK, uTime, uSpec, uLit; uniform vec3 uLift;
vec3 probeAt(vec3 w){ return ((w - uPLo) / uPSize * (uPN - 1.) + .5) / uPN; }
vec3 probeAvg(vec3 w){ vec3 c = texture(uPA, probeAt(w)).rgb; return c * c * 4.; }
vec3 probeDir(vec3 w){ return texture(uPB, probeAt(w)).rgb * 2. - 1.; }
vec3 probe(vec3 w, vec3 n){ vec3 p = w + n * .35; return probeAvg(p) * max(1. + 1.15 * dot(probeDir(p), n), .06); }
vec3 airFog(vec3 c, vec3 w){ float d = distance(w, cameraPosition); return mix(uFogCol, c, exp(-d * uFogK)); }
float h21(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float vnoise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h21(i), h21(i + vec2(1, 0)), f.x), mix(h21(i + vec2(0, 1)), h21(i + vec2(1, 1)), f.x), f.y); }`;

/** Tilts `normal` by a normal map's x, y using how uv and position change across the pixel. */
export const BUMP = /* glsl */`
vec3 bump(vec3 n, vec2 uv, vec2 t, vec3 pos){
  vec3 p1 = dFdx(pos), p2 = dFdy(pos); vec2 u1 = dFdx(uv), u2 = dFdy(uv);
  vec3 a = cross(p2, n), b = cross(n, p1), T = a * u1.x + b * u2.x, B = a * u1.y + b * u2.y;
  float k = inversesqrt(max(max(dot(T, T), dot(B, B)), 1e-12));
  return normalize(n * sqrt(max(1. - dot(t, t), .05)) + (T * t.x + B * t.y) * k);
}`;

/** Replaces the engine's sky light by `baked` (light arriving at the surface) and dims reflections where little light gets. */
export const BAKED = /* glsl */`
#include <lights_fragment_maps>
irradiance = (baked + uLift) * PI;
{ float open = clamp(dot(baked, vec3(.35, .5, .15)) * uSpec, 0., 1.); radiance *= open;
  // a highlight from the direction most of the baked light comes from
  vec3 L = normalize((viewMatrix * vec4(bakedDir, 0.)).xyz + geometryNormal * .001), H = normalize(L + geometryViewDir);
  float a = max(roughnessFactor * roughnessFactor, .02), nh = max(dot(geometryNormal, H), 0.), d = nh * nh * (a * a - 1.) + 1.;
  reflectedLight.indirectSpecular += baked * length(bakedDir) * material.specularColorBlended * min(a * a / (d * d), 24.) * .35 * max(dot(geometryNormal, L), 0.); }`;
