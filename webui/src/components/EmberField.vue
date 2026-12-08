<script setup>
/**
 * 「东风夜放花千树，更吹落、星如雨」
 * 纯 CSS 驱动的背景粒子层，三层叠出灯会夜境：
 *  - ember：余烬缓缓飘升、轻微闪烁
 *  - star ：星如雨——带尾迹的火星斜斜坠落
 *  - bloom：花千树——偶发的暖金烟花在夜空绽放
 * 颜色随主题走 --ember-a / --ember-b（暖金 + 绛红），随深浅色自动变化。
 * 不接收指针事件；prefers-reduced-motion 下由 base.css 自动静止。
 */

// 以索引做确定性伪随机，保证每次渲染布局稳定、不跳动
function rand(seed, min, max) {
  const x = Math.sin(seed * 12.9898) * 43758.5453;
  const f = x - Math.floor(x);
  return min + f * (max - min);
}

// 余烬：自下缓缓飘升
const EMBER_COUNT = 26;
const embers = Array.from({ length: EMBER_COUNT }, (_, i) => {
  const s = i + 1;
  return {
    id: i,
    left: rand(s, 0, 100),
    size: rand(s + 7, 1.5, 3.6),
    duration: rand(s + 3, 10, 24),
    delay: -rand(s + 11, 0, 24),
    drift: rand(s + 5, -50, 50),
    peak: rand(s + 13, 0.35, 0.8),
    color: s % 5 === 0 ? "var(--ember-b)" : "var(--ember-a)",
  };
});

// 星如雨：自上斜斜坠落、拖出尾迹
const STAR_COUNT = 16;
const stars = Array.from({ length: STAR_COUNT }, (_, i) => {
  const s = i + 101;
  return {
    id: i,
    left: rand(s, -5, 105),
    len: rand(s + 9, 26, 68),
    duration: rand(s + 3, 5, 11),
    delay: -rand(s + 17, 0, 12),
    drift: rand(s + 5, -60, -12),
    peak: rand(s + 19, 0.4, 0.85),
    color: s % 6 === 0 ? "var(--ember-b)" : "var(--ember-a)",
  };
});

// 花千树：偶发烟花，在夜空绽放又消散
const BLOOM_COUNT = 7;
const blooms = Array.from({ length: BLOOM_COUNT }, (_, i) => {
  const s = i + 211;
  return {
    id: i,
    left: rand(s, 6, 94),
    top: rand(s + 3, 8, 52),
    size: rand(s + 7, 90, 200),
    duration: rand(s + 5, 7, 13),
    delay: -rand(s + 11, 0, 16),
    color: s % 3 === 0 ? "var(--ember-b)" : "var(--ember-a)",
  };
});
</script>

<template>
  <div class="ember-field" aria-hidden="true">
    <!-- 花千树：烟花绽放 -->
    <span
      v-for="b in blooms"
      :key="'b' + b.id"
      class="bloom"
      :style="{
        left: b.left + '%',
        top: b.top + '%',
        width: b.size + 'px',
        height: b.size + 'px',
        '--dur': b.duration + 's',
        '--delay': b.delay + 's',
        '--bloom-color': b.color,
      }"
    ></span>

    <!-- 星如雨：坠落火星 -->
    <span
      v-for="st in stars"
      :key="'s' + st.id"
      class="star"
      :style="{
        left: st.left + '%',
        height: st.len + 'px',
        '--dur': st.duration + 's',
        '--delay': st.delay + 's',
        '--drift': st.drift + 'px',
        '--peak': st.peak,
        '--star-color': st.color,
      }"
    ></span>

    <!-- 余烬：飘升火星 -->
    <span
      v-for="e in embers"
      :key="'e' + e.id"
      class="ember"
      :style="{
        left: e.left + '%',
        width: e.size + 'px',
        height: e.size + 'px',
        '--dur': e.duration + 's',
        '--delay': e.delay + 's',
        '--drift': e.drift + 'px',
        '--peak': e.peak,
        '--ember-color': e.color,
      }"
    ></span>
  </div>
</template>

<style scoped>
.ember-field {
  position: fixed;
  inset: 0;
  z-index: 0;
  overflow: hidden;
  pointer-events: none;
}

/* ---------- 余烬：飘升 ---------- */
.ember {
  position: absolute;
  bottom: -6%;
  border-radius: 50%;
  background: radial-gradient(circle, rgb(var(--ember-color)) 0%, rgba(var(--ember-color), 0) 70%);
  box-shadow: 0 0 6px 1px rgba(var(--ember-color), 0.55);
  opacity: 0;
  will-change: transform, opacity;
  animation: ember-rise var(--dur) linear var(--delay) infinite;
}

@keyframes ember-rise {
  0% {
    transform: translate3d(0, 0, 0) scale(0.9);
    opacity: 0;
  }
  12% {
    opacity: var(--peak);
  }
  70% {
    opacity: calc(var(--peak) * 0.75);
  }
  100% {
    transform: translate3d(var(--drift), -108vh, 0) scale(0.55);
    opacity: 0;
  }
}

/* ---------- 星如雨：斜坠火星带尾迹 ---------- */
.star {
  position: absolute;
  top: -12%;
  width: 1.6px;
  border-radius: 999px;
  background: linear-gradient(
    to bottom,
    rgba(var(--star-color), 0) 0%,
    rgba(var(--star-color), 0.85) 55%,
    rgb(var(--star-color)) 100%
  );
  transform: rotate(16deg);
  opacity: 0;
  will-change: transform, opacity;
  animation: star-fall var(--dur) linear var(--delay) infinite;
}

@keyframes star-fall {
  0% {
    transform: translate3d(0, 0, 0) rotate(16deg);
    opacity: 0;
  }
  8% {
    opacity: var(--peak);
  }
  88% {
    opacity: var(--peak);
  }
  100% {
    transform: translate3d(var(--drift), 122vh, 0) rotate(16deg);
    opacity: 0;
  }
}

/* ---------- 花千树：烟花绽放 ---------- */
.bloom {
  position: absolute;
  border-radius: 50%;
  background: radial-gradient(
    circle,
    rgba(var(--bloom-color), 0.9) 0%,
    rgba(var(--bloom-color), 0.35) 26%,
    rgba(var(--bloom-color), 0) 62%
  );
  opacity: 0;
  transform: translate(-50%, -50%) scale(0.15);
  will-change: transform, opacity;
  animation: bloom-fire var(--dur) ease-out var(--delay) infinite;
}

@keyframes bloom-fire {
  0% {
    transform: translate(-50%, -50%) scale(0.15);
    opacity: 0;
  }
  14% {
    opacity: 0.85;
  }
  46% {
    transform: translate(-50%, -50%) scale(1);
    opacity: 0.5;
  }
  78% {
    opacity: 0;
  }
  100% {
    transform: translate(-50%, -50%) scale(1.08);
    opacity: 0;
  }
}
</style>
