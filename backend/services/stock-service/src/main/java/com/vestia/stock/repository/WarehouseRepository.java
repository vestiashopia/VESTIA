package com.vestia.stock.repository;

import com.vestia.stock.entity.Warehouse;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;

public interface WarehouseRepository extends JpaRepository<Warehouse, Integer> {

    List<Warehouse> findAllByOrderByIdAsc();
}
