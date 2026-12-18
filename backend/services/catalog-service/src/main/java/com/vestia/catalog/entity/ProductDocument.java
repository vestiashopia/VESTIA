package com.vestia.catalog.entity;

import java.time.Instant;
import java.util.List;
import java.util.Map;
import org.springframework.data.annotation.Id;
import org.springframework.data.mongodb.core.index.CompoundIndex;
import org.springframework.data.mongodb.core.index.CompoundIndexes;
import org.springframework.data.mongodb.core.index.Indexed;
import org.springframework.data.mongodb.core.mapping.Document;
import org.springframework.data.mongodb.core.mapping.Field;

@Document(collection = "products")
@CompoundIndexes({
    @CompoundIndex(name = "produits_statut_categorie_idx", def = "{'statut': 1, 'categorie': 1}"),
    // Égalité sur statut puis tri par id_produit : sert la liste (paginée ou non) sans tri en mémoire
    // et la fiche produit (id_produit + statut). Mesures : benchmarks/results/mongo.json
    @CompoundIndex(name = "produits_statut_id_idx", def = "{'statut': 1, 'id_produit': 1}")
})
public class ProductDocument {

    @Id
    private String id;

    @Indexed(unique = true)
    @Field("id_produit")
    private Integer productId;

    @Indexed(unique = true)
    private String slug;

    @Field("nom")
    private String name;

    private String description;

    @Field("categorie")
    private String category;

    @Field("marque")
    private String brand;

    @Field("prix_centimes")
    private Integer priceCents;

    @Field("devise")
    private String currency;

    @Field("statut")
    private String status;

    @Field("attributs")
    private Map<String, String> attributes;

    @Field("images")
    private List<ProductImage> images;

    @Field("variantes")
    private List<ProductVariant> variants;

    @Field("date_creation")
    private Instant createdAt;

    @Field("date_mise_a_jour")
    private Instant updatedAt;

    public String getId() {
        return id;
    }

    public Integer getProductId() {
        return productId;
    }

    public void setProductId(Integer productId) {
        this.productId = productId;
    }

    public String getSlug() {
        return slug;
    }

    public void setSlug(String slug) {
        this.slug = slug;
    }

    public String getName() {
        return name;
    }

    public void setName(String name) {
        this.name = name;
    }

    public String getDescription() {
        return description;
    }

    public void setDescription(String description) {
        this.description = description;
    }

    public String getCategory() {
        return category;
    }

    public void setCategory(String category) {
        this.category = category;
    }

    public String getBrand() {
        return brand;
    }

    public void setBrand(String brand) {
        this.brand = brand;
    }

    public Integer getPriceCents() {
        return priceCents;
    }

    public void setPriceCents(Integer priceCents) {
        this.priceCents = priceCents;
    }

    public String getCurrency() {
        return currency;
    }

    public void setCurrency(String currency) {
        this.currency = currency;
    }

    public String getStatus() {
        return status;
    }

    public void setStatus(String status) {
        this.status = status;
    }

    public Map<String, String> getAttributes() {
        return attributes;
    }

    public void setAttributes(Map<String, String> attributes) {
        this.attributes = attributes;
    }

    public List<ProductImage> getImages() {
        return images;
    }

    public void setImages(List<ProductImage> images) {
        this.images = images;
    }

    public List<ProductVariant> getVariants() {
        return variants;
    }

    public void setVariants(List<ProductVariant> variants) {
        this.variants = variants;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }

    public void setCreatedAt(Instant createdAt) {
        this.createdAt = createdAt;
    }

    public Instant getUpdatedAt() {
        return updatedAt;
    }

    public void setUpdatedAt(Instant updatedAt) {
        this.updatedAt = updatedAt;
    }
}
