import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';

export function createHangarScene(container) {
  const width = container.clientWidth || window.innerWidth;
  const height = container.clientHeight || window.innerHeight;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x030812);
  scene.fog = new THREE.FogExp2(0x030812, 0.024);

  const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 200);
  camera.position.set(5.2, 4.1, 10.2);

  const renderer = new THREE.WebGLRenderer({
    antialias: true,
    powerPreference: 'high-performance',
  });
  renderer.setSize(width, height);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.12;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  container.appendChild(renderer.domElement);

  // 高级 PBR 环境反射贴图（消除塑料感与旧时代扁平光影）
  const pmremGenerator = new THREE.PMREMGenerator(renderer);
  pmremGenerator.compileEquirectangularShader();
  const roomEnv = new RoomEnvironment();
  const envRT = pmremGenerator.fromScene(roomEnv, 0.04);
  scene.environment = envRT.texture;
  scene.environmentIntensity = 0.50;
  roomEnv.dispose();

  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0, 3.1, 0);
  controls.enableDamping = true;
  controls.dampingFactor = 0.055;
  controls.minDistance = 2.4;
  controls.maxDistance = 22;
  controls.maxPolarAngle = Math.PI * 0.51;
  controls.autoRotate = true;
  controls.autoRotateSpeed = 0.55;

  // 辉光后处理
  const composer = new EffectComposer(renderer);
  const renderPass = new RenderPass(scene, camera);
  composer.addPass(renderPass);

  const bloomPass = new UnrealBloomPass(
    new THREE.Vector2(width, height),
    0.55,
    0.45,
    0.96
  );
  composer.addPass(bloomPass);

  // 机库三点式电影级布光
  const hemiLight = new THREE.HemisphereLight(0xa5d8ff, 0x0a1628, 0.55);
  scene.add(hemiLight);

  const keyLight = new THREE.DirectionalLight(0xf0f7ff, 1.65);
  keyLight.position.set(6, 13, 8);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(2048, 2048);
  keyLight.shadow.bias = -0.0005;
  keyLight.shadow.camera.near = 1;
  keyLight.shadow.camera.far = 35;
  const d = 8;
  keyLight.shadow.camera.left = -d;
  keyLight.shadow.camera.right = d;
  keyLight.shadow.camera.top = d;
  keyLight.shadow.camera.bottom = -d;
  scene.add(keyLight);

  const rimLight = new THREE.DirectionalLight(0x00f0ff, 2.6);
  rimLight.position.set(-7, 8, -8);
  scene.add(rimLight);

  const underLight = new THREE.PointLight(0x0ea5e9, 2.2, 16);
  underLight.position.set(0, 0.4, 3.2);
  scene.add(underLight);

  const backGlowLight = new THREE.PointLight(0x00f0ff, 3.2, 16);
  backGlowLight.position.set(0, 4.4, -3.4);
  scene.add(backGlowLight);

  // ==================== 科幻整备机库地台与龙门架 ====================
  const hangarGroup = new THREE.Group();
  scene.add(hangarGroup);

  const floorGeo = new THREE.CircleGeometry(30, 72);
  const floorMat = new THREE.MeshStandardMaterial({
    color: 0x050b16,
    metalness: 0.9,
    roughness: 0.24,
  });
  const floor = new THREE.Mesh(floorGeo, floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  hangarGroup.add(floor);

  const gridHelper = new THREE.GridHelper(36, 48, 0x00f0ff, 0x0a2540);
  gridHelper.position.y = 0.008;
  gridHelper.material.transparent = true;
  gridHelper.material.opacity = 0.28;
  hangarGroup.add(gridHelper);

  // 中心八边形整备升降台
  const platformMat = new THREE.MeshStandardMaterial({
    color: 0x0f1a2e,
    metalness: 0.85,
    roughness: 0.3,
  });
  const platform = new THREE.Mesh(new THREE.CylinderGeometry(2.3, 2.55, 0.14, 8), platformMat);
  platform.position.y = 0.07;
  platform.receiveShadow = true;
  hangarGroup.add(platform);

  // 旋转全息光环
  const ringMatCyan = new THREE.MeshBasicMaterial({
    color: 0x00f0ff,
    transparent: true,
    opacity: 0.8,
    side: THREE.DoubleSide,
  });
  const ringMatDim = new THREE.MeshBasicMaterial({
    color: 0x0ea5e9,
    transparent: true,
    opacity: 0.35,
    side: THREE.DoubleSide,
  });

  const innerRing = new THREE.Mesh(new THREE.RingGeometry(2.48, 2.54, 64), ringMatCyan);
  innerRing.rotation.x = -Math.PI / 2;
  innerRing.position.y = 0.025;
  hangarGroup.add(innerRing);

  const dashedRing = new THREE.Mesh(new THREE.RingGeometry(3.2, 3.32, 48, 1, 0, Math.PI * 1.35), ringMatCyan);
  dashedRing.rotation.x = -Math.PI / 2;
  dashedRing.position.y = 0.03;
  hangarGroup.add(dashedRing);

  const outerRing = new THREE.Mesh(new THREE.RingGeometry(4.4, 4.46, 72), ringMatDim);
  outerRing.rotation.x = -Math.PI / 2;
  outerRing.position.y = 0.02;
  hangarGroup.add(outerRing);

  // 弹射轨道导引灯带
  const railMat = new THREE.MeshStandardMaterial({ color: 0x162238, metalness: 0.8, roughness: 0.3 });
  const railGlowMat = new THREE.MeshBasicMaterial({ color: 0x00f0ff });
  [-1.2, 1.2].forEach((rx) => {
    const rail = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.06, 18), railMat);
    rail.position.set(rx, 0.03, 5.5);
    hangarGroup.add(rail);

    const railStrip = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.07, 17.5), railGlowMat);
    railStrip.position.set(rx, 0.035, 5.5);
    hangarGroup.add(railStrip);
  });

  // 垂直全息扫描环
  const scanRingGeo = new THREE.TorusGeometry(2.7, 0.014, 8, 72);
  const scanRingMat = new THREE.MeshBasicMaterial({
    color: 0x00f0ff,
    transparent: true,
    opacity: 0.4,
  });
  const scanRing = new THREE.Mesh(scanRingGeo, scanRingMat);
  scanRing.rotation.x = Math.PI / 2;
  scanRing.position.y = 1.2;
  hangarGroup.add(scanRing);

  // 后方 MS 整备龙门架（Gantry）
  const gantryMat = new THREE.MeshStandardMaterial({ color: 0x0c1628, metalness: 0.85, roughness: 0.35 });
  [-3.8, 3.8].forEach((gx) => {
    const col = new THREE.Mesh(new THREE.BoxGeometry(0.42, 11.5, 0.65), gantryMat);
    col.position.set(gx, 5.75, -5.2);
    hangarGroup.add(col);

    const lightBar = new THREE.Mesh(new THREE.BoxGeometry(0.05, 9.8, 0.06), railGlowMat);
    lightBar.position.set(gx * 0.94, 5.5, -4.85);
    hangarGroup.add(lightBar);

    const arm = new THREE.Mesh(new THREE.BoxGeometry(1.4, 0.28, 0.4), gantryMat);
    arm.position.set(gx * 0.78, 5.2, -4.4);
    arm.rotation.y = gx > 0 ? 0.35 : -0.35;
    hangarGroup.add(arm);
  });
  const topBeam = new THREE.Mesh(new THREE.BoxGeometry(8.4, 0.45, 0.65), gantryMat);
  topBeam.position.set(0, 11.4, -5.2);
  hangarGroup.add(topBeam);

  // 空间粒子微尘
  const particleCount = 400;
  const pPos = new Float32Array(particleCount * 3);
  for (let i = 0; i < particleCount; i++) {
    pPos[i * 3] = (Math.random() - 0.5) * 20;
    pPos[i * 3 + 1] = Math.random() * 11 + 0.2;
    pPos[i * 3 + 2] = (Math.random() - 0.5) * 20;
  }
  const pGeo = new THREE.BufferGeometry();
  pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
  const pMat = new THREE.PointsMaterial({
    color: 0x5eead4,
    size: 0.05,
    transparent: true,
    opacity: 0.6,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const particles = new THREE.Points(pGeo, pMat);
  scene.add(particles);

  function setTheme(theme) {
    if (theme === 'crimson') {
      rimLight.color.setHex(0xff3355);
      backGlowLight.color.setHex(0xff2244);
      underLight.color.setHex(0xff5566);
      ringMatCyan.color.setHex(0xff3355);
      scanRingMat.color.setHex(0xff3355);
      railGlowMat.color.setHex(0xff3355);
      pMat.color.setHex(0xff6688);
    } else if (theme === 'orbital') {
      rimLight.color.setHex(0xf59e0b);
      backGlowLight.color.setHex(0x38bdf8);
      underLight.color.setHex(0xfbbf24);
      ringMatCyan.color.setHex(0xfbbf24);
      scanRingMat.color.setHex(0xfbbf24);
      railGlowMat.color.setHex(0xf59e0b);
      pMat.color.setHex(0xfde68a);
    } else {
      rimLight.color.setHex(0x00f0ff);
      backGlowLight.color.setHex(0x00f0ff);
      underLight.color.setHex(0x0ea5e9);
      ringMatCyan.color.setHex(0x00f0ff);
      scanRingMat.color.setHex(0x00f0ff);
      railGlowMat.color.setHex(0x00f0ff);
      pMat.color.setHex(0x5eead4);
    }
  }

  function update(elapsed) {
    dashedRing.rotation.z = elapsed * 0.35;
    outerRing.rotation.z = -elapsed * 0.18;
    const sweep = (Math.sin(elapsed * 0.9) + 1) * 0.5;
    scanRing.position.y = 0.25 + sweep * 5.6;
    scanRingMat.opacity = 0.12 + Math.sin(sweep * Math.PI) * 0.38;

    particles.rotation.y = elapsed * 0.025;
    controls.update();
  }

  function resize() {
    const w = container.clientWidth || window.innerWidth;
    const h = container.clientHeight || window.innerHeight;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
    composer.setSize(w, h);
  }

  return {
    scene,
    camera,
    renderer,
    composer,
    controls,
    bloomPass,
    setTheme,
    update,
    resize,
  };
}
