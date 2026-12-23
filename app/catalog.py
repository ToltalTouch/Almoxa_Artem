from __future__ import annotations

from typing import Any

# Insumos padrão da Artemísia Papelaria Alternativa
# Produção de cadernos, agendas, planners, calendários de mesa e planners de mesa
GRAMATURES = [80, 100, 120, 140, 160, 180, 200, 220, 240]

DEFAULT_CATEGORIES: list[str] = [
    "Papéis A4",
    "Papéis A5",
    "Papel Fotográfico",
    "Papel Fotográfico Adesivo",
    "Colas e Fitas",
    "Tintas Canon",
    "Tintas HP",
    "Papelão e Capas",
    "Encadernação",
    "Laminação e Acabamento",
    "Embalagens",
    "Geral",
]


def build_papelaria_catalog() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []

    # Pacotes de folhas A4 por gramatura
    for g in GRAMATURES:
        items.append(
            {
                "name": f"Pacote Folhas A4 {g}g/m²",
                "category": "Papéis A4",
                "location": f"Prateleira A4 - {g}g",
                "unit": "pct",
                "quantity": 0,
                "min_quantity": 3,
                "description": f"Pacote de papel formato A4 com gramatura {g}g/m² para produção de cadernos, agendas e planners.",
            }
        )

    # Pacotes de folhas A5 por gramatura
    for g in GRAMATURES:
        items.append(
            {
                "name": f"Pacote Folhas A5 {g}g/m²",
                "category": "Papéis A5",
                "location": f"Prateleira A5 - {g}g",
                "unit": "pct",
                "quantity": 0,
                "min_quantity": 3,
                "description": f"Pacote de papel formato A5 com gramatura {g}g/m² para miolos de agendas, cadernos e planners.",
            }
        )

    # Papel fotográfico
    items.extend(
        [
            {
                "name": "Papel Fotográfico A4 Glossy",
                "category": "Papel Fotográfico",
                "location": "Prateleira Foto A4",
                "unit": "pct",
                "quantity": 0,
                "min_quantity": 3,
                "description": "Papel fotográfico brilhante formato A4 para capas, divisórias e calendários.",
            },
            {
                "name": "Papel Fotográfico A4 Matte",
                "category": "Papel Fotográfico",
                "location": "Prateleira Foto A4",
                "unit": "pct",
                "quantity": 0,
                "min_quantity": 3,
                "description": "Papel fotográfico fosco formato A4.",
            },
            {
                "name": "Papel Fotográfico A5 Glossy",
                "category": "Papel Fotográfico",
                "location": "Prateleira Foto A5",
                "unit": "pct",
                "quantity": 0,
                "min_quantity": 3,
                "description": "Papel fotográfico brilhante formato A5.",
            },
            # Papel fotográfico adesivo
            {
                "name": "Papel Fotográfico Adesivo A4 Glossy",
                "category": "Papel Fotográfico Adesivo",
                "location": "Prateleira Adesivos",
                "unit": "pct",
                "quantity": 0,
                "min_quantity": 3,
                "description": "Papel fotográfico adesivo brilhante A4 para revestimento de capas e cartelas.",
            },
            {
                "name": "Papel Fotográfico Adesivo A4 Matte",
                "category": "Papel Fotográfico Adesivo",
                "location": "Prateleira Adesivos",
                "unit": "pct",
                "quantity": 0,
                "min_quantity": 3,
                "description": "Papel fotográfico adesivo fosco A4.",
            },
            {
                "name": "Papel Fotográfico Adesivo A5 Glossy",
                "category": "Papel Fotográfico Adesivo",
                "location": "Prateleira Adesivos",
                "unit": "pct",
                "quantity": 0,
                "min_quantity": 3,
                "description": "Papel fotográfico adesivo brilhante A5.",
            },
            # Colas e fitas
            {
                "name": "Cola de Silicone Líquida",
                "category": "Colas e Fitas",
                "location": "Bancada Acabamento",
                "unit": "fr",
                "quantity": 0,
                "min_quantity": 3,
                "description": "Cola de silicone fria para acabamento, elásticos e detalhes.",
            },
            {
                "name": "Cola Instantânea",
                "category": "Colas e Fitas",
                "location": "Bancada Acabamento",
                "unit": "fr",
                "quantity": 0,
                "min_quantity": 3,
                "description": "Cola instantânea de alta aderência para montagem e acabamento.",
            },
            {
                "name": "Fita Adesiva",
                "category": "Colas e Fitas",
                "location": "Bancada Acabamento",
                "unit": "rl",
                "quantity": 0,
                "min_quantity": 4,
                "description": "Fita adesiva para fechamento, empacotamento e produção.",
            },
            # Tintas de impressora — Canon
            {
                "name": "Tinta Canon — Preto (Black)",
                "category": "Tintas Canon",
                "location": "Armário Tintas Canon",
                "unit": "fr",
                "quantity": 0,
                "min_quantity": 2,
                "description": "Refil de tinta preta para impressora Canon.",
            },
            {
                "name": "Tinta Canon — Ciano (Cyan)",
                "category": "Tintas Canon",
                "location": "Armário Tintas Canon",
                "unit": "fr",
                "quantity": 0,
                "min_quantity": 2,
                "description": "Refil de tinta ciano para impressora Canon.",
            },
            {
                "name": "Tinta Canon — Magenta",
                "category": "Tintas Canon",
                "location": "Armário Tintas Canon",
                "unit": "fr",
                "quantity": 0,
                "min_quantity": 2,
                "description": "Refil de tinta magenta para impressora Canon.",
            },
            {
                "name": "Tinta Canon — Amarelo (Yellow)",
                "category": "Tintas Canon",
                "location": "Armário Tintas Canon",
                "unit": "fr",
                "quantity": 0,
                "min_quantity": 2,
                "description": "Refil de tinta amarela para impressora Canon.",
            },
            # Tintas de impressora — HP
            {
                "name": "Tinta HP — Preto (Black)",
                "category": "Tintas HP",
                "location": "Armário Tintas HP",
                "unit": "fr",
                "quantity": 0,
                "min_quantity": 2,
                "description": "Refil de tinta preta para impressora HP.",
            },
            {
                "name": "Tinta HP — Ciano (Cyan)",
                "category": "Tintas HP",
                "location": "Armário Tintas HP",
                "unit": "fr",
                "quantity": 0,
                "min_quantity": 2,
                "description": "Refil de tinta ciano para impressora HP.",
            },
            {
                "name": "Tinta HP — Magenta",
                "category": "Tintas HP",
                "location": "Armário Tintas HP",
                "unit": "fr",
                "quantity": 0,
                "min_quantity": 2,
                "description": "Refil de tinta magenta para impressora HP.",
            },
            {
                "name": "Tinta HP — Amarelo (Yellow)",
                "category": "Tintas HP",
                "location": "Armário Tintas HP",
                "unit": "fr",
                "quantity": 0,
                "min_quantity": 2,
                "description": "Refil de tinta amarela para impressora HP.",
            },
        ]
    )

    return items
