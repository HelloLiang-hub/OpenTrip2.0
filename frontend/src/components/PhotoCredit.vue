<script setup lang="ts">
import type { TripPhoto } from '@/content/tripPhotos'
defineProps<{ photo: TripPhoto }>()
</script>

<template>
  <a class="ot-photo-credit" :href="photo.source" target="_blank" rel="noopener noreferrer">
    {{ photo.title }} · {{ photo.author }} / {{ photo.license }}
  </a>
</template>
