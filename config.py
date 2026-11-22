from __future__ import annotations


class SearchTables:
    """Noms des tables PostgreSQL du module melodi_search."""

    DOCUMENTS = "melodi_search_documents"
    SOURCES = "melodi_search_sources"


class SearchConfig:
    """Paramètres par défaut du moteur de recherche."""

    DEFAULT_LIMIT = 20
    MAX_LIMIT = 100
    DEFAULT_SUGGEST_LIMIT = 8
    FTS_LANGUAGE = "simple"
    SUPPORTED_FIELD_TYPES = ("select", "number_range", "date_range", "boolean", "text")
