package com.vestia.catalog.repository;

import com.vestia.catalog.entity.ProductDocument;
import java.util.List;
import java.util.Optional;
import org.springframework.data.domain.Pageable;
import org.springframework.data.mongodb.repository.MongoRepository;

public interface ProductRepository extends MongoRepository<ProductDocument, String> {

    Optional<ProductDocument> findByProductIdAndStatus(Integer productId, String status);

    Optional<ProductDocument> findByProductId(Integer productId);

    List<ProductDocument> findAllByStatusOrderByProductIdAsc(String status);

    List<ProductDocument> findAllByStatusOrderByProductIdAsc(String status, Pageable pageable);

    long countByStatus(String status);

    boolean existsByProductId(Integer productId);

    boolean existsBySlug(String slug);

    boolean existsBySlugAndProductIdNot(String slug, Integer productId);
}
