import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    {
      path: '/media_audit/source',
      name: 'media-audit-source',
      component: WorkbenchView,
      props: { moduleKey: 'media_audit' },
    },
    {
      path: '/media_audit/source-view',
      name: 'media-audit-source-view',
      component: WorkbenchView,
      props: { moduleKey: 'media_audit' },
    },
    {
      path: '/media_audit/sources',
      name: 'media-audit-sources',
      component: WorkbenchView,
      props: { moduleKey: 'media_audit' },
    },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
