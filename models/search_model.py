from __future__ import annotations

from sqlalchemy import Column, String, Boolean, DateTime, Text, JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func
from core.orm.model import BaseModel
from modules.melodi_search.config import SearchTables

JsonType = JSON().with_variant(JSONB, "postgresql")


class SearchDocumentModel(BaseModel):
    """Document indexé générique avec champs personnalisés JSONB."""

    __tablename__ = SearchTables.DOCUMENTS

    doc_id = Column(String(360), primary_key=True)
    module = Column(String(100), nullable=False, index=True)
    entity_type = Column(String(100), nullable=False, index=True)
    entity_id = Column(String(140), nullable=False, index=True)

    title = Column(String(500), nullable=False)
    subtitle = Column(String(500), nullable=True)
    content = Column(Text, nullable=True)
    keywords = Column(Text, nullable=True)
    url = Column(String(500), nullable=False)

    # Champs personnalisés filtrables (ex: {"category": "Audio", "price": 199.9, "in_stock": true})
    attributes = Column(JsonType, nullable=False, default=dict)
    # Métadonnées d'affichage (ex: {"badge": "En stock", "currency": "€"})
    metadata_json = Column("metadata", JsonType, nullable=False, default=dict)

    required_permission = Column(String(150), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class SearchSourceModel(BaseModel):
    """Source indexable déclarée par un module avec son schéma de champs filtrables."""

    __tablename__ = SearchTables.SOURCES

    source_key = Column(String(220), primary_key=True)  # "{module}:{entity_type}"
    module = Column(String(100), nullable=False, index=True)
    entity_type = Column(String(100), nullable=False, index=True)
    label = Column(String(150), nullable=False)
    icon = Column(String(100), nullable=True, default="description")
    fields_schema = Column(JsonType, nullable=False, default=list)
    is_active = Column(Boolean, default=True, nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
