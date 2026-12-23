// @ts-nocheck
import { MelodiStore } from '/static/base/melodiJS/index.js';

function unwrap(res: any, fallback: any = null) {
  if (!res) return fallback;
  if (typeof res === 'object' && 'data' in res && res.data !== undefined) {
    return res.data;
  }
  return res;
}

export const store = new MelodiStore({
  state: {
    query: '',
    scope: 'all',
    filters: {} as Record<string, any>,
    sort: 'relevance',
    page: 1,
    limit: 20,
    hasSearched: false,
    sources: [] as any[],
    results: [] as any[],
    total: 0,
    scopeCounts: {} as Record<string, number>,
    fieldFacets: {} as Record<string, any[]>,
    suggestions: [] as any[],
    loading: false,
    reindexing: false,
    error: null as string | null,
    statusMessage: null as string | null,
  },

  mutations: {
    SET_QUERY(state, q: string) {
      state.query = q;
    },
    SET_SCOPE(state, scope: string) {
      state.scope = scope || 'all';
    },
    SET_FILTERS(state, filters: Record<string, any>) {
      state.filters = filters || {};
    },
    SET_FILTER_VALUE(state, { key, value }: { key: string; value: any }) {
      const next = { ...(state.filters || {}) };
      if (value === null || value === undefined || value === '' || (typeof value === 'object' && Object.keys(value).length === 0)) {
        delete next[key];
      } else {
        next[key] = value;
      }
      state.filters = next;
    },
    SET_SORT(state, sort: string) {
      state.sort = sort || 'relevance';
    },
    SET_PAGE(state, page: number) {
      state.page = Math.max(1, Number(page) || 1);
    },
    SET_HAS_SEARCHED(state, flag: boolean) {
      state.hasSearched = Boolean(flag);
    },
    SET_SOURCES(state, sources: any[]) {
      state.sources = Array.isArray(sources) ? sources : [];
    },
    SET_SEARCH_RESULT(state, payload: any) {
      state.results = payload?.results || [];
      state.total = payload?.total || 0;
      state.scopeCounts = payload?.scope_counts || {};
      state.fieldFacets = payload?.field_facets || {};
      if (Array.isArray(payload?.sources)) {
        state.sources = payload.sources;
      }
    },
    SET_SUGGESTIONS(state, items: any[]) {
      state.suggestions = Array.isArray(items) ? items : [];
    },
    SET_LOADING(state, flag: boolean) {
      state.loading = Boolean(flag);
    },
    SET_REINDEXING(state, flag: boolean) {
      state.reindexing = Boolean(flag);
    },
    SET_ERROR(state, err: string | null) {
      state.error = err;
    },
    SET_STATUS_MESSAGE(state, msg: string | null) {
      state.statusMessage = msg;
    },
  },

  actions: {
    async fetchSources({ commit }) {
      try {
        const res = await window.melodi.api.get('/api/melodi_search/sources');
        const data = unwrap(res, []);
        commit('SET_SOURCES', Array.isArray(data) ? data : []);
      } catch (e: any) {
        commit('SET_ERROR', e?.message || 'Impossible de charger les sources de recherche');
      }
    },

    async executeSearch({ state, commit }) {
      commit('SET_LOADING', true);
      commit('SET_ERROR', null);
      commit('SET_HAS_SEARCHED', true);
      commit('SET_SUGGESTIONS', []);
      try {
        const res = await window.melodi.api.post('/api/melodi_search/search', {
          q: state.query,
          scope: state.scope,
          filters: state.filters,
          sort: state.sort,
          page: state.page,
          limit: state.limit,
        });
        const data = unwrap(res, {});
        commit('SET_SEARCH_RESULT', data);
      } catch (e: any) {
        commit('SET_ERROR', e?.message || 'Erreur lors de la recherche');
      } finally {
        commit('SET_LOADING', false);
      }
    },

    async fetchSuggestions({ commit }, q: string) {
      if (!q || q.trim().length < 2) {
        commit('SET_SUGGESTIONS', []);
        return;
      }
      try {
        const res = await window.melodi.api.get(`/api/melodi_search/suggest?q=${encodeURIComponent(q.trim())}`);
        commit('SET_SUGGESTIONS', unwrap(res, []));
      } catch {
        commit('SET_SUGGESTIONS', []);
      }
    },

    async reindexAll({ commit, dispatch, state }) {
      commit('SET_REINDEXING', true);
      commit('SET_ERROR', null);
      try {
        const res = await window.melodi.api.post('/api/melodi_search/reindex', {});
        const data = unwrap(res, {});
        const taskId = res?.task_id || data?.task_id;
        if ((res?.queued || data?.queued) && taskId) {
          commit('SET_STATUS_MESSAGE', 'Réindexation en cours en arrière-plan...');
          let finished = false;
          for (let i = 0; i < 60; i++) {
            await new Promise((r) => setTimeout(r, 500));
            const st = await window.melodi.api.get(
              `/api/melodi_search/reindex/status?task_id=${encodeURIComponent(taskId)}`,
              { cache: false }
            );
            const status = String(st?.status || '').toUpperCase();
            if (status === 'SUCCESS' || status === 'COMPLETED') {
              const indexed = st?.result?.indexed ?? 0;
              commit('SET_STATUS_MESSAGE', `${indexed} document(s) réindexé(s).`);
              finished = true;
              break;
            }
            if (status === 'FAILURE' || status === 'FAILED') {
              commit('SET_ERROR', st?.result?.error || 'Erreur lors de la réindexation en arrière-plan');
              finished = true;
              break;
            }
          }
          if (!finished) {
            commit('SET_STATUS_MESSAGE', 'Réindexation toujours en cours en arrière-plan.');
          }
        } else {
          commit('SET_STATUS_MESSAGE', res?.message || `${data?.indexed || 0} document(s) réindexé(s).`);
        }
        if (state.hasSearched) {
          await dispatch('executeSearch');
        }
      } catch (e: any) {
        commit('SET_ERROR', e?.message || 'Erreur lors de la réindexation');
      } finally {
        commit('SET_REINDEXING', false);
      }
    },
  },
});
