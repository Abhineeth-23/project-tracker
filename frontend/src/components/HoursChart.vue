<template>
  <figure class="relative" @mouseleave="hovered = null">
    <figcaption class="flex justify-between text-xs text-slate-500 mb-1">
      <span>Hours per {{ unit }}</span>
      <span v-if="hovered !== null" class="text-slate-800 font-semibold">{{ bars[hovered].label }}: {{ bars[hovered].hours }} hrs</span>
      <span v-else>Peak {{ peak }}</span>
    </figcaption>
    <svg :viewBox="`0 0 ${WIDTH} ${HEIGHT}`" class="w-full h-16 block" preserveAspectRatio="none" role="img" :aria-label="`${total} hours in total, peak ${peak} hours in one ${unit}`">
      <g v-for="(bar, i) in bars" :key="bar.label" @mouseenter="hovered = i">
        <rect :x="i * step" y="0" :width="step" :height="HEIGHT" fill="transparent" />
        <rect
          v-if="bar.hours" :x="i * step + (step - barWidth) / 2" :width="barWidth" rx="1.5"
          :y="HEIGHT - height(bar)" :height="height(bar)" :fill="hovered === i ? '#1f5a17' : '#3f8f31'"
        />
      </g>
      <line x1="0" :x2="WIDTH" :y1="HEIGHT" :y2="HEIGHT" stroke="#cbd5e1" stroke-width="2" />
    </svg>
  </figure>
</template>

<script setup>
import { computed, ref } from 'vue'

const WIDTH = 300
const HEIGHT = 64

// max is shared by every project's chart, so their heights can be compared
const props = defineProps({ bars: Array, max: Number, unit: String })
const hovered = ref(null)

const step = computed(() => WIDTH / Math.max(props.bars.length, 1))
const barWidth = computed(() => Math.min(24, Math.max(step.value - 2, step.value * 0.6)))
const height = (bar) => Math.max(2, (bar.hours / (props.max || 1)) * (HEIGHT - 4))
const peak = computed(() => Math.max(0, ...props.bars.map(b => b.hours)))
const total = computed(() => props.bars.reduce((sum, b) => sum + b.hours, 0))
</script>
