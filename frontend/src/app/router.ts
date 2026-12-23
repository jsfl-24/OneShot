import { createRouter, createWebHashHistory } from 'vue-router'
import ProjectLibrary from '../features/projects/ProjectLibrary.vue'
import ProjectView from '../features/projects/ProjectView.vue'

export const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', component: ProjectLibrary },
    { path: '/projects/:id', component: ProjectView, props: true },
  ],
})
