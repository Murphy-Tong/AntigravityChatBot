import * as THREE from 'three';
import { createHangarScene } from './scene.js';
import { createFreedomGundam } from './freedomGundam.js';

// ==================== WEB AUDIO SCI-FI SYNTH ====================
class SciFiAudio {
  constructor() {
    this.enabled = false;
    this.ctx = null;
  }

  toggle() {
    this.enabled = !this.enabled;
    if (this.enabled && !this.ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      this.ctx = new AudioCtx();
    }
    if (this.enabled && this.ctx?.state === 'suspended') {
      this.ctx.resume();
    }
    if (this.enabled) this.playBeep(880, 0.08, 'sine');
    return this.enabled;
  }

  playBeep(freq = 720, duration = 0.07, type = 'triangle') {
    if (!this.enabled || !this.ctx) return;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, this.ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(freq * 1.35, this.ctx.currentTime + duration);
    gain.gain.setValueAtTime(0.06, this.ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + duration);
    osc.connect(gain);
    gain.connect(this.ctx.destination);
    osc.start();
    osc.stop(this.ctx.currentTime + duration);
  }

  playModeShift(isDanger = false) {
    if (!this.enabled || !this.ctx) return;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    osc.type = isDanger ? 'sawtooth' : 'sine';
    osc.frequency.setValueAtTime(isDanger ? 140 : 220, this.ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(isDanger ? 520 : 660, this.ctx.currentTime + 0.32);
    gain.gain.setValueAtTime(0.08, this.ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.36);
    osc.connect(gain);
    gain.connect(this.ctx.destination);
    osc.start();
    osc.stop(this.ctx.currentTime + 0.36);
  }
}

// ==================== INITIALIZATION ====================
const container = document.getElementById('canvas-container');
const hangar = createHangarScene(container);
const freedom = createFreedomGundam();
hangar.scene.add(freedom.root);

const audio = new SciFiAudio();

// Dismiss Boot Overlay
const bootOverlay = document.getElementById('boot-overlay');
setTimeout(() => {
  bootOverlay.classList.add('done');
}, 1350);

// ==================== CAMERA FOCUS PRESETS ====================
const CAMERA_PRESETS = {
  overview: { pos: new THREE.Vector3(5.4, 4.2, 10.6), target: new THREE.Vector3(0, 3.0, 0) },
  head: { pos: new THREE.Vector3(1.1, 4.65, 2.5), target: new THREE.Vector3(0, 4.35, 0.1) },
  core: { pos: new THREE.Vector3(1.8, 3.8, 3.2), target: new THREE.Vector3(0, 3.55, 0.1) },
  wings: { pos: new THREE.Vector3(-4.2, 4.6, -6.2), target: new THREE.Vector3(0, 3.6, -0.6) },
  weapons: { pos: new THREE.Vector3(3.6, 3.2, 4.4), target: new THREE.Vector3(0, 2.9, 0.5) },
};

let camAnim = null;

function focusCamera(presetKey) {
  const preset = CAMERA_PRESETS[presetKey];
  if (!preset) return;
  camAnim = {
    startPos: hangar.camera.position.clone(),
    endPos: preset.pos.clone(),
    startTarget: hangar.controls.target.clone(),
    endTarget: preset.target.clone(),
    t: 0,
  };
}

document.querySelectorAll('.focus-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.focus-btn').forEach((b) => b.classList.remove('active'));
    btn.classList.add('active');
    focusCamera(btn.dataset.focus);
    audio.playBeep(820, 0.06);
  });
});

// ==================== DEPLOYMENT MODE SWITCHING ====================
const combatModeBadge = document.getElementById('combat-mode-badge');
const statusBalaena = document.getElementById('status-balaena');
const statusXiphias = document.getElementById('status-xiphias');
const valReactor = document.getElementById('val-reactor');
const barReactor = document.getElementById('bar-reactor');
const valThruster = document.getElementById('val-thruster');
const barThruster = document.getElementById('bar-thruster');

document.querySelectorAll('.mode-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    const mode = btn.dataset.mode;
    document.querySelectorAll('.mode-btn').forEach((b) => b.classList.remove('active'));
    btn.classList.add('active');

    freedom.setMode(mode);
    audio.playModeShift(mode === 'fullburst');

    if (mode === 'standard') {
      combatModeBadge.textContent = '常规待机';
      combatModeBadge.className = 'val';
      statusBalaena.textContent = '收纳';
      statusBalaena.className = 'w-status';
      statusXiphias.textContent = '收纳';
      statusXiphias.className = 'w-status';
      valReactor.textContent = '8,826 kW';
      barReactor.style.width = '78%';
      valThruster.textContent = '527,000 kg';
      barThruster.style.width = '62%';
    } else if (mode === 'himat') {
      combatModeBadge.textContent = 'Hi-MAT 高机动';
      combatModeBadge.className = 'val cyan';
      statusBalaena.textContent = '待命';
      statusBalaena.className = 'w-status ready';
      statusXiphias.textContent = '收纳';
      statusXiphias.className = 'w-status';
      valReactor.textContent = '10,450 kW';
      barReactor.style.width = '91%';
      valThruster.textContent = '684,000 kg';
      barThruster.style.width = '88%';
    } else if (mode === 'fullburst') {
      combatModeBadge.textContent = '全弹发射';
      combatModeBadge.className = 'val danger';
      statusBalaena.textContent = '已展开';
      statusBalaena.className = 'w-status armed';
      statusXiphias.textContent = '已展开';
      statusXiphias.className = 'w-status armed';
      valReactor.textContent = '12,200 kW [极限]';
      barReactor.style.width = '100%';
      valThruster.textContent = '740,000 kg';
      barThruster.style.width = '100%';
    }
  });
});

// ==================== TOP BAR & VISUAL CONTROLS ====================
const btnAutoRotate = document.getElementById('btn-autorotate');
btnAutoRotate.addEventListener('click', () => {
  hangar.controls.autoRotate = !hangar.controls.autoRotate;
  btnAutoRotate.querySelector('.btn-dot').classList.toggle('active', hangar.controls.autoRotate);
  audio.playBeep(640, 0.05);
});

const btnXray = document.getElementById('btn-xray');
let xrayEnabled = false;
btnXray.addEventListener('click', () => {
  xrayEnabled = !xrayEnabled;
  freedom.setWireframe(xrayEnabled);
  btnXray.querySelector('.btn-dot').classList.toggle('active', xrayEnabled);
  audio.playBeep(960, 0.08, 'square');
});

const btnSound = document.getElementById('btn-sound');
btnSound.addEventListener('click', () => {
  const on = audio.toggle();
  btnSound.querySelector('.btn-dot').classList.toggle('active', on);
});

const hudRoot = document.getElementById('hud-root');
const btnHideHud = document.getElementById('btn-hide-hud');
const btnShowHud = document.getElementById('btn-show-hud');

function toggleHud(forceHidden) {
  const hide = typeof forceHidden === 'boolean' ? forceHidden : !hudRoot.classList.contains('hidden-hud');
  hudRoot.classList.toggle('hidden-hud', hide);
  btnShowHud.classList.toggle('hidden', !hide);
}

btnHideHud.addEventListener('click', () => toggleHud(true));
btnShowHud.addEventListener('click', () => toggleHud(false));
window.addEventListener('keydown', (e) => {
  if (e.key.toLowerCase() === 'h') toggleHud();
});

const sliderBloom = document.getElementById('slider-bloom');
const bloomVal = document.getElementById('bloom-val');
sliderBloom.addEventListener('input', (e) => {
  const v = parseFloat(e.target.value);
  hangar.bloomPass.strength = v;
  bloomVal.textContent = v.toFixed(2);
});

document.querySelectorAll('.theme-chip').forEach((chip) => {
  chip.addEventListener('click', () => {
    document.querySelectorAll('.theme-chip').forEach((c) => c.classList.remove('active'));
    chip.classList.add('active');
    hangar.setTheme(chip.dataset.theme);
    audio.playBeep(760, 0.06);
  });
});

// ==================== WAVEFORM CANVAS ====================
const waveCanvas = document.getElementById('waveform-canvas');
const waveCtx = waveCanvas.getContext('2d');

function drawWaveform(elapsed, energyFactor) {
  const w = waveCanvas.width;
  const h = waveCanvas.height;
  waveCtx.clearRect(0, 0, w, h);

  // Grid line
  waveCtx.strokeStyle = 'rgba(0, 240, 255, 0.14)';
  waveCtx.lineWidth = 1;
  waveCtx.beginPath();
  waveCtx.moveTo(0, h / 2);
  waveCtx.lineTo(w, h / 2);
  waveCtx.stroke();

  // Harmonic wave
  waveCtx.strokeStyle = energyFactor > 0.5 ? '#ff3355' : '#00f0ff';
  waveCtx.lineWidth = 1.8;
  waveCtx.beginPath();
  for (let x = 0; x < w; x += 2) {
    const nx = x / w;
    const amp = (8 + energyFactor * 14) * Math.sin(nx * Math.PI);
    const y =
      h / 2 +
      Math.sin(nx * 18 + elapsed * 7) * amp * 0.65 +
      Math.cos(nx * 31 - elapsed * 11) * amp * 0.35;
    if (x === 0) waveCtx.moveTo(x, y);
    else waveCtx.lineTo(x, y);
  }
  waveCtx.stroke();
}

// ==================== MAIN RENDER LOOP ====================
const clock = new THREE.Clock();
const telAzm = document.getElementById('tel-azm');
const telElv = document.getElementById('tel-elv');
const telDst = document.getElementById('tel-dst');
const telFps = document.getElementById('tel-fps');
const valWings = document.getElementById('val-wings');
const barWings = document.getElementById('bar-wings');

let frameCount = 0;
let lastFpsTime = performance.now();

function animate() {
  requestAnimationFrame(animate);

  const dt = Math.min(clock.getDelta(), 0.05);
  const elapsed = clock.elapsedTime;

  // Smooth Camera Preset Tweening
  if (camAnim) {
    camAnim.t += dt * 2.1;
    const ease = 1 - Math.pow(1 - Math.min(camAnim.t, 1), 3);
    hangar.camera.position.lerpVectors(camAnim.startPos, camAnim.endPos, ease);
    hangar.controls.target.lerpVectors(camAnim.startTarget, camAnim.endTarget, ease);
    if (camAnim.t >= 1) camAnim = null;
  }

  const state = freedom.update(elapsed, dt);
  hangar.update(elapsed);

  // Update Telemetry HUD
  const wingPct = Math.round(18 + state.wingProgress * 82);
  valWings.textContent = `${wingPct}%`;
  barWings.style.width = `${wingPct}%`;

  const offset = hangar.camera.position.clone().sub(hangar.controls.target);
  const dist = offset.length();
  const azm = ((Math.atan2(offset.x, offset.z) * 180) / Math.PI + 360) % 360;
  const elv = (Math.asin(THREE.MathUtils.clamp(offset.y / dist, -1, 1)) * 180) / Math.PI;

  telAzm.textContent = `${azm.toFixed(1).padStart(5, '0')}°`;
  telElv.textContent = `${elv.toFixed(1)}°`;
  telDst.textContent = `${dist.toFixed(1)}m`;

  frameCount++;
  const now = performance.now();
  if (now - lastFpsTime >= 500) {
    const fps = Math.round((frameCount * 1000) / (now - lastFpsTime));
    telFps.textContent = fps;
    frameCount = 0;
    lastFpsTime = now;
  }

  drawWaveform(elapsed, state.burstProgress);
  hangar.composer.render();
}

window.addEventListener('resize', () => hangar.resize());
animate();
