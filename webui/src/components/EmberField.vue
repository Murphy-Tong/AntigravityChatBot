<script setup>
/**
 * 「东风夜放花千树，更吹落、星如雨」
 * 纯 CSS 背景粒子层，取灯会的三样气息，克制为上：
 *  - ember：几粒余烬/萤火，缓缓上浮、明灭
 *  - star ：星如雨——细长的金色雨丝斜斜坠落
 *  - bloom：远处灯花的微光，偶一明灭，不张扬
 * 颜色随主题走 --ember-a / --ember-b（灯金 + 朱砂），随深浅色自动变化。
 * 不接收指针事件；prefers-reduced-motion 下由 base.css 自动静止。
 */

// 以索引做确定性伪随机，保证每次渲染布局稳定、不跳动
function rand(seed, min, max) {
  const x = Math.sin(seed * 12.9898) * 43758.5453;
  const f = x - Math.floor(x);
  return min + f * (max - min);
}

// 余烬：几粒上浮的萤火
const EMBER_COUNT = 16;
const embers = Array.from({ length: EMBER_COUNT }, (_, i) => {
  const s = i + 1;
  return {
    id: i,
    left: rand(s, 0, 100),
    size: rand(s + 7, 1.4, 2.8),
    duration: rand(s + 3, 14, 30),
    delay: -rand(s + 11, 0, 30),
    drift: rand(s + 5, -36, 36),
    peak: rand(s + 13, 0.3, 0.62),
    color: s % 5 === 0 ? "var(--ember-b)" : "var(--ember-a)",
  };
});

// 星如雨：细长金丝，斜斜坠落
const STAR_COUNT = 9;
const stars = Array.from({ length: STAR_COUNT }, (_, i) => {
  const s = i + 101;
  return {
    id: i,
    left: rand(s, -4, 104),
    len: rand(s + 9, 48, 104),
    duration: rand(s + 3, 9, 17),
    delay: -rand(s + 17, 0, 17),
    drift: rand(s + 5, -70, -18),
    peak: rand(s + 19, 0.4, 0.7),
    color: s % 6 === 0 ? "var(--ember-b)" : "var(--ember-a)",
  };
});

// 灯花：远处一朵微光，偶尔明灭
const BLOOM_COUNT = 5;
const blooms = Array.from({ length: BLOOM_COUNT }, (_, i) => {
  const s = i + 211;
  return {
    id: i,
    left: rand(s, 10, 90),
    top: rand(s + 3, 10, 48),
    size: rand(s + 7, 42, 92),
    duration: rand(s + 5, 9, 16),
    delay: -rand(s + 11, 0, 16),
    color: s % 3 === 0 ? "var(--ember-b)" : "var(--ember-a)",
  };
});
</script>

<template>
  <div class="ember-field" aria-hidden="true">
    <!-- 灯花：远处微光 -->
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

    <!-- 星如雨：细长金丝坠落 -->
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

    <!-- 余烬：萤火上浮 -->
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

/* ---------- 余烬：萤火上浮 ---------- */
.ember {
  position: absolute;
  bottom: -6%;
  border-radius: 50%;
  background: radial-gradient(circle, rgb(var(--ember-color)) 0%, rgba(var(--ember-color), 0) 72%);
  box-shadow: 0 0 5px 0 rgba(var(--ember-color), 0.45);
  opacity: 0;
  will-change: transform, opacity;
  animation: ember-rise var(--dur) linear var(--delay) infinite;
}

@keyframes ember-rise {
  0% {
    transform: translate3d(0, 0, 0) scale(0.85);
    opacity: 0;
  }
  14% {
    opacity: var(--peak);
  }
  72% {
    opacity: calc(var(--peak) * 0.6);
  }
  100% {
    transform: translate3d(var(--drift), -110vh, 0) scale(0.5);
    opacity: 0;
  }
}

/* ---------- 星如雨：细长金丝 ---------- */
.star {
  position: absolute;
  top: -12%;
  width: 1px;
  border-radius: 999px;
  background: linear-gradient(
    to bottom,
    rgba(var(--star-color), 0) 0%,
    rgba(var(--star-color), 0.7) 62%,
    rgba(var(--star-color), 0.95) 100%
  );
  transform: rotate(14deg);
  opacity: 0;
  will-change: transform, opacity;
  animation: star-fall var(--dur) linear var(--delay) infinite;
}

@keyframes star-fall {
  0% {
    transform: translate3d(0, 0, 0) rotate(14deg);
    opacity: 0;
  }
  10% {
    opacity: var(--peak);
  }
  86% {
    opacity: var(--peak);
  }
  100% {
    transform: translate3d(var(--drift), 124vh, 0) rotate(14deg);
    opacity: 0;
  }
}

/* ---------- 灯花：远处微光 ---------- */
.bloom {
  position: absolute;
  border-radius: 50%;
  background: radial-gradient(
    circle,
    rgba(var(--bloom-color), 0.5) 0%,
    rgba(var(--bloom-color), 0.16) 30%,
    rgba(var(--bloom-color), 0) 64%
  );
  opacity: 0;
  transform: translate(-50%, -50%) scale(0.3);
  will-change: transform, opacity;
  animation: bloom-glow var(--dur) ease-in-out var(--delay) infinite;
}

@keyframes bloom-glow {
  0%,
  100% {
    transform: translate(-50%, -50%) scale(0.3);
    opacity: 0;
  }
  45% {
    transform: translate(-50%, -50%) scale(1);
    opacity: 0.32;
  }
  70% {
    opacity: 0.16;
  }
}
</style>
