<script setup>
// Animated doctor illustration. mood: 'idle' | 'thinking' | 'talking'
defineProps({ mood: { type: String, default: 'idle' } })
const uid = Math.random().toString(36).slice(2, 8) // unique ids per instance
</script>

<template>
  <svg viewBox="0 0 200 220" :class="['doc', mood]" role="img" aria-label="AI doctor assistant">
    <defs>
      <linearGradient :id="`bg-${uid}`" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#ccfbf1" />
        <stop offset="1" stop-color="#dbeafe" />
      </linearGradient>
      <clipPath :id="`clip-${uid}`"><circle cx="100" cy="110" r="96" /></clipPath>
    </defs>

    <circle cx="100" cy="110" r="96" :fill="`url(#bg-${uid})`" />

    <g :clip-path="`url(#clip-${uid})`">
      <!-- Body -->
      <g class="torso">
        <rect x="88" y="116" width="24" height="40" rx="10" fill="#eab896" />
        <path d="M30 220 C32 172 58 152 100 150 C142 152 168 172 170 220 Z" fill="#ffffff" stroke="#e2e8f0" stroke-width="1.5" />
        <path d="M82 151 L100 184 L118 151 Z" fill="#14b8a6" />
        <path d="M80 152 L98 190 L90 220" stroke="#cbd5e1" stroke-width="2" fill="none" />
        <path d="M120 152 L102 190 L110 220" stroke="#cbd5e1" stroke-width="2" fill="none" />
        <!-- pocket + pens -->
        <rect x="56" y="176" width="3" height="12" rx="1" fill="#3b82f6" />
        <rect x="62" y="178" width="3" height="10" rx="1" fill="#ef4444" />
        <rect x="50" y="186" width="24" height="4" rx="2" fill="#e2e8f0" />
        <!-- badge -->
        <rect x="126" y="180" width="24" height="15" rx="3" fill="#f0fdfa" stroke="#99f6e4" />
        <path d="M138 183 v9 M133.5 187.5 h9" stroke="#14b8a6" stroke-width="2.5" stroke-linecap="round" />
        <!-- stethoscope -->
        <path d="M84 152 C78 176 86 196 100 198 C114 196 122 176 116 152" stroke="#475569" stroke-width="3.5" fill="none" stroke-linecap="round" />
        <path d="M100 198 L100 205" stroke="#475569" stroke-width="3.5" stroke-linecap="round" />
        <circle cx="100" cy="210" r="6" fill="#cbd5e1" stroke="#475569" stroke-width="2" />
      </g>

      <!-- Head -->
      <g class="head">
        <circle cx="68" cy="96" r="7" fill="#e8b48f" />
        <circle cx="132" cy="96" r="7" fill="#e8b48f" />
        <ellipse cx="100" cy="92" rx="32" ry="36" fill="#f3c9a8" />
        <path d="M67 92 C62 58 84 48 102 50 C124 50 140 66 133 92 C130 76 120 68 106 70 C96 72 84 70 76 76 C70 80 68 86 67 92 Z" fill="#2f2420" />
        <path d="M82 81 Q88 77 94 80 M106 80 Q112 77 118 81" stroke="#2f2420" stroke-width="2.5" fill="none" stroke-linecap="round" />
        <g class="look">
          <g class="eyes">
            <ellipse cx="88" cy="92" rx="3.2" ry="4" fill="#1e293b" />
            <ellipse cx="112" cy="92" rx="3.2" ry="4" fill="#1e293b" />
          </g>
        </g>
        <!-- glasses -->
        <circle cx="88" cy="92" r="9" fill="rgba(255,255,255,0.18)" stroke="#334155" stroke-width="1.8" />
        <circle cx="112" cy="92" r="9" fill="rgba(255,255,255,0.18)" stroke="#334155" stroke-width="1.8" />
        <path d="M97 91 Q100 89 103 91" stroke="#334155" stroke-width="1.8" fill="none" />
        <circle cx="80" cy="107" r="5" fill="#f87171" opacity="0.25" />
        <circle cx="120" cy="107" r="5" fill="#f87171" opacity="0.25" />
        <path d="M100 97 Q97 104 101 105" stroke="#d39a78" stroke-width="2" fill="none" stroke-linecap="round" />
        <path class="smile" d="M90 112 Q100 120 110 112" stroke="#9f3a3a" stroke-width="2.5" fill="none" stroke-linecap="round" />
        <ellipse class="talk" cx="100" cy="114" rx="6" ry="3.5" fill="#9f3a3a" />
      </g>
    </g>

    <!-- thought bubbles while thinking -->
    <g class="thoughts">
      <circle cx="150" cy="52" r="4" />
      <circle cx="162" cy="38" r="6" />
      <circle cx="178" cy="22" r="8" />
    </g>
  </svg>
</template>

<style scoped>
.doc { width: 100%; height: 100%; display: block; overflow: visible; }
.torso { animation: breathe 4s ease-in-out infinite; transform-origin: 100px 220px; }
.head { animation: bob 4s ease-in-out infinite; transform-origin: 100px 130px; transition: transform 0.4s; }
.eyes ellipse { transform-box: fill-box; transform-origin: center; animation: blink 5s infinite; }
.look { transition: transform 0.4s ease; }
.talk { opacity: 0; transform-box: fill-box; transform-origin: center; }
.smile { transition: opacity 0.2s; }
.thoughts circle { fill: #ffffff; stroke: #99f6e4; stroke-width: 1.5; opacity: 0; }

.thinking .head { animation: tilt 2.4s ease-in-out infinite; }
.thinking .look { transform: translate(2px, -2.5px); }
.thinking .thoughts circle { animation: thought 1.5s ease-in-out infinite; }
.thinking .thoughts circle:nth-child(2) { animation-delay: 0.2s; }
.thinking .thoughts circle:nth-child(3) { animation-delay: 0.4s; }

.talking .smile { opacity: 0; }
.talking .talk { opacity: 1; animation: talk 0.22s ease-in-out infinite alternate; }

@keyframes breathe { 0%, 100% { transform: scaleY(1); } 50% { transform: scaleY(1.015); } }
@keyframes bob { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-1.5px); } }
@keyframes tilt { 0%, 100% { transform: rotate(-4deg); } 50% { transform: rotate(-1deg) translateY(-1px); } }
@keyframes blink { 0%, 93%, 100% { transform: scaleY(1); } 95% { transform: scaleY(0.1); } }
@keyframes talk { from { transform: scaleY(0.35); } to { transform: scaleY(1.15); } }
@keyframes thought { 0%, 100% { opacity: 0.2; } 50% { opacity: 1; } }

@media (prefers-reduced-motion: reduce) {
  * { animation: none !important; }
}
</style>
