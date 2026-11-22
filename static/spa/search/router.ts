// @ts-nocheck
import { MelodiRouter } from '/static/base/melodiJS/index.js';

const EmptyView = { template: '<div></div>' };

export const router = new MelodiRouter({
  mode: 'hash',
  routes: [
    { path: '/', name: 'search-home', component: EmptyView },
    { path: '*', name: 'search-fallback', component: EmptyView },
  ],
});
