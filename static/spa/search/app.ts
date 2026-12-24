// @ts-nocheck
import { createApp } from '/static/base/melodiJS/index.js';
import { router } from './router.js';
import { store } from './store.js';

function iconUrl(name: string, fill = '#475569') {
  if (typeof window._url === 'function') {
    try {
      const u = window._url('icons', { name, fill });
      if (u) return u;
    } catch (e) {
      // Fallback vers l'URL directe si le scope n'est pas enregistré
    }
  }
  return `/static_base_icons?name=${encodeURIComponent(name)}&fill=${encodeURIComponent(fill)}`;
}

function parseHashState() {
  const hash = window.location.hash || '';
  const qIdx = hash.indexOf('?');
  if (qIdx === -1) return null;
  const params = new URLSearchParams(hash.slice(qIdx + 1));
  const q = params.get('q') || '';
  const scope = params.get('scope') || 'all';
  const sort = params.get('sort') || 'relevance';
  const page = Number(params.get('page') || 1);
  let filters = {};
  const rawF = params.get('filters');
  if (rawF) {
    try {
      filters = JSON.parse(rawF);
    } catch {
      filters = {};
    }
  }
  return { q, scope, sort, page, filters };
}

function syncHashFromStore(state: any) {
  const params = new URLSearchParams();
  if (state.query) params.set('q', state.query);
  if (state.scope && state.scope !== 'all') params.set('scope', state.scope);
  if (state.sort && state.sort !== 'relevance') params.set('sort', state.sort);
  if (state.page > 1) params.set('page', String(state.page));
  if (state.filters && Object.keys(state.filters).length > 0) {
    params.set('filters', JSON.stringify(state.filters));
  }
  const qs = params.toString();
  const nextHash = qs ? `#/?${qs}` : '#/';
  if (window.location.hash !== nextHash) {
    window.history.replaceState(null, '', nextHash);
  }
}

function startSearchApp() {
  const mountEl = document.getElementById('melodi-search-app');
  if (!mountEl) return;
  const tplEl = document.getElementById('tpl-melodi-search-spa');
  const templateHtml = tplEl ? tplEl.innerHTML : '<div>Template introuvable</div>';

  const app = createApp({
    delimiters: ['[[', ']]'],
    data() {
      return {
        suggestTimer: null as any,
      };
    },
    computed: {
      activeSource() {
        const s = this.$store.state.scope;
        if (!s || s === 'all') return null;
        return (this.$store.state.sources || []).find((src: any) => src.source_key === s) || null;
      },
      activeFields() {
        return this.activeSource?.fields || [];
      },
      numericSortFields() {
        return (this.activeFields || []).filter((f: any) => f.type === 'number_range');
      },
      totalAllCount() {
        const counts = this.$store.state.scopeCounts || {};
        return Object.values(counts).reduce((acc: number, v: any) => acc + Number(v || 0), 0);
      },
      totalPages() {
        const limit = this.$store.state.limit || 20;
        return Math.max(1, Math.ceil((this.$store.state.total || 0) / limit));
      },
    },
    methods: {
      icon(name: string, fill = '#475569') {
        return iconUrl(name, fill);
      },
      onQueryInput(val: string) {
        this.$store.commit('SET_QUERY', val);
        clearTimeout(this.suggestTimer);
        this.suggestTimer = setTimeout(() => {
          this.$store.dispatch('fetchSuggestions', val);
        }, 180);
      },
      submitSearch() {
        this.$store.commit('SET_PAGE', 1);
        syncHashFromStore(this.$store.state);
        this.$store.dispatch('executeSearch');
      },
      selectScope(scopeKey: string) {
        this.$store.commit('SET_SCOPE', scopeKey);
        this.$store.commit('SET_FILTERS', {});
        this.$store.commit('SET_PAGE', 1);
        syncHashFromStore(this.$store.state);
        this.$store.dispatch('executeSearch');
      },
      setFilter(key: string, value: any) {
        this.$store.commit('SET_FILTER_VALUE', { key, value });
        this.$store.commit('SET_PAGE', 1);
        syncHashFromStore(this.$store.state);
        this.$store.dispatch('executeSearch');
      },
      setRangeFilter(key: string, bound: 'min' | 'max' | 'from' | 'to', val: string) {
        const current = { ...(this.$store.state.filters?.[key] || {}) };
        if (val === '' || val === null || val === undefined) {
          delete current[bound];
        } else {
          current[bound] = val;
        }
        this.setFilter(key, current);
      },
      resetFilters() {
        this.$store.commit('SET_FILTERS', {});
        this.$store.commit('SET_PAGE', 1);
        syncHashFromStore(this.$store.state);
        this.$store.dispatch('executeSearch');
      },
      changeSort(sortVal: string) {
        this.$store.commit('SET_SORT', sortVal);
        this.$store.commit('SET_PAGE', 1);
        syncHashFromStore(this.$store.state);
        this.$store.dispatch('executeSearch');
      },
      goToPage(p: number) {
        if (p < 1 || p > this.totalPages) return;
        this.$store.commit('SET_PAGE', p);
        syncHashFromStore(this.$store.state);
        this.$store.dispatch('executeSearch');
      },
      pickSuggestion(item: any) {
        this.$store.commit('SET_SUGGESTIONS', []);
        if (item.url && item.url !== '#') {
          window.location.href = item.url;
          return;
        }
        this.$store.commit('SET_QUERY', item.title);
        this.submitSearch();
      },
      getFacetOptions(field: any) {
        const liveFacets = this.$store.state.fieldFacets?.[field.key];
        if (Array.isArray(liveFacets) && liveFacets.length > 0) {
          return liveFacets;
        }
        if (Array.isArray(field.options)) {
          return field.options.map((opt: any) => (typeof opt === 'object' ? opt : { value: String(opt), count: null }));
        }
        return [];
      },
      formatAttributeEntries(attrs: Record<string, any>) {
        if (!attrs || typeof attrs !== 'object') return [];
        return Object.entries(attrs).slice(0, 5);
      },
    },
    async mounted() {
      await this.$store.dispatch('fetchSources');
      const parsed = parseHashState();
      if (parsed && (parsed.q || parsed.scope !== 'all' || Object.keys(parsed.filters).length > 0)) {
        this.$store.commit('SET_QUERY', parsed.q);
        this.$store.commit('SET_SCOPE', parsed.scope);
        this.$store.commit('SET_SORT', parsed.sort);
        this.$store.commit('SET_PAGE', parsed.page);
        this.$store.commit('SET_FILTERS', parsed.filters);
        await this.$store.dispatch('executeSearch');
      }
    },
    template: templateHtml,
  });

  app.use(store);
  app.use(router);
  app.mount('#melodi-search-app');
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', startSearchApp);
} else {
  startSearchApp();
}
