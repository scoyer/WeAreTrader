<template><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path :d="paths[name] || paths.chart" /></svg></template>
<script setup lang="ts">
defineProps<{ name: string }>()
const paths: Record<string, string> = {
 star: 'M12 3l2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9L12 3',
 replay: 'M11 5l-8 7 8 7V5m10 0-8 7 8 7V5',
 play: 'M8 4l12 8-12 8V4', pause: 'M8 4v16M16 4v16', step: 'M5 4l10 8-10 8V4m14 0v16',
 calendar: 'M4 5h16v16H4V5m0 5h16M8 3v4m8-4v4',
 chart: 'M4 19V5m0 14h16M8 15l4-6 4 3 4-8',
 search: 'M21 21l-5-5M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0',
 settings: 'M9 3h6l1 3 3 1 2 5-2 5-3 1-1 3H9l-1-3-3-1-2-5 2-5 3-1 1-3M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
 list: 'M8 5h13M8 12h13M8 19h13M3 5h.01M3 12h.01M3 19h.01',
 layers: 'M3 7l9-4 9 4-9 4-9-4m0 5 9 4 9-4M3 17l9 4 9-4',
 info: 'M12 11v6m0-10h.01M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',
 plus: 'M12 5v14M5 12h14', close: 'M6 6l12 12M6 18 18 6',
 fullscreen: 'M8 3H3v5m13-5h5v5M3 16v5h5m8 0h5v-5',
 camera: 'M3 7h4l2-3h6l2 3h4v13H3V7m13 6a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
 candles: 'M7 3v18M4 7h6v9H4V7m13-4v18m-3-12h6v8h-6V9',
 indicator: 'M3 18l5-9 4 5 5-11m-3 15h7m-3-3v6',
 chevron: 'M9 5l7 7-7 7', eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12m13 0a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
 eyeOff: 'M3 3l18 18M10 5c1-.2 2-.2 2-.2 6 0 10 7 10 7s-1.5 2.5-4 4.5M6 6C3.5 8 2 12 2 12s4 7 10 7c2 0 3.5-.5 5-1.5M10 10a3 3 0 0 0 4 4',
 trash: 'M4 7h16M9 7V3h6v4M6 7l1 14h10l1-14M10 11v6m4-6v6',
 reset: 'M3 10a9 9 0 1 1 2 8M3 4v6h6',
}
</script>
<style scoped>svg { width: 20px; height: 20px; flex-shrink: 0; display: block; }</style>
