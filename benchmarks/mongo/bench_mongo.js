// Benchmark MongoDB — collection products du catalog-service.
// Exécuté par bench_mongo.sh dans un conteneur mongo:7 jetable.
//
// Requêtes mesurées (celles de ProductRepository) :
//   Q1 findAllByStatusOrderByProductIdAsc("ACTIVE")  → GET /api/v1/products (tout le catalogue)
//   Q2 même requête paginée (limit 24)               → GET /api/v1/products?page=0&size=24
//   Q3 même requête, page 200 (skip 4800)            → pagination profonde
//   Q4 findByProductIdAndStatus(id, "ACTIVE")         → GET /api/v1/products/{id}
// Configurations d'index :
//   AVANT : index actuels de ProductDocument (id_produit unique, slug unique, statut+categorie)
//   APRÈS : + index composé statut+id_produit (égalité puis tri : aucun tri en mémoire)

const N = 200000;
const RUNS = 15;
const db = db.getSiblingDB("vestia_bench");
db.products.drop();

const categories = ["robes", "vestes", "pantalons", "chemises", "chaussures", "accessoires", "pulls", "jupes"];
const tailles = ["XS", "S", "M", "L", "XL"];
const couleurs = ["noir", "blanc", "beige", "bleu", "rouge", "vert"];
// Générateur pseudo-aléatoire à graine (mulberry32) : données identiques à chaque exécution
let seed = 42;
function rand() {
  seed = (seed + 0x6d2b79f5) | 0;
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}

// Ordre d'insertion mélangé : l'ordre naturel ne correspond pas à id_produit
const ids = Array.from({ length: N }, (_, i) => i + 1);
for (let i = ids.length - 1; i > 0; i--) {
  const j = Math.floor(rand() * (i + 1));
  [ids[i], ids[j]] = [ids[j], ids[i]];
}
let batch = [];
for (const id of ids) {
  batch.push({
    id_produit: id,
    slug: "produit-" + id,
    nom: "Produit " + id,
    description: "Pièce de la collection VESTIA, coupe ajustée, matière responsable.",
    categorie: categories[id % categories.length],
    marque: "VESTIA",
    prix_centimes: 1990 + (id % 200) * 100,
    devise: "EUR",
    statut: rand() < 0.9 ? "actif" : "inactif",
    attributs: { matiere: "coton", taille: tailles[id % 5], couleur: couleurs[id % 6] },
    images: [{ url: "/produits-photos/" + id + ".jpg", ordre: 0 }],
    variantes: tailles.map((t) => ({ sku: "SKU-" + id + "-" + t, taille: t, couleur: couleurs[id % 6] })),
  });
  if (batch.length === 5000) { db.products.insertMany(batch); batch = []; }
}
if (batch.length) db.products.insertMany(batch);

function median(values) {
  const s = values.slice().sort((a, b) => a - b);
  return s[Math.floor(s.length / 2)];
}

function hasStage(plan, name) {
  if (!plan) return false;
  if (plan.stage === name) return true;
  return [plan.inputStage, ...(plan.inputStages || [])].some((p) => hasStage(p, name));
}

const QUERIES = [
  ["Q1 liste complète (API actuelle)", () => db.products.find({ statut: "actif" }).sort({ id_produit: 1 })],
  ["Q2 page 1 (24 produits)", () => db.products.find({ statut: "actif" }).sort({ id_produit: 1 }).limit(24)],
  ["Q3 page 200 (skip 4800)", () => db.products.find({ statut: "actif" }).sort({ id_produit: 1 }).skip(4800).limit(24)],
  ["Q4 fiche produit", () => db.products.find({ id_produit: 123456, statut: "actif" })],
];

function measure(label) {
  const rows = [];
  for (const [name, q] of QUERIES) {
    q().toArray(); // échauffement
    const times = [];
    let bytes = 0;
    for (let i = 0; i < RUNS; i++) {
      const t0 = Date.now();
      const docs = q().toArray();
      times.push(Date.now() - t0);
      bytes = docs.reduce((acc, d) => acc + bsonsize(d), 0);
    }
    const ex = q().explain("executionStats");
    const winning = ex.queryPlanner.winningPlan.queryPlan || ex.queryPlanner.winningPlan;
    rows.push({
      query: name,
      config: label,
      median_ms: median(times),
      server_ms: ex.executionStats.executionTimeMillis,
      docs_examined: ex.executionStats.totalDocsExamined,
      keys_examined: ex.executionStats.totalKeysExamined,
      returned: ex.executionStats.nReturned,
      in_memory_sort: hasStage(winning, "SORT"),
      payload_kb: Math.round(bytes / 1024),
    });
  }
  return rows;
}

// Index actuels (déclarés dans ProductDocument)
db.products.createIndex({ id_produit: 1 }, { unique: true });
db.products.createIndex({ slug: 1 }, { unique: true });
db.products.createIndex({ statut: 1, categorie: 1 }, { name: "produits_statut_categorie_idx" });
const before = measure("avant");

db.products.createIndex({ statut: 1, id_produit: 1 }, { name: "produits_statut_id_idx" });
const after = measure("après");

print(JSON.stringify({ documents: N, runs: RUNS, before, after }));
