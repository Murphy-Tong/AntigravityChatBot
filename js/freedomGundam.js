import * as THREE from 'three';

/**
 * Helper to create a beveled extruded 2D shape centered along Z.
 */
function extrudeShape(points, depth, bevel = 0.02, bevelSegments = 2) {
  const shape = new THREE.Shape();
  shape.moveTo(points[0][0], points[0][1]);
  for (let i = 1; i < points.length; i++) {
    shape.lineTo(points[i][0], points[i][1]);
  }
  shape.closePath();

  const geo = new THREE.ExtrudeGeometry(shape, {
    depth,
    bevelEnabled: bevel > 0,
    bevelThickness: bevel,
    bevelSize: bevel,
    bevelSegments,
  });
  geo.translate(0, 0, -depth / 2);
  geo.computeVertexNormals();
  return geo;
}

/**
 * Helper to create a vernier thruster bell via LatheGeometry.
 */
function createVernierGeo(radiusTop = 0.06, radiusBot = 0.12, height = 0.18) {
  const pts = [
    new THREE.Vector2(radiusTop * 0.6, height),
    new THREE.Vector2(radiusTop, height * 0.75),
    new THREE.Vector2(radiusBot * 0.85, height * 0.25),
    new THREE.Vector2(radiusBot, 0),
    new THREE.Vector2(radiusBot * 0.78, 0),
    new THREE.Vector2(radiusTop * 0.5, height * 0.6),
  ];
  return new THREE.LatheGeometry(pts, 16);
}

export function createFreedomGundam() {
  const root = new THREE.Group();

  // PBR Materials
  const mats = {
    white: new THREE.MeshPhysicalMaterial({
      color: 0xdbe4f0,
      roughness: 0.30,
      metalness: 0.16,
      clearcoat: 0.25,
      clearcoatRoughness: 0.28,
    }),
    lightGrey: new THREE.MeshStandardMaterial({
      color: 0xcbd5e1,
      roughness: 0.32,
      metalness: 0.22,
    }),
    navy: new THREE.MeshPhysicalMaterial({
      color: 0x111f3d,
      roughness: 0.28,
      metalness: 0.28,
      clearcoat: 0.3,
    }),
    blue: new THREE.MeshPhysicalMaterial({
      color: 0x1d4ed8,
      roughness: 0.24,
      metalness: 0.32,
      clearcoat: 0.4,
    }),
    red: new THREE.MeshPhysicalMaterial({
      color: 0xdc2626,
      roughness: 0.26,
      metalness: 0.22,
      clearcoat: 0.35,
    }),
    gold: new THREE.MeshStandardMaterial({
      color: 0xfbbf24,
      roughness: 0.2,
      metalness: 0.82,
    }),
    frame: new THREE.MeshStandardMaterial({
      color: 0x1e293b,
      roughness: 0.42,
      metalness: 0.85,
    }),
    glowGreen: new THREE.MeshStandardMaterial({
      color: 0x22ff99,
      emissive: 0x22ff99,
      emissiveIntensity: 2.8,
      roughness: 0.1,
    }),
    glowCyan: new THREE.MeshStandardMaterial({
      color: 0x00f0ff,
      emissive: 0x00f0ff,
      emissiveIntensity: 2.4,
      roughness: 0.1,
    }),
    glowBeam: new THREE.MeshStandardMaterial({
      color: 0x38bdf8,
      emissive: 0x00f0ff,
      emissiveIntensity: 0.6,
      transparent: true,
      opacity: 0.88,
    }),
  };

  const armorMeshes = [];
  function makeMesh(geo, mat, castShadow = true) {
    const m = new THREE.Mesh(geo, mat);
    m.castShadow = castShadow;
    m.receiveShadow = true;
    armorMeshes.push(m);
    return m;
  }

  // ==================== PELVIS & SKIRT ARMOR ====================
  const bodyPivot = new THREE.Group();
  bodyPivot.position.y = 2.82;
  root.add(bodyPivot);

  const pelvis = new THREE.Group();
  bodyPivot.add(pelvis);

  // Inner hip frame
  const hipFrame = makeMesh(new THREE.CylinderGeometry(0.14, 0.14, 0.82, 12), mats.frame);
  hipFrame.rotation.z = Math.PI / 2;
  hipFrame.position.y = -0.14;
  pelvis.add(hipFrame);

  // Sculpted center crotch armor
  const crotchGeo = extrudeShape(
    [
      [-0.14, 0.24],
      [0.14, 0.24],
      [0.18, 0.02],
      [0.1, -0.3],
      [-0.1, -0.3],
      [-0.18, 0.02],
    ],
    0.58,
    0.025
  );
  const crotchNavy = makeMesh(crotchGeo, mats.navy);
  crotchNavy.position.set(0, -0.02, 0.02);
  pelvis.add(crotchNavy);

  const crotchRedGeo = extrudeShape(
    [
      [-0.08, 0.2],
      [0.08, 0.2],
      [0.06, -0.05],
      [0, -0.12],
      [-0.06, -0.05],
    ],
    0.08,
    0.012
  );
  const crotchRed = makeMesh(crotchRedGeo, mats.red);
  crotchRed.position.set(0, 0.06, 0.34);
  pelvis.add(crotchRed);

  // Tapered Front & Rear Skirts
  const frontSkirtGeo = extrudeShape(
    [
      [-0.15, 0.22],
      [0.15, 0.22],
      [0.2, -0.22],
      [-0.18, -0.26],
    ],
    0.07,
    0.015
  );
  [-1, 1].forEach((side) => {
    const fSkirt = makeMesh(frontSkirtGeo, mats.white);
    fSkirt.position.set(side * 0.26, -0.06, 0.32);
    fSkirt.rotation.x = -0.18;
    fSkirt.rotation.y = side * 0.14;
    if (side === -1) fSkirt.scale.x = -1;
    pelvis.add(fSkirt);

    const rSkirt = makeMesh(frontSkirtGeo, mats.white);
    rSkirt.position.set(side * 0.26, -0.08, -0.32);
    rSkirt.rotation.x = 0.2;
    rSkirt.rotation.y = side * -0.14;
    if (side === -1) rSkirt.scale.x = -1;
    pelvis.add(rSkirt);
  });

  // ==================== MMI-M15 XIPHIAS RAILGUNS ====================
  const railguns = { left: null, right: null };
  const railBodyGeo = extrudeShape(
    [
      [-0.65, 0.11],
      [0.55, 0.11],
      [0.72, 0.04],
      [0.72, -0.08],
      [-0.55, -0.11],
      [-0.68, -0.04],
    ],
    0.14,
    0.015
  );
  [-1, 1].forEach((side) => {
    const rgPivot = new THREE.Group();
    rgPivot.position.set(side * 0.56, -0.02, 0);
    pelvis.add(rgPivot);

    const rgBody = makeMesh(railBodyGeo, mats.white);
    rgBody.rotation.y = Math.PI / 2;
    rgBody.position.set(side * 0.06, -0.04, 0.08);
    rgPivot.add(rgBody);

    const rgBarrel = makeMesh(new THREE.BoxGeometry(0.1, 0.12, 0.72), mats.navy);
    rgBarrel.position.set(side * 0.06, -0.04, 0.82);
    rgPivot.add(rgBarrel);

    const rgStripe = makeMesh(new THREE.BoxGeometry(0.16, 0.04, 0.85), mats.red);
    rgStripe.position.set(side * 0.06, -0.04, 0.12);
    rgPivot.add(rgStripe);

    const rgMuzzle = makeMesh(new THREE.CylinderGeometry(0.035, 0.045, 0.1, 10), mats.glowCyan, false);
    rgMuzzle.rotation.x = Math.PI / 2;
    rgMuzzle.position.set(side * 0.06, -0.04, 1.2);
    rgPivot.add(rgMuzzle);

    // 磁轨炮光束蓄能束（全弹发射时激活）
    const rgBeam = makeMesh(new THREE.CylinderGeometry(0.02, 0.055, 6.5, 12), mats.glowBeam, false);
    rgBeam.rotation.x = Math.PI / 2;
    rgBeam.position.set(side * 0.06, -0.04, 4.5);
    rgBeam.scale.set(0.01, 1, 0.01);
    rgPivot.add(rgBeam);
    rgPivot.userData.beam = rgBeam;

    // MA-M01 Lacerta Beam Saber Hilt
    const saber = makeMesh(new THREE.CylinderGeometry(0.03, 0.034, 0.44, 12), mats.white);
    saber.rotation.x = Math.PI / 2;
    saber.position.set(side * 0.1, 0.11, 0.16);
    rgPivot.add(saber);

    if (side === -1) railguns.left = rgPivot;
    else railguns.right = rgPivot;
  });

  // ==================== SCULPTED LEGS ====================
  const thighGeo = extrudeShape(
    [
      [-0.17, 0.44],
      [0.17, 0.44],
      [0.14, -0.44],
      [-0.14, -0.44],
    ],
    0.36,
    0.03
  );
  const shinGeo = extrudeShape(
    [
      [-0.15, 0.52],
      [0.15, 0.52],
      [0.21, -0.42],
      [0.14, -0.56],
      [-0.14, -0.56],
      [-0.21, -0.42],
    ],
    0.42,
    0.025
  );
  const kneeFinGeo = extrudeShape(
    [
      [-0.08, 0.24],
      [0.08, 0.24],
      [0.11, 0.02],
      [0.06, -0.22],
      [-0.06, -0.22],
      [-0.11, 0.02],
    ],
    0.16,
    0.015
  );
  const footGeo = extrudeShape(
    [
      [-0.14, 0.12],
      [0.14, 0.12],
      [0.17, -0.08],
      [-0.17, -0.08],
    ],
    0.58,
    0.02
  );
  const vernierGeo = createVernierGeo(0.055, 0.1, 0.16);

  function buildLeg(side) {
    const leg = new THREE.Group();
    leg.position.set(side * 0.34, -0.18, 0);
    pelvis.add(leg);

    const hipBall = makeMesh(new THREE.SphereGeometry(0.15, 14, 14), mats.frame);
    leg.add(hipBall);

    const thigh = makeMesh(thighGeo, mats.white);
    thigh.position.set(0, -0.48, 0);
    leg.add(thigh);

    // Knee mechanical joint + armor fin
    const kneeJoint = makeMesh(new THREE.CylinderGeometry(0.12, 0.12, 0.28, 12), mats.frame);
    kneeJoint.rotation.z = Math.PI / 2;
    kneeJoint.position.set(0, -0.96, 0);
    leg.add(kneeJoint);

    const kneeArmor = makeMesh(kneeFinGeo, mats.white);
    kneeArmor.position.set(0, -0.96, 0.22);
    kneeArmor.rotation.x = -0.18;
    leg.add(kneeArmor);

    const kneeTop = makeMesh(new THREE.BoxGeometry(0.13, 0.18, 0.12), mats.navy);
    kneeTop.position.set(0, -0.82, 0.24);
    leg.add(kneeTop);

    // Lower Leg
    const shin = makeMesh(shinGeo, mats.white);
    shin.position.set(0, -1.52, -0.02);
    leg.add(shin);

    // Side ankle armor & calf thruster pod
    const ankleGuard = makeMesh(new THREE.BoxGeometry(0.42, 0.22, 0.32), mats.white);
    ankleGuard.position.set(0, -2.06, 0.02);
    leg.add(ankleGuard);

    const calfPod = makeMesh(new THREE.BoxGeometry(0.28, 0.56, 0.24), mats.navy);
    calfPod.position.set(0, -1.42, -0.28);
    calfPod.rotation.x = 0.24;
    leg.add(calfPod);

    const calfVernier = makeMesh(vernierGeo, mats.frame);
    calfVernier.position.set(0, -1.75, -0.35);
    calfVernier.rotation.x = 0.38;
    leg.add(calfVernier);

    const calfFlame = makeMesh(new THREE.ConeGeometry(0.06, 0.22, 12), mats.glowCyan, false);
    calfFlame.position.set(0, -1.86, -0.41);
    calfFlame.rotation.x = -Math.PI + 0.38;
    leg.add(calfFlame);

    // Sharp Gundam Foot
    const footMain = makeMesh(footGeo, mats.navy);
    footMain.position.set(0, -2.32, 0.1);
    leg.add(footMain);

    const footToe = makeMesh(new THREE.BoxGeometry(0.26, 0.14, 0.36), mats.navy);
    footToe.position.set(0, -2.3, 0.34);
    footToe.rotation.x = 0.16;
    leg.add(footToe);

    const footSole = makeMesh(new THREE.BoxGeometry(0.32, 0.06, 0.68), mats.red);
    footSole.position.set(0, -2.42, 0.12);
    leg.add(footSole);

    leg.rotation.z = side * 0.06;
    return leg;
  }

  buildLeg(-1);
  buildLeg(1);

  // ==================== SCULPTED TORSO & CHEST ====================
  const torso = new THREE.Group();
  torso.position.y = 0.24;
  bodyPivot.add(torso);

  // Tapered Red Abdomen
  const abdomenGeo = extrudeShape(
    [
      [-0.36, 0.24],
      [0.36, 0.24],
      [0.28, -0.2],
      [-0.28, -0.2],
    ],
    0.46,
    0.02
  );
  const abdomen = makeMesh(abdomenGeo, mats.red);
  abdomen.position.y = 0.14;
  torso.add(abdomen);

  // Angled Navy Chest
  const chestGeo = extrudeShape(
    [
      [-0.56, 0.34],
      [0.56, 0.34],
      [0.48, -0.28],
      [-0.48, -0.28],
    ],
    0.68,
    0.03
  );
  const chestMain = makeMesh(chestGeo, mats.navy);
  chestMain.position.y = 0.66;
  torso.add(chestMain);

  // Upper White Collar Armor
  const collarGeo = extrudeShape(
    [
      [-0.58, 0.12],
      [0.58, 0.12],
      [0.52, -0.1],
      [-0.52, -0.1],
    ],
    0.62,
    0.02
  );
  const collar = makeMesh(collarGeo, mats.white);
  collar.position.set(0, 0.96, -0.02);
  torso.add(collar);

  // Sculpted Center Cockpit Hatch
  const cockpitGeo = extrudeShape(
    [
      [-0.14, 0.3],
      [0.14, 0.3],
      [0.16, -0.05],
      [0.1, -0.28],
      [-0.1, -0.28],
      [-0.16, -0.05],
    ],
    0.16,
    0.018
  );
  const cockpitHatch = makeMesh(cockpitGeo, mats.blue);
  cockpitHatch.position.set(0, 0.66, 0.34);
  cockpitHatch.rotation.x = -0.1;
  torso.add(cockpitHatch);

  const cockpitCrest = makeMesh(new THREE.BoxGeometry(0.14, 0.22, 0.1), mats.red);
  cockpitCrest.position.set(0, 0.82, 0.39);
  torso.add(cockpitCrest);

  // Yellow Chest Intake Vents + Glowing Reactor Slits
  [-1, 1].forEach((side) => {
    const ventGroup = new THREE.Group();
    ventGroup.position.set(side * 0.35, 0.68, 0.34);
    ventGroup.rotation.y = side * -0.16;
    ventGroup.rotation.x = -0.08;
    torso.add(ventGroup);

    const ventFrame = makeMesh(new THREE.BoxGeometry(0.26, 0.2, 0.1), mats.gold);
    ventGroup.add(ventFrame);

    const slit1 = makeMesh(new THREE.BoxGeometry(0.2, 0.035, 0.11), mats.glowCyan, false);
    slit1.position.y = 0.035;
    ventGroup.add(slit1);

    const slit2 = makeMesh(new THREE.BoxGeometry(0.2, 0.035, 0.11), mats.glowCyan, false);
    slit2.position.y = -0.035;
    ventGroup.add(slit2);
  });

  // ==================== SCULPTED HEAD & DOUBLE V-FIN ====================
  const head = new THREE.Group();
  head.position.set(0, 1.18, 0.02);
  torso.add(head);

  const neck = makeMesh(new THREE.CylinderGeometry(0.12, 0.15, 0.2, 12), mats.frame);
  neck.position.y = -0.04;
  head.add(neck);

  // Helmet side profile extruded for sleek Gundam dome
  const helmetGeo = extrudeShape(
    [
      [-0.2, 0.22],
      [0.18, 0.24],
      [0.24, 0.08],
      [0.2, -0.16],
      [-0.18, -0.18],
      [-0.24, 0.05],
    ],
    0.42,
    0.03
  );
  const helmet = makeMesh(helmetGeo, mats.white);
  helmet.rotation.y = Math.PI / 2;
  helmet.position.y = 0.18;
  head.add(helmet);

  // Face Mask & Cheek Guards
  const faceMaskGeo = extrudeShape(
    [
      [-0.12, 0.1],
      [0.12, 0.1],
      [0.08, -0.12],
      [-0.08, -0.12],
    ],
    0.16,
    0.01
  );
  const faceMask = makeMesh(faceMaskGeo, mats.white);
  faceMask.position.set(0, 0.08, 0.18);
  head.add(faceMask);

  const chinRed = makeMesh(new THREE.BoxGeometry(0.08, 0.07, 0.08), mats.red);
  chinRed.position.set(0, -0.02, 0.24);
  head.add(chinRed);

  // Head Crest + Forehead Main Camera
  const crest = makeMesh(new THREE.BoxGeometry(0.11, 0.18, 0.5), mats.white);
  crest.position.set(0, 0.39, -0.01);
  head.add(crest);

  const foreheadCam = makeMesh(new THREE.BoxGeometry(0.08, 0.07, 0.06), mats.glowGreen, false);
  foreheadCam.position.set(0, 0.4, 0.24);
  head.add(foreheadCam);

  // Visor & Twin Glowing Eyes
  const visor = makeMesh(new THREE.BoxGeometry(0.3, 0.08, 0.06), mats.frame);
  visor.position.set(0, 0.18, 0.22);
  head.add(visor);

  [-1, 1].forEach((side) => {
    const eye = makeMesh(new THREE.BoxGeometry(0.1, 0.042, 0.04), mats.glowGreen, false);
    eye.position.set(side * 0.08, 0.18, 0.24);
    eye.rotation.z = side * 0.14;
    head.add(eye);
  });

  // Sharp Tapered Double V-Fin
  const vFinCenter = makeMesh(new THREE.BoxGeometry(0.1, 0.1, 0.09), mats.red);
  vFinCenter.position.set(0, 0.3, 0.27);
  head.add(vFinCenter);

  const mainFinGeo = extrudeShape(
    [
      [0, -0.025],
      [0.64, 0.04],
      [0.68, 0.0],
      [0, -0.055],
    ],
    0.025,
    0.005
  );
  const subFinGeo = extrudeShape(
    [
      [0, -0.02],
      [0.42, 0.03],
      [0.45, 0.0],
      [0, -0.04],
    ],
    0.02,
    0.004
  );
  [-1, 1].forEach((side) => {
    const mainFin = makeMesh(mainFinGeo, mats.gold);
    mainFin.position.set(0, 0.32, 0.28);
    mainFin.rotation.z = side * 0.42;
    mainFin.rotation.y = side * -0.18;
    if (side === -1) mainFin.scale.x = -1;
    head.add(mainFin);

    const subFin = makeMesh(subFinGeo, mats.white);
    subFin.position.set(0, 0.35, 0.26);
    subFin.rotation.z = side * 0.68;
    if (side === -1) subFin.scale.x = -1;
    head.add(subFin);
  });

  // ==================== SCULPTED ARMS, RIFLE & SHIELD ====================
  const rightArm = new THREE.Group();
  rightArm.position.set(-0.72, 0.86, 0);
  torso.add(rightArm);

  const leftArm = new THREE.Group();
  leftArm.position.set(0.72, 0.86, 0);
  torso.add(leftArm);

  const pauldronGeo = extrudeShape(
    [
      [-0.24, 0.22],
      [0.24, 0.22],
      [0.34, -0.06],
      [0.26, -0.22],
      [-0.24, -0.18],
    ],
    0.48,
    0.025
  );

  function buildArm(armGroup, side) {
    const shoulderBall = makeMesh(new THREE.SphereGeometry(0.14, 12, 12), mats.frame);
    armGroup.add(shoulderBall);

    const pauldron = makeMesh(pauldronGeo, mats.white);
    pauldron.position.set(side * 0.14, 0.12, 0);
    pauldron.rotation.z = side * -0.16;
    if (side === -1) pauldron.scale.x = -1;
    armGroup.add(pauldron);

    const pauldronCap = makeMesh(new THREE.BoxGeometry(0.52, 0.1, 0.54), mats.navy);
    pauldronCap.position.set(side * 0.16, 0.28, 0);
    pauldronCap.rotation.z = side * -0.16;
    armGroup.add(pauldronCap);

    const upperArm = makeMesh(new THREE.CylinderGeometry(0.13, 0.12, 0.56, 8), mats.white);
    upperArm.position.set(side * 0.12, -0.32, 0);
    armGroup.add(upperArm);

    const elbow = makeMesh(new THREE.CylinderGeometry(0.1, 0.1, 0.24, 12), mats.frame);
    elbow.rotation.z = Math.PI / 2;
    elbow.position.set(side * 0.12, -0.64, 0);
    armGroup.add(elbow);

    const forearmPivot = new THREE.Group();
    forearmPivot.position.set(side * 0.12, -0.66, 0);
    armGroup.add(forearmPivot);

    const forearm = makeMesh(new THREE.BoxGeometry(0.28, 0.6, 0.3), mats.white);
    forearm.position.set(0, -0.34, 0);
    forearmPivot.add(forearm);

    const cuff = makeMesh(new THREE.BoxGeometry(0.31, 0.12, 0.33), mats.lightGrey);
    cuff.position.set(0, -0.58, 0);
    forearmPivot.add(cuff);

    const hand = makeMesh(new THREE.BoxGeometry(0.16, 0.18, 0.18), mats.frame);
    hand.position.set(0, -0.7, 0);
    forearmPivot.add(hand);

    return { armGroup, forearmPivot, hand };
  }

  const rArmParts = buildArm(rightArm, -1);
  rightArm.rotation.z = -0.12;
  rArmParts.forearmPivot.rotation.x = -0.55;

  // MA-M20 "Lupus" Beam Rifle
  const rifleGroup = new THREE.Group();
  rifleGroup.position.set(0, -0.74, 0.16);
  rifleGroup.rotation.x = Math.PI / 2 + 0.35;
  rArmParts.forearmPivot.add(rifleGroup);

  const rifleGeo = extrudeShape(
    [
      [-0.45, 0.1],
      [0.65, 0.1],
      [0.75, 0.02],
      [0.65, -0.12],
      [-0.35, -0.12],
    ],
    0.12,
    0.012
  );
  const rifleBody = makeMesh(rifleGeo, mats.navy);
  rifleBody.rotation.y = Math.PI / 2;
  rifleBody.position.z = 0.48;
  rifleGroup.add(rifleBody);

  const rifleBarrel = makeMesh(new THREE.BoxGeometry(0.08, 0.14, 0.85), mats.white);
  rifleBarrel.position.set(0, 0.03, 1.15);
  rifleGroup.add(rifleBarrel);

  const rifleScope = makeMesh(new THREE.BoxGeometry(0.07, 0.11, 0.24), mats.glowCyan, false);
  rifleScope.position.set(0, 0.16, 0.36);
  rifleGroup.add(rifleScope);

  const rifleMuzzle = makeMesh(new THREE.CylinderGeometry(0.045, 0.045, 0.14, 12), mats.glowBeam, false);
  rifleMuzzle.rotation.x = Math.PI / 2;
  rifleMuzzle.position.set(0, 0.03, 1.6);
  rifleGroup.add(rifleMuzzle);

  const rifleBeam = makeMesh(new THREE.CylinderGeometry(0.025, 0.065, 7.2, 12), mats.glowBeam, false);
  rifleBeam.rotation.x = Math.PI / 2;
  rifleBeam.position.set(0, 0.03, 5.25);
  rifleBeam.scale.set(0.01, 1, 0.01);
  rifleGroup.add(rifleBeam);

  // Left Arm & Kite-Shaped Anti-Beam Shield
  const lArmParts = buildArm(leftArm, 1);
  leftArm.rotation.z = 0.14;
  lArmParts.forearmPivot.rotation.x = -0.4;

  const shieldGroup = new THREE.Group();
  shieldGroup.position.set(0.24, -0.32, 0.08);
  shieldGroup.rotation.y = Math.PI / 2 + 0.25;
  lArmParts.forearmPivot.add(shieldGroup);

  const shieldOuterGeo = extrudeShape(
    [
      [0, 0.86],
      [0.36, 0.54],
      [0.32, -0.38],
      [0, -0.88],
      [-0.32, -0.38],
      [-0.36, 0.54],
    ],
    0.05,
    0.015
  );
  const shieldRedGeo = extrudeShape(
    [
      [0, 0.72],
      [0.27, 0.44],
      [0.24, -0.32],
      [0, -0.74],
      [-0.24, -0.32],
      [-0.27, 0.44],
    ],
    0.06,
    0.01
  );
  const shieldWhite = makeMesh(shieldOuterGeo, mats.white);
  shieldGroup.add(shieldWhite);

  const shieldRed = makeMesh(shieldRedGeo, mats.red);
  shieldRed.position.z = 0.01;
  shieldGroup.add(shieldRed);

  const shieldBlue = makeMesh(new THREE.BoxGeometry(0.32, 0.56, 0.08), mats.navy);
  shieldBlue.position.set(0, 0.24, 0.02);
  shieldGroup.add(shieldBlue);

  const shieldSensor = makeMesh(new THREE.BoxGeometry(0.18, 0.1, 0.09), mats.glowCyan, false);
  shieldSensor.position.set(0, 0.56, 0.025);
  shieldGroup.add(shieldSensor);

  // ==================== BACKPACK & 10 SWEPT-FEATHER Hi-MAT WINGS ====================
  const backpack = new THREE.Group();
  backpack.position.set(0, 0.78, -0.46);
  torso.add(backpack);

  const packCore = makeMesh(new THREE.BoxGeometry(0.72, 0.58, 0.34), mats.navy);
  backpack.add(packCore);

  [-0.22, 0.22].forEach((tx) => {
    const nozzle = makeMesh(vernierGeo, mats.frame);
    nozzle.rotation.x = 0.42;
    nozzle.position.set(tx, -0.28, -0.18);
    backpack.add(nozzle);

    const flame = makeMesh(new THREE.ConeGeometry(0.09, 0.42, 12), mats.glowCyan, false);
    flame.rotation.x = -Math.PI + 0.42;
    flame.position.set(tx, -0.5, -0.28);
    backpack.add(flame);
  });

  const wingBinders = { left: [], right: [], mountL: null, mountR: null };
  const plasmaCannons = { left: null, right: null };

  // Sharp swept-back wing feather generator
  function createWingBladeGeo(len, width) {
    return extrudeShape(
      [
        [0, 0],
        [width * 0.9, -len * 0.16],
        [width, -len * 0.72],
        [width * 0.32, -len],
        [0, -len * 0.88],
      ],
      0.045,
      0.01
    );
  }

  function buildWingAssembly(side) {
    const mount = new THREE.Group();
    mount.position.set(side * 0.4, 0.18, -0.12);
    backpack.add(mount);

    const blades = [];
    const bladeSpecs = [
      { len: 3.35, width: 0.48, mat: mats.navy, zOff: 0.04, yOff: 0.0 },
      { len: 3.05, width: 0.38, mat: mats.blue, zOff: -0.04, yOff: -0.06 },
      { len: 2.75, width: 0.32, mat: mats.white, zOff: -0.1, yOff: -0.12 },
      { len: 2.38, width: 0.28, mat: mats.blue, zOff: -0.15, yOff: -0.18 },
      { len: 1.98, width: 0.24, mat: mats.white, zOff: -0.2, yOff: -0.24 },
    ];

    bladeSpecs.forEach((spec, idx) => {
      const bladePivot = new THREE.Group();
      bladePivot.position.set(0, spec.yOff, spec.zOff);
      mount.add(bladePivot);

      const geo = createWingBladeGeo(spec.len, spec.width);
      const blade = makeMesh(geo, spec.mat);
      if (side === -1) blade.scale.x = -1;
      bladePivot.add(blade);

      if (idx === 0 || idx === 2) {
        const edge = makeMesh(new THREE.BoxGeometry(0.025, spec.len * 0.68, 0.055), mats.glowCyan, false);
        edge.position.set(side * (spec.width * 0.78), -spec.len * 0.45, 0);
        bladePivot.add(edge);
      }

      blades.push(bladePivot);
    });

    // M100 "Balaena" Plasma Beam Cannon
    const cannonPivot = new THREE.Group();
    cannonPivot.position.set(side * 0.14, 0.14, 0.06);
    mount.add(cannonPivot);

    const cannonBodyGeo = extrudeShape(
      [
        [-0.3, 0.12],
        [1.95, 0.1],
        [2.05, 0.02],
        [1.95, -0.1],
        [-0.3, -0.12],
      ],
      0.16,
      0.015
    );
    const cannonBody = makeMesh(cannonBodyGeo, mats.navy);
    cannonBody.rotation.y = Math.PI / 2;
    cannonPivot.add(cannonBody);

    const cannonStripe = makeMesh(new THREE.BoxGeometry(0.18, 0.07, 1.45), mats.white);
    cannonStripe.position.set(0, 0.04, -0.75);
    cannonPivot.add(cannonStripe);

    const cannonTip = makeMesh(new THREE.CylinderGeometry(0.065, 0.085, 0.24, 12), mats.glowBeam, false);
    cannonTip.rotation.x = Math.PI / 2;
    cannonTip.position.set(0, 0, -2.08);
    cannonPivot.add(cannonTip);

    const cannonBeam = makeMesh(new THREE.CylinderGeometry(0.04, 0.11, 8.2, 14), mats.glowBeam, false);
    cannonBeam.rotation.x = Math.PI / 2;
    cannonBeam.position.set(0, 0, -6.2);
    cannonBeam.scale.set(0.01, 1, 0.01);
    cannonPivot.add(cannonBeam);

    const chargeRing = makeMesh(new THREE.TorusGeometry(0.18, 0.018, 8, 28), mats.glowBeam, false);
    chargeRing.position.set(0, 0, -2.28);
    chargeRing.scale.setScalar(0.01);
    cannonPivot.add(chargeRing);

    cannonPivot.userData.beam = cannonBeam;
    cannonPivot.userData.ring = chargeRing;

    if (side === -1) {
      wingBinders.mountL = mount;
      wingBinders.left = blades;
      plasmaCannons.left = cannonPivot;
    } else {
      wingBinders.mountR = mount;
      wingBinders.right = blades;
      plasmaCannons.right = cannonPivot;
    }
  }

  buildWingAssembly(-1);
  buildWingAssembly(1);

  // ==================== ANIMATION & MODE STATE ====================
  let currentMode = 'standard';
  let wingProgress = 0;
  let burstProgress = 0;

  function setMode(mode) {
    currentMode = mode;
  }

  function setWireframe(enabled) {
    armorMeshes.forEach((m) => {
      if (m.material !== mats.glowCyan && m.material !== mats.glowGreen && m.material !== mats.glowBeam) {
        m.material.wireframe = enabled;
      }
    });
  }

  function update(elapsed, dt) {
    const targetWing = currentMode === 'standard' ? 0 : 1;
    const targetBurst = currentMode === 'fullburst' ? 1 : 0;

    const speed = Math.min(1, dt * 3.8);
    wingProgress += (targetWing - wingProgress) * speed;
    burstProgress += (targetBurst - burstProgress) * speed;

    const hoverBase = wingProgress * 0.38;
    const hoverBob = Math.sin(elapsed * 2.2) * (0.04 + wingProgress * 0.08);
    bodyPivot.position.y = 2.82 + hoverBase + hoverBob;

    if (wingBinders.mountL && wingBinders.mountR) {
      wingBinders.mountL.rotation.z = -(0.14 + wingProgress * 0.58);
      wingBinders.mountR.rotation.z = +(0.14 + wingProgress * 0.58);
      wingBinders.mountL.rotation.y = 0.28 - wingProgress * 0.08;
      wingBinders.mountR.rotation.y = -0.28 + wingProgress * 0.08;
      wingBinders.mountL.rotation.x = 0.16 + wingProgress * 0.12;
      wingBinders.mountR.rotation.x = 0.16 + wingProgress * 0.12;
    }

    const fanAngles = [1.35, 1.0, 0.65, 0.32, 0.02];
    wingBinders.left.forEach((b, i) => {
      b.rotation.z = -(0.04 * i + wingProgress * fanAngles[i]);
    });
    wingBinders.right.forEach((b, i) => {
      b.rotation.z = +(0.04 * i + wingProgress * fanAngles[i]);
    });

    // 动态英雄站姿微调（高机动/全弹发射时略微前倾）
    torso.rotation.x = burstProgress * 0.08;
    head.rotation.x = -burstProgress * 0.06;

    if (plasmaCannons.left && plasmaCannons.right) {
      const cannonPitch = -0.45 + burstProgress * 3.35;
      plasmaCannons.left.rotation.x = cannonPitch;
      plasmaCannons.right.rotation.x = cannonPitch;
      plasmaCannons.left.position.y = 0.14 + burstProgress * 0.35;
      plasmaCannons.right.position.y = 0.14 + burstProgress * 0.35;

      const beamScale = Math.max(0.01, (burstProgress - 0.55) / 0.45);
      const pulse = 1 + Math.sin(elapsed * 22) * 0.12;
      [plasmaCannons.left, plasmaCannons.right].forEach((c) => {
        if (c.userData.beam) {
          c.userData.beam.visible = burstProgress > 0.55;
          c.userData.beam.scale.set(beamScale * pulse, 1, beamScale * pulse);
        }
        if (c.userData.ring) {
          c.userData.ring.visible = burstProgress > 0.45;
          c.userData.ring.scale.setScalar(Math.max(0.01, beamScale * (1.1 + Math.sin(elapsed * 14) * 0.2)));
        }
      });
    }

    if (railguns.left && railguns.right) {
      railguns.left.rotation.x = burstProgress * -0.18;
      railguns.right.rotation.x = burstProgress * -0.18;
      railguns.left.position.z = burstProgress * 0.58;
      railguns.right.position.z = burstProgress * 0.58;

      const rgScale = Math.max(0.01, (burstProgress - 0.6) / 0.4);
      [railguns.left, railguns.right].forEach((rg) => {
        if (rg.userData.beam) {
          rg.userData.beam.visible = burstProgress > 0.6;
          rg.userData.beam.scale.set(rgScale, 1, rgScale);
        }
      });
    }

    rightArm.rotation.x = -burstProgress * 0.92;
    rArmParts.forearmPivot.rotation.x = -0.55 + burstProgress * 0.38;
    const rScale = Math.max(0.01, (burstProgress - 0.6) / 0.4);
    rifleBeam.visible = burstProgress > 0.6;
    rifleBeam.scale.set(rScale, 1, rScale);

    mats.glowBeam.emissiveIntensity = 0.6 + burstProgress * 3.4;
    if (burstProgress > 0.35) {
      mats.glowBeam.emissive.setHex(0xff3366);
      mats.glowBeam.color.setHex(0xff77aa);
    } else {
      mats.glowBeam.emissive.setHex(0x00f0ff);
      mats.glowBeam.color.setHex(0x38bdf8);
    }

    return { wingProgress, burstProgress };
  }

  return {
    root,
    setMode,
    setWireframe,
    update,
  };
}
