from __future__ import annotations

from typing import Any
from core import Application as Melodi
from modules.melodi_search.models import SearchDocumentModel, SearchSourceModel
from modules.melodi_search.repositories import SearchRepository

DEMO_SOURCES: list[dict[str, Any]] = [
    {
        "module": "demo_product",
        "entity_type": "product",
        "label": "Produits",
        "icon": "package",
        "fields": [
            {"key": "category", "label": "Catégorie", "type": "select", "facet": True},
            {"key": "brand", "label": "Marque", "type": "select", "facet": True},
            {"key": "price", "label": "Prix", "type": "number_range", "unit": "€"},
            {"key": "in_stock", "label": "En stock", "type": "boolean"},
        ],
    },
    {
        "module": "demo_contacts",
        "entity_type": "contact",
        "label": "Contacts",
        "icon": "contacts",
        "fields": [
            {"key": "contact_type", "label": "Type", "type": "select", "facet": True},
            {"key": "city", "label": "Ville", "type": "select", "facet": True},
            {"key": "vip", "label": "Client VIP", "type": "boolean"},
        ],
    },
    {
        "module": "demo_invoicing",
        "entity_type": "invoice",
        "label": "Factures",
        "icon": "receipt",
        "fields": [
            {"key": "status", "label": "Statut", "type": "select", "facet": True},
            {"key": "amount", "label": "Montant TTC", "type": "number_range", "unit": "€"},
            {"key": "issue_date", "label": "Date d'émission", "type": "date_range"},
        ],
    },
]

DEMO_DOCUMENTS: list[dict[str, Any]] = [
    {
        "module": "demo_product",
        "entity_type": "product",
        "entity_id": "prod_001",
        "title": "Casque Audio Sans Fil Studio Pro",
        "subtitle": "SKU: AUD-SP-001 • Réduction de bruit active",
        "content": "Casque circum-auriculaire haute fidélité avec autonomie 40h, Bluetooth 5.3 et micro studio intégré.",
        "keywords": "audio casque bluetooth studio pro sans fil",
        "url": "#/?scope=demo_product:product&q=Casque",
        "attributes": {"category": "Audio", "brand": "SoundMax", "price": 249.0, "in_stock": True},
        "metadata": {"badge": "249 € • En stock"},
    },
    {
        "module": "demo_product",
        "entity_type": "product",
        "entity_id": "prod_002",
        "title": "Enceinte Connectée Esprit Loft",
        "subtitle": "SKU: AUD-EL-002 • Wi-Fi & AirPlay",
        "content": "Enceinte acoustique design pour bureau et espace d'accueil avec assistant vocal et son 360°.",
        "keywords": "enceinte audio wifi esprit loft",
        "url": "#/?scope=demo_product:product&q=Enceinte",
        "attributes": {"category": "Audio", "brand": "SoundMax", "price": 179.0, "in_stock": True},
        "metadata": {"badge": "179 € • En stock"},
    },
    {
        "module": "demo_product",
        "entity_type": "product",
        "entity_id": "prod_003",
        "title": "Ordinateur Portable UltraBook 14\"",
        "subtitle": "SKU: INF-UB-014 • 16 Go RAM / 512 Go SSD",
        "content": "Poste de travail léger en aluminium pour équipes commerciales et développeurs, écran antireflet.",
        "keywords": "pc portable ordinateur ultrabook informatique ssd",
        "url": "#/?scope=demo_product:product&q=UltraBook",
        "attributes": {"category": "Informatique", "brand": "TechCore", "price": 1190.0, "in_stock": True},
        "metadata": {"badge": "1190 € • En stock"},
    },
    {
        "module": "demo_product",
        "entity_type": "product",
        "entity_id": "prod_004",
        "title": "Écran 4K Ergonomique 27 pouces",
        "subtitle": "SKU: INF-MON-27 • USB-C 90W",
        "content": "Moniteur IPS calibré en usine avec pied réglable en hauteur et hub USB-C intégré.",
        "keywords": "ecran moniteur 4k usb-c informatique",
        "url": "#/?scope=demo_product:product&q=Ecran",
        "attributes": {"category": "Informatique", "brand": "TechCore", "price": 429.0, "in_stock": False},
        "metadata": {"badge": "429 € • Rupture"},
    },
    {
        "module": "demo_product",
        "entity_type": "product",
        "entity_id": "prod_005",
        "title": "Smartphone Pro Max 256 Go",
        "subtitle": "SKU: TEL-PM-256 • Double SIM 5G",
        "content": "Téléphone professionnel haute autonomie compatible MDM entreprise et charge rapide.",
        "keywords": "telephone smartphone 5g mobilite",
        "url": "#/?scope=demo_product:product&q=Smartphone",
        "attributes": {"category": "Téléphonie", "brand": "NovaMobile", "price": 899.0, "in_stock": True},
        "metadata": {"badge": "899 € • En stock"},
    },
    {
        "module": "demo_product",
        "entity_type": "product",
        "entity_id": "prod_006",
        "title": "Clavier Mécanique Silencieux",
        "subtitle": "SKU: ACC-CLV-08 • AZERTY Sans fil",
        "content": "Clavier ergonomique rétroéclairé multi-appareils pour saisie intensive au bureau.",
        "keywords": "clavier accessoire bureau azerty",
        "url": "#/?scope=demo_product:product&q=Clavier",
        "attributes": {"category": "Accessoires", "brand": "TechCore", "price": 89.0, "in_stock": True},
        "metadata": {"badge": "89 € • En stock"},
    },
    {
        "module": "demo_contacts",
        "entity_type": "contact",
        "entity_id": "cnt_001",
        "title": "Boulangerie Martin & Fils",
        "subtitle": "Client Entreprise • Paris",
        "content": "Compte client historique depuis 2022. Contact principal : Jean Martin (contact@martin-boulangerie.fr).",
        "keywords": "boulangerie martin paris entreprise client",
        "url": "#/?scope=demo_contacts:contact&q=Martin",
        "attributes": {"contact_type": "Entreprise", "city": "Paris", "vip": True},
        "metadata": {"badge": "VIP • Paris"},
    },
    {
        "module": "demo_contacts",
        "entity_type": "contact",
        "entity_id": "cnt_002",
        "title": "Atelier Espace Design",
        "subtitle": "Fournisseur • Lyon",
        "content": "Fournisseur de mobilier et aménagement acoustique pour espaces professionnels.",
        "keywords": "atelier espace design lyon fournisseur",
        "url": "#/?scope=demo_contacts:contact&q=Espace",
        "attributes": {"contact_type": "Fournisseur", "city": "Lyon", "vip": False},
        "metadata": {"badge": "Fournisseur"},
    },
    {
        "module": "demo_contacts",
        "entity_type": "contact",
        "entity_id": "cnt_003",
        "title": "Sophie Laurent",
        "subtitle": "Particulier • Marseille",
        "content": "Directrice des achats indépendants, commandes régulières de matériel informatique et audio.",
        "keywords": "sophie laurent marseille particulier",
        "url": "#/?scope=demo_contacts:contact&q=Sophie",
        "attributes": {"contact_type": "Particulier", "city": "Marseille", "vip": True},
        "metadata": {"badge": "VIP • Marseille"},
    },
    {
        "module": "demo_invoicing",
        "entity_type": "invoice",
        "entity_id": "inv_2026_041",
        "title": "Facture FAC-2026-041 — Boulangerie Martin",
        "subtitle": "Émise le 2026-10-15 • 1 438,00 € TTC",
        "content": "Renouvellement parc informatique : 1 UltraBook 14 pouces et 1 Casque Studio Pro.",
        "keywords": "FAC-2026-041 facture martin payee",
        "url": "#/?scope=demo_invoicing:invoice&q=FAC-2026-041",
        "attributes": {"status": "Payée", "amount": 1438.0, "issue_date": "2026-10-15"},
        "metadata": {"badge": "Payée • 1 438 €"},
    },
    {
        "module": "demo_invoicing",
        "entity_type": "invoice",
        "entity_id": "inv_2026_042",
        "title": "Facture FAC-2026-042 — Atelier Espace Design",
        "subtitle": "Émise le 2026-11-02 • 518,00 € TTC",
        "content": "Commande d'un écran 4K ergonomique et d'un clavier mécanique silencieux.",
        "keywords": "FAC-2026-042 facture espace design attente",
        "url": "#/?scope=demo_invoicing:invoice&q=FAC-2026-042",
        "attributes": {"status": "En attente", "amount": 518.0, "issue_date": "2026-11-02"},
        "metadata": {"badge": "En attente • 518 €"},
    },
    {
        "module": "demo_invoicing",
        "entity_type": "invoice",
        "entity_id": "inv_2026_043",
        "title": "Facture FAC-2026-043 — Sophie Laurent",
        "subtitle": "Émise le 2026-11-12 • 899,00 € TTC",
        "content": "Achat Smartphone Pro Max 256 Go avec livraison express.",
        "keywords": "FAC-2026-043 facture sophie retard",
        "url": "#/?scope=demo_invoicing:invoice&q=FAC-2026-043",
        "attributes": {"status": "En retard", "amount": 899.0, "issue_date": "2026-11-12"},
        "metadata": {"badge": "En retard • 899 €"},
    },
]


async def run_seed() -> dict[str, int]:
    """Insère les sources et documents de démonstration dans PostgreSQL."""
    melodi = Melodi()
    await melodi.build()
    await melodi.db.create_all([SearchDocumentModel, SearchSourceModel])
    mod = melodi.module_manager.modules.get("melodi_search")
    repo = SearchRepository(mod or melodi)
    await repo.ensure_indexes()

    for src in DEMO_SOURCES:
        await repo.upsert_source(src)
    count = await repo.bulk_upsert_documents(DEMO_DOCUMENTS)
    return {"sources": len(DEMO_SOURCES), "documents": count}


if __name__ == "__main__":
    import asyncio

    res = asyncio.run(run_seed())
    print(f"Seed terminé : {res['sources']} sources, {res['documents']} documents indexés.")
