// The last step to the screen: bloom, tone mapping, colour, and what happens to the player's eyes
// (red edges when hurt, a tint from powers, dark when dead).
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';

const Final = {
  uniforms: { tDiffuse: { value: null }, uTime: { value: 0 }, uAspect: { value: 1.78 }, uFade: { value: 1 }, uExp: { value: 1 }, uSat: { value: 1.06 }, uHurt: { value: 0 }, uDead: { value: 0 }, uTint: { value: new THREE.Vector4(0, 0, 0, 0) }, uPx: { value: new THREE.Vector2(1, 1) }, uSharp: { value: .25 } },
  vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }',
  fragmentShader: /* glsl */`
    varying vec2 vUv; uniform sampler2D tDiffuse; uniform float uTime, uAspect, uFade, uExp, uSat, uHurt, uDead, uSharp; uniform vec4 uTint; uniform vec2 uPx;
    float h(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
    vec3 aces(vec3 v){ v = mat3(.59719,.076,.0284,.35458,.90834,.13383,.04823,.01566,.83777) * v; vec3 a = v * (v + .0245786) - .000090537, b = v * (.983729 * v + .4329510) + .238081;
      return clamp(mat3(1.60475,-.10208,-.00327,-.53108,1.10813,-.07276,-.07367,-.00605,1.07602) * (a / b), 0., 1.); }
    vec3 tone(vec2 u){ return aces(texture2D(tDiffuse, u).rgb * uExp * 1.5); }
    void main(){
      vec2 q = (vUv - .5) * vec2(uAspect, 1.);
      vec3 col = tone(vUv);
      if (uSharp > 0.) col = clamp(col + (col * 4. - tone(vUv + vec2(uPx.x, 0.)) - tone(vUv - vec2(uPx.x, 0.)) - tone(vUv + vec2(0., uPx.y)) - tone(vUv - vec2(0., uPx.y))) * uSharp * .25, 0., 1.);
      float l = dot(col, vec3(.2126, .7152, .0722)), e = length(q);
      col = mix(vec3(l), col, uSat * (1. - uDead * .8));
      col *= 1. - .15 * pow(e / 1.02, 2.8);
      col = mix(col, uTint.rgb * (l + .15), uTint.a * smoothstep(.35, 1.05, e));
      col = mix(col, vec3(.45, .015, .01) * (.35 + l), clamp(uHurt, 0., 1.) * smoothstep(.25, 1., e));
      col = mix(col * 12.92, 1.055 * pow(max(col, 0.), vec3(1. / 2.4)) - .055, step(.0031308, col));
      col += (h(gl_FragCoord.xy + fract(uTime) * 61.) - .5) * .012;
      gl_FragColor = vec4(col * uFade, 1.);
    }`,
};

export class Post {
  constructor(renderer, scene, camera) { Object.assign(this, { renderer, scene, camera }); this.uniforms = null; }

  setup(q, w, h, ratio) {
    this.composer?.dispose();
    const rt = new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: q.msaa });
    this.composer = new EffectComposer(this.renderer, rt);
    this.composer.addPass(this.main = new RenderPass(this.scene, this.camera));
    if (this.view) this.addView(...this.view);
    this.bloom = new UnrealBloomPass(new THREE.Vector2(4, 4), .22, .6, 1);
    this.bloom.enabled = q.bloom;
    this.composer.addPass(this.bloom);
    const final = new ShaderPass(Final), old = this.uniforms;
    this.uniforms = final.uniforms;
    if (old) for (const k in old) if (k !== 'tDiffuse') this.uniforms[k].value = old[k].value;
    this.composer.addPass(final);
    this.composer.setPixelRatio(ratio);
    this.composer.setSize(w, h);
    this.uniforms.uAspect.value = w / h;
    this.uniforms.uPx.value.set(1 / (w * ratio), 1 / (h * ratio));
    this.uniforms.uSharp.value = q.sharp;
  }

  /** The player's hands: a second scene drawn over the first with its own lens, never inside a wall. */
  addView(scene, camera) {
    this.view = [scene, camera];
    const p = this.hands = new RenderPass(scene, camera);
    p.clear = false; p.clearDepth = true;
    this.composer.insertPass(p, 1);
  }

  /** Draws another scene in place of the arena (without the hands), or goes back with no arguments. */
  use(scene = this.scene, camera = this.camera) { const p = this.main; p.scene = scene; p.camera = camera; if (this.hands) this.hands.enabled = scene === this.scene; }

  mood(look) { this.uniforms.uExp.value = look.exposure; this.uniforms.uSat.value = look.sat; this.bloom.strength = look.bloom; }
  render() { this.composer.render(); }
}
