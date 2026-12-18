package com.vestia.stock.service;

import com.vestia.stock.dto.WarehouseRequest;
import com.vestia.stock.dto.WarehouseResponse;
import com.vestia.stock.entity.Warehouse;
import com.vestia.stock.repository.WarehouseRepository;
import java.util.List;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class WarehouseService {

    private final WarehouseRepository warehouseRepository;

    public WarehouseService(WarehouseRepository warehouseRepository) {
        this.warehouseRepository = warehouseRepository;
    }

    @Transactional(readOnly = true)
    public List<WarehouseResponse> getWarehouses() {
        return warehouseRepository.findAllByOrderByIdAsc().stream()
                .map(this::toResponse)
                .toList();
    }

    @Transactional
    public WarehouseResponse createWarehouse(WarehouseRequest request) {
        return toResponse(warehouseRepository.save(
                new Warehouse(request.name(), request.capacityUnits())));
    }

    private WarehouseResponse toResponse(Warehouse warehouse) {
        return new WarehouseResponse(
                warehouse.getId(), warehouse.getName(), warehouse.getCapacityUnits());
    }
}
