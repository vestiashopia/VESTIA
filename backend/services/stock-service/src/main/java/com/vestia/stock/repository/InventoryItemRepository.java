package com.vestia.stock.repository;

import com.vestia.stock.entity.InventoryItem;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface InventoryItemRepository extends JpaRepository<InventoryItem, Integer> {

    List<InventoryItem> findAllByOrderByProductIdAsc();

    /**
     * Décrémente le stock en une seule requête SQL : la condition sur la quantité
     * empêche deux commandes simultanées de passer le stock sous zéro.
     *
     * @return 1 si la réservation a réussi, 0 sinon (produit absent ou stock insuffisant)
     */
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("UPDATE InventoryItem i SET i.quantityOnHand = i.quantityOnHand - :quantity "
            + "WHERE i.productId = :productId AND i.quantityOnHand >= :quantity")
    int reserve(@Param("productId") Integer productId, @Param("quantity") int quantity);

    /** @return 1 si le stock a été réincrémenté, 0 si le produit n'a pas de stock configuré */
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("UPDATE InventoryItem i SET i.quantityOnHand = i.quantityOnHand + :quantity "
            + "WHERE i.productId = :productId")
    int release(@Param("productId") Integer productId, @Param("quantity") int quantity);
}
