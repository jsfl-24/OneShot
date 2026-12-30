<script setup lang="ts">
defineProps<{ name: 'projects' | 'script' | 'breakdown' | 'shots' | 'storyboard' | 'animatic' | 'production' | 'export' | 'back' | 'forward' }>()
</script>

<template>
  <span class="control-icon" :class="`icon-${name}`" aria-hidden="true"></span>
</template>

<style scoped>
.control-icon { display: inline-block; position: relative; flex: 0 0 16px; width: 16px; height: 16px; }
.control-icon::before, .control-icon::after { content: ''; position: absolute; box-sizing: border-box; }
.icon-projects::before {
  inset: 2px 7px 7px 2px;
  border: 1.5px solid;
  border-radius: 1px;
  box-shadow: 6px 0 currentColor, 0 6px currentColor, 6px 6px currentColor;
  background: currentColor;
}
.icon-script::before { inset: 1px 3px; border: 1.5px solid; border-radius: 2px; }
.icon-script::after { inset: 5px 5px auto; height: 1px; background: currentColor; box-shadow: 0 3px currentColor, 0 6px currentColor; }
.icon-breakdown::before { inset: 3px auto auto 1px; width: 3px; height: 2px; background: currentColor; box-shadow: 0 4px currentColor, 0 8px currentColor; }
.icon-breakdown::after { inset: 3px 1px auto 6px; height: 2px; background: currentColor; box-shadow: 0 4px currentColor, 0 8px currentColor; }
.icon-shots::before { inset: 2px 1px; border: 1.5px solid; border-radius: 2px; }
.icon-shots::after { left: 6px; top: 5px; border-block: 3px solid transparent; border-inline-start: 5px solid; }
.icon-storyboard::before { inset: 2px 1px; border: 1.5px solid; border-radius: 2px; }
.icon-storyboard::after { inset: 5px 7px; width: 1.5px; background: currentColor; }
.icon-animatic::before { inset: 3px 2px; border-block: 1.5px solid; }
.icon-animatic::after { left: 6px; top: 5px; border-block: 3px solid transparent; border-inline-start: 5px solid; }
.icon-production::before { inset: 3px 1px 1px; border: 1.5px solid; border-radius: 2px; }
.icon-production::after { inset: 7px 3px auto; height: 1.5px; background: currentColor; }
.icon-export::before { inset: 1px 3px; border-block-end: 1.5px solid; background: linear-gradient(currentColor, currentColor) center top / 1.5px 9px no-repeat; }
.icon-export::after { top: 4px; left: 5px; width: 6px; height: 6px; border-block-end: 1.5px solid; border-inline-end: 1.5px solid; transform: rotate(45deg); }
.icon-back::before, .icon-forward::before { inset: 7px 2px auto; height: 1.5px; background: currentColor; }
.icon-back::after, .icon-forward::after { top: 5px; left: 2px; width: 6px; height: 6px; border-block-end: 1.5px solid; border-inline-start: 1.5px solid; transform: rotate(45deg); }
.icon-forward { transform: rotate(180deg); }
</style>
