import os

import httpx
from fastapi import FastAPI, HTTPException, Query

app = FastAPI(title="VESTIA - Recommendations")


@app.get("/health")
def health():
    return {"status": "ok", "service": "recommendation-service"}


@app.get("/api/v1/recommendations/{product_id}")
async def similar_products(product_id: int, limit: int = Query(4, ge=1, le=20)):
    catalog = os.getenv("CATALOG_SERVICE_URL", "http://catalog-service:8082")
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(f"{catalog}/api/v1/products")
            response.raise_for_status()
            products = response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, "Catalog is unavailable.")

    active = [p for p in products if p.get("statut") == "actif"]
    source = next((p for p in active if p["id_produit"] == product_id), None)
    if source is None:
        raise HTTPException(404, "Product not found.")

    def rank(product):
        return (
            product["categorie"] != source["categorie"],
            product.get("marque") != source.get("marque"),
            abs(product["prix_centimes"] - source["prix_centimes"]),
            product["id_produit"],
        )

    candidates = [p for p in active if p["id_produit"] != product_id and p["devise"] == source["devise"]]
    return sorted(candidates, key=rank)[:limit]
