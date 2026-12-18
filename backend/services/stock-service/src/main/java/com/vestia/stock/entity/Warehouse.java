package com.vestia.stock.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.SequenceGenerator;
import jakarta.persistence.Table;

@Entity
@Table(name = "warehouses", schema = "inventory")
public class Warehouse {

    @Id
    @SequenceGenerator(
            name = "warehouse_id_generator",
            sequenceName = "warehouses_id_seq",
            schema = "inventory",
            allocationSize = 1)
    @GeneratedValue(strategy = GenerationType.SEQUENCE, generator = "warehouse_id_generator")
    private Integer id;

    @Column(nullable = false, columnDefinition = "text")
    private String name;

    @Column(name = "capacity_units", nullable = false)
    private int capacityUnits;

    protected Warehouse() {}

    public Warehouse(String name, int capacityUnits) {
        this.name = name;
        this.capacityUnits = capacityUnits;
    }

    public Integer getId() {
        return id;
    }

    public String getName() {
        return name;
    }

    public int getCapacityUnits() {
        return capacityUnits;
    }
}
